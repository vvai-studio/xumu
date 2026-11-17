#!/usr/bin/env python3
"""对标拆解：参考片 → 九项拆解 → 本机网页。规则见 references/benchmark.md。

  scan  <视频> --dir <拆解目录>      清点、找切点候选、出联络表与小体积预览片，写 scan.json 和 breakdown.json 骨架
  build --dir <拆解目录>             检查 breakdown.json，截缩略图与示例帧，算配比、色板、语速，写 data.js 和 index.html
  strip --dir <拆解目录> --at 秒…    某几个时间点前后各 1 秒、每秒 10 帧的细看条，用来定“待看”的切点
  brief --dir <拆解目录>             把九项的取舍和同款骨架写成 对标单.md，交给编剧页与导演页
  serve --dir <含多个拆解目录的根>   本机网页服务（支持跳转播放），只监听 127.0.0.1

脚本只量得出来的东西：时长、切点候选、占比、色板、语速。镜头属于哪一类、用了什么方法、字幕和人物位置，
由总控看联络表判断后写进 breakdown.json。只用标准库和 ffmpeg。
"""
import argparse
from collections import Counter
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

SKILL = Path(__file__).resolve().parent.parent
PAGE = SKILL / 'assets' / 'benchmark' / 'page.html'

TYPES = {'live': '实拍跟拍', 'talk': '口播出镜', 'interview': '同期声采访', 'empty': '空镜', 'screen': '录屏',
         'ai': 'AI 生成画面', 'chart': '图表与动效', 'photo': '照片图片', 'text': '文字卡'}
NO_PALETTE = {'text', 'screen', 'chart'}          # 这几类不是拍出来的画面，不进色板
CARDS = [('form', '表现形式'), ('hook', '钩子'), ('structure', '内容结构'), ('copy', '文案形式'),
         ('style', '风格、色调、字体、观感'), ('mix', '素材配比'), ('subtitle', '字幕样式'),
         ('position', '人物的摆放位置'), ('transition', '转场和特效')]
CARD_FIELDS = ('method', 'did', 'what', 'look', 'mine', 'ask')
INS = {'hard': '硬切', 'fade': '黑场', 'dissolve': '叠化', 'jump': '景别跳切', 'start': '开头'}
PICKS = ('照用', '改', '不要')
QUOTE_LIMIT = 150                                  # 网页里引用参考片原话的总字数上限，超了只警告
HARD, WEAK, DARK, SLOW = 0.30, 0.12, 24.0, 40.0    # 切点候选的四个门槛，见 candidates()
G_FPS, G_W = 5, 32                                 # 找黑场与叠化用的灰度小图：每秒 5 帧，32×32


def run(cmd, timeout=1800, **kw):
    return subprocess.run(cmd, capture_output=True, timeout=timeout, **kw)


def need(tool):
    if not shutil.which(tool):
        raise SystemExit(f'找不到 {tool}，先运行 setup_env.py')


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def dump(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def clock(t):
    return f'{int(t // 60)}:{int(t % 60):02d}'


# ---------------------------------------------------------------- scan：能量出来的部分

def probe(path):
    out = run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)])
    if out.returncode != 0:
        raise SystemExit(f'读不了这个文件：{path}')
    info = json.loads(out.stdout or b'{}')
    v = next((s for s in info.get('streams', []) if s.get('codec_type') == 'video'), None)
    if v is None:
        raise SystemExit(f'{path} 里没有画面')
    num, _, den = (v.get('r_frame_rate') or '0/1').partition('/')
    return {'duration': float(info['format']['duration']), 'width': v['width'], 'height': v['height'],
            'fps': round(float(num) / float(den or 1), 2) if float(den or 1) else 0,
            'has_audio': any(s.get('codec_type') == 'audio' for s in info.get('streams', []))}


def scene_scores(path):
    """逐帧的场景变化分数 [(秒, 分数)]，ffmpeg 自带的算法。"""
    out = run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-an',
               '-vf', "scale=270:-2,select='gte(scene,0)',metadata=print:file=-", '-f', 'null', '-'])
    text = out.stdout.decode('utf-8', 'replace')
    times = re.findall(r'pts_time:([0-9.]+)', text)
    scores = re.findall(r'scene_score=([0-9.]+)', text)
    return [(float(t), float(s)) for t, s in zip(times, scores)]


def gray_stream(path):
    """每秒 G_FPS 帧的 32×32 灰度小图 → [(平均亮度, 与 0.6 秒前那一帧的平均差)]。"""
    out = run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-an',
               '-vf', f'fps={G_FPS},scale={G_W}:{G_W},format=gray', '-f', 'rawvideo', '-'])
    raw, size, back = out.stdout, G_W * G_W, 3
    frames = [raw[i:i + size] for i in range(0, len(raw) - size + 1, size)]
    rows = []
    for i, f in enumerate(frames):
        luma = sum(f) / size
        slow = sum(abs(a - b) for a, b in zip(f, frames[i - back])) / size if i >= back else 0.0
        rows.append((luma, slow))
    return rows


def candidates(scores, gray):
    """切点候选，四种来路。脚本只给候选，哪些算数由看帧决定。
      hard      逐帧分数 ≥ HARD：硬切
      weak      WEAK ≤ 分数 < HARD：多半是同机位跳切，也可能只是画面里动了一下
      fade      画面平均亮度跨过 DARK：进出黑场或黑底字卡
      dissolve  0.6 秒内整体变了很多、附近却没有硬切：叠化
    相距 0.35 秒以内的候选并成一个，留分量最重的。"""
    found = []
    for i, (t, s) in enumerate(scores):
        if s < WEAK:
            continue
        lo, hi = max(0, i - 3), min(len(scores), i + 4)
        if s >= max(x[1] for x in scores[lo:hi]):
            found.append({'t': round(t, 2), 'kind': 'hard' if s >= HARD else 'weak', 'score': round(s, 2)})
    for i in range(1, len(gray)):
        a, b = gray[i - 1][0] < DARK, gray[i][0] < DARK
        if a != b:
            found.append({'t': round(i / G_FPS, 2), 'kind': 'fade', 'score': round(abs(gray[i][0] - gray[i - 1][0]), 1),
                          'to_dark': b})
    for i in range(1, len(gray) - 1):
        slow = gray[i][1]
        if slow >= SLOW and slow >= gray[i - 1][1] and slow >= gray[i + 1][1]:
            t = round(i / G_FPS - 0.3, 2)
            if not any(abs(c['t'] - t) < 0.7 for c in found):
                found.append({'t': max(t, 0.0), 'kind': 'dissolve', 'score': round(slow, 1)})
    rank = {'hard': 3, 'fade': 2, 'dissolve': 1, 'weak': 0}
    found.sort(key=lambda c: c['t'])
    merged = []
    for c in found:
        prev = merged[-1] if merged else None
        if prev and prev['kind'] == c['kind'] == 'fade' and prev.get('to_dark') and not c.get('to_dark') and c['t'] - prev['t'] < 0.8:
            merged[-1] = {'t': round((prev['t'] + c['t']) / 2, 2), 'kind': 'fade', 'score': max(prev['score'], c['score']), 'dip': True}
            continue                                  # 暗一下又亮回来：一次闪黑转场，算一个切点
        if prev and c['t'] - prev['t'] < 0.35:
            if rank[c['kind']] > rank[prev['kind']]:
                merged[-1] = c
            continue
        merged.append(c)
    for c in merged:
        c['review'] = c['kind'] in ('weak', 'dissolve')      # 待看：没有预填进镜头表，要细看才能定
    return [c for c in merged if c['t'] > 0.15]


def font_arg():
    for f in ('C:/Windows/Fonts/arial.ttf', '/System/Library/Fonts/Helvetica.ttc', '/Library/Fonts/Arial.ttf',
              '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/dejavu/DejaVuSans.ttf'):
        if Path(f).exists():
            return ":fontfile='" + f.replace(':', r'\:') + "'"
    return ''


def contact_sheets(src, out_dir, duration):
    """联络表：6×4 一张，每格左上角烧时间码；片子长就拉大间隔，最多 12 张。开头 5 秒另出一张每秒 4 帧的。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    step = max(1, math.ceil(duration / (24 * 12)))
    look = ':x=6:y=6:fontsize=20:fontcolor=yellow:box=1:boxcolor=black@0.6,'
    stamps = ["drawtext=text='%{pts\\:hms}'" + font_arg() + look, "drawtext=text='%{pts\\:hms}'" + look, '']
    made = []
    for name, pre, vf, grid in (('s_%02d.jpg', [], f'fps=1/{step},scale=270:-2,', '6x4'),
                                ('hook.jpg', ['-t', '5'], 'fps=4,scale=360:-2,', '5x4')):
        for text in stamps:                           # 指定字体 → ffmpeg 自带字体 → 不带时间码
            r = run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *pre, '-i', str(src),
                     '-vf', f'{vf}{text}tile={grid}', '-q:v', '4', str(out_dir / name)])
            if r.returncode == 0:
                made.append(bool(text))
                break
        else:
            raise SystemExit('联络表没出来：' + r.stderr.decode('utf-8', 'replace')[-300:])
    sheets = sorted(p.name for p in out_dir.glob('s_*.jpg'))
    return {'files': sheets, 'step_s': step, 'tiles': 24, 'hook': 'hook.jpg', 'stamped': all(made)}


def skeleton(scan):
    shots = [{'s': 0.0, 'type': '', 'note': '', 'in': 'start'}]
    for c in scan['candidates']:
        if c['kind'] in ('hard', 'fade'):             # 待看的两类不预填，看过联络表再手工加
            shots.append({'s': c['t'], 'type': '', 'note': '', 'in': c['kind']})
    card = {'method': '', 'did': [], 'what': '', 'look': '', 'mine': '', 'ask': '', 'stills': []}
    return {'id': scan['id'], 'title': '', 'summary': '', 'target_s': 90,
            'shots': shots, 'segments': [{'s': 0.0, 'name': '钩子', 'what': '', 'does': '', 'need': ''}],
            'cards': {k: dict(card) for k, _ in CARDS},
            'accuracy': {'measured': [], 'judged': [], 'issues': [], 'skipped': []}}


def cmd_scan(args):
    need('ffmpeg'); need('ffprobe')
    src = Path(args.video).resolve()
    if not src.is_file():
        raise SystemExit(f'参考片不存在：{src}')
    out = Path(args.dir)
    if (out / 'scan.json').exists() and not args.force:
        raise SystemExit(f'{out} 已经扫过；要重扫加 --force（breakdown.json 不会被覆盖）')
    out.mkdir(parents=True, exist_ok=True)
    info = probe(src)
    cands = candidates(scene_scores(src), gray_stream(src))
    sheets = contact_sheets(src, out / 'sheets', info['duration'])
    proxy = out / 'proxy.mp4'
    r = run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(src), '-vf', 'scale=540:-2',
             '-c:v', 'libx264', '-crf', '27', '-preset', 'veryfast', '-c:a', 'aac', '-b:a', '96k',
             '-movflags', '+faststart', str(proxy)])
    if r.returncode != 0:
        raise SystemExit('预览片没压出来：' + r.stderr.decode('utf-8', 'replace')[-300:])
    scan = {'schema_version': 1, 'id': args.id or out.name, 'source': str(src), **info,
            'candidates': cands, 'sheets': sheets, 'proxy': proxy.name}
    dump(out / 'scan.json', scan)
    made = ''
    if not (out / 'breakdown.json').exists():
        dump(out / 'breakdown.json', skeleton(scan))
        made = '；breakdown.json 骨架已写好，镜头起点按候选预填'
    kinds = Counter(c['kind'] for c in cands)
    print(f'{src.name}：{clock(info["duration"])}，{info["width"]}×{info["height"]}，{info["fps"]} 帧')
    print(f'切点候选 {len(cands)} 个：硬切 {kinds["hard"]}、黑场 {kinds["fade"]}，已预填；'
          f'待看 {kinds["weak"] + kinds["dissolve"]} 个没预填（scan.json 里 review 为 true 的）')
    review = ' '.join(str(c['t']) for c in cands if c['review'])
    if review:
        print(f'待看的用细看条定：benchmark.py strip --dir {out} --at {review}')
    print(f'联络表 {len(sheets["files"])} 张（每格 {sheets["step_s"]} 秒）+ 开头 5 秒一张，在 {out / "sheets"}'
          + ('' if sheets['stamped'] else '；这台电脑没找到字体，联络表不带时间码，按格数算时间') + made)


def cmd_strip(args):
    need('ffmpeg')
    out = Path(args.dir)
    scan = load(out / 'scan.json')
    src = Path(scan['source'])
    (out / 'sheets').mkdir(exist_ok=True)
    look = ':x=4:y=4:fontsize=16:fontcolor=yellow:box=1:boxcolor=black@0.6,'
    for t in args.at:
        start = max(0.0, t - 1.0)
        dest = out / 'sheets' / f'strip_{t:07.2f}.jpg'
        for text in ("drawtext=text='%{pts\\:hms}'" + font_arg() + look, "drawtext=text='%{pts\\:hms}'" + look, ''):
            # -copyts 让烧上去的时间码是片子里的真实时间
            r = run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-copyts', '-ss', f'{start:.2f}', '-t', '2', '-i', str(src),
                     '-vf', f'fps=10,scale=160:-2,{text}tile=10x2', '-frames:v', '1', '-q:v', '4', str(dest)], timeout=120)
            if r.returncode == 0 and dest.exists():
                break
        print(f'{dest}：{start:.1f}–{start + 2:.1f} 秒，上排是前 1 秒，下排是后 1 秒')


# ---------------------------------------------------------------- build：检查、截图、算数、出网页

def check(bd, duration):
    """breakdown.json 的问题列表；空列表才往下做。"""
    bad = []
    for k in ('title', 'summary'):
        if not str(bd.get(k, '')).strip():
            bad.append(f'{k} 没填')
    shots = bd.get('shots') or []
    if not shots or shots[0].get('s') != 0:
        bad.append('shots 第一条的 s 必须是 0')
    last = -1.0
    for i, s in enumerate(shots):
        t = s.get('s')
        if not isinstance(t, (int, float)) or t <= last or t >= duration:
            bad.append(f'shots[{i}] 的 s={t} 不在顺序里或超出片长 {duration:.1f}')
        else:
            last = t
        if s.get('type') not in TYPES:
            bad.append(f'shots[{i}]（{t} 秒）的 type={s.get("type")!r}，只能是 {"、".join(TYPES)}')
        if not str(s.get('note', '')).strip():
            bad.append(f'shots[{i}]（{t} 秒）没写 note：这个镜头里是什么')
        if s.get('in') not in INS:
            bad.append(f'shots[{i}] 的 in={s.get("in")!r}，只能是 {"、".join(INS)}')
    segs = bd.get('segments') or []
    if len(segs) < 3 or segs[0].get('s') != 0:
        bad.append('segments 至少 3 段，第一段的 s 必须是 0')
    last = -1.0
    for i, s in enumerate(segs):
        t = s.get('s')
        if not isinstance(t, (int, float)) or t <= last or t >= duration:
            bad.append(f'segments[{i}] 的 s={t} 不在顺序里或超出片长')
        else:
            last = t
        for k in ('name', 'what', 'does', 'need'):
            if not str(s.get(k, '')).strip():
                bad.append(f'segments[{i}] 没填 {k}')
    cards = bd.get('cards') or {}
    for key, label in CARDS:
        c = cards.get(key)
        if not isinstance(c, dict):
            bad.append(f'cards 缺 {key}（{label}）')
            continue
        for f in CARD_FIELDS:
            v = c.get(f)
            if not (v if f != 'did' else isinstance(v, list) and v and all(str(x).strip() for x in v)):
                bad.append(f'cards.{key}（{label}）没填 {f}')
        if key in ('subtitle', 'position') and not c.get('stills'):
            bad.append(f'cards.{key}（{label}）要配图：stills 至少一张')
        for j, st in enumerate(c.get('stills') or []):
            if not isinstance(st.get('t'), (int, float)) or not 0 <= st['t'] < duration or not st.get('cap'):
                bad.append(f'cards.{key}.stills[{j}] 要有片长以内的 t 和说明 cap')
            crop = st.get('crop')
            if crop is not None and not (isinstance(crop, list) and len(crop) == 4 and all(0 <= v <= 1 for v in crop)
                                         and crop[0] + crop[2] <= 1.001 and crop[1] + crop[3] <= 1.001):
                bad.append(f'cards.{key}.stills[{j}].crop 是 [x, y, 宽, 高]，都按占画面的比例写（0～1）')
    acc = bd.get('accuracy') or {}
    for k in ('measured', 'judged'):
        if not acc.get(k):
            bad.append(f'accuracy.{k} 没填：哪些是量出来的、哪些是看帧判断的，要写给看的人')
    return bad


def quoted_chars(bd):
    text = json.dumps(bd.get('cards', {}), ensure_ascii=False)
    return sum(len(m) for m in re.findall(r'“([^”]{6,})”', text))


def type_totals(shots, duration):
    tot, cnt = Counter(), Counter()
    for s in shots:
        tot[s['t']] += s['d']
        cnt[s['t']] += 1
    return {k: {'sec': round(tot[k], 1), 'pct': round(tot[k] / duration * 100, 1), 'n': cnt[k]}
            for k in sorted(tot, key=lambda k: -tot[k])}


def type_at(shots, t):
    cur = shots[0]['type']
    for s in shots:
        if t >= s['s']:
            cur = s['type']
    return cur


def cluster_colors(count, n=8, rounds=10):
    """{(r, g, b): 像素数} → 最多 n 组 [(颜色, 占比)]，大的在前。先挑又多又互相离得远的颜色做起点，
    再按最近的起点归组、取加权平均，重复几轮。只数最多的颜色会得到一串灰，所以要分组。"""
    pts = list(count.items())
    total = sum(c for _, c in pts)
    if not total:
        return []
    dist = lambda a, b: (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2
    centers = [max(pts, key=lambda p: p[1])[0]]
    while len(centers) < min(n, len(pts)):
        centers.append(max(pts, key=lambda p: p[1] ** 0.5 * min(dist(p[0], c) for c in centers))[0])
    for _ in range(rounds):
        sums = [[0, 0, 0, 0] for _ in centers]
        for rgb, c in pts:
            k = min(range(len(centers)), key=lambda i: dist(rgb, centers[i]))
            for j in range(3):
                sums[k][j] += rgb[j] * c
            sums[k][3] += c
        centers = [tuple(s[j] / s[3] for j in range(3)) if s[3] else centers[i] for i, s in enumerate(sums)]
    groups = sorted(((tuple(int(round(v)) for v in centers[i]), s[3] / total) for i, s in enumerate(sums) if s[3]),
                    key=lambda g: -g[1])
    return groups


def palette(src, shots, duration, step=16):
    """实拍画面的主要颜色和占比：每秒一帧（长片最多 300 帧）缩到 24×24，文字卡、录屏、图表不算。"""
    every = max(1, math.ceil(duration / 300))
    out = run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(src), '-an', '-vf', f'fps=1/{every},scale=24:24',
               '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'])
    raw, size, count = out.stdout, 24 * 24 * 3, Counter()
    for i in range(len(raw) // size):
        if type_at(shots, i * every) in NO_PALETTE:
            continue
        f = raw[i * size:(i + 1) * size]
        for p in range(0, size, 3):
            count[(f[p] // step * step + step // 2, f[p + 1] // step * step + step // 2, f[p + 2] // step * step + step // 2)] += 1
    total = sum(count.values())
    if not total:
        return []
    neutral = Counter({k: v for k, v in count.items() if max(k) - min(k) < 40})
    out = []                                      # 有颜色的和灰黑白的分开分组，否则颜色会被平均成一片灰
    for part, k, is_neutral in ((count - neutral, 5, False), (neutral, 3, True)):
        weight = sum(part.values()) / total
        for rgb, share in cluster_colors(part, k):
            if share * weight >= 0.02:
                out.append({'hex': '#%02x%02x%02x' % rgb, 'pct': round(share * weight * 100, 1), 'neutral': is_neutral})
    return out


def voice_stats(transcript, shots):
    """口播字数和语速的估计，来自序幕的转录文件（words 列表）：字数 ÷ 各个词的时长之和。
    转录听到的都算，同期声也在内；转录漏掉的不在内。"""
    words = [w for w in transcript.get('words', []) if w.get('type', 'word') == 'word' and w.get('text')]
    if not words:
        return None
    chars = sum(len(re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]', '', w['text'])) for w in words)
    sec = sum(max(0.0, w['end'] - w['start']) for w in words)
    return {'chars': chars, 'sec': round(sec, 1), 'cps': round(chars / sec, 1) if sec else 0}


def scale_seconds(pcts, target):
    """按占比把 target 秒分给各段：每段至少 1 秒，合计正好是 target。"""
    raw = [p * target / 100 for p in pcts]
    out = [max(1, int(r)) for r in raw]
    order = sorted(range(len(raw)), key=lambda i: raw[i] - int(raw[i]), reverse=True)
    i = 0
    while sum(out) < target:
        out[order[i % len(order)]] += 1
        i += 1
    while sum(out) > target and max(out) > 1:
        out[out.index(max(out))] -= 1
    return out


def grab(src, t, dest, vf):
    r = run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{t:.2f}', '-i', str(src),
             '-frames:v', '1', '-vf', vf, '-q:v', '4', str(dest)], timeout=120)
    return r.returncode == 0 and dest.exists()


def cmd_build(args):
    need('ffmpeg')
    out = Path(args.dir)
    scan, bd = load(out / 'scan.json'), load(out / 'breakdown.json')
    duration, src = scan['duration'], Path(scan['source'])
    bad = check(bd, duration)
    if bad:
        raise SystemExit('breakdown.json 还有 %d 处要补：\n- %s' % (len(bad), '\n- '.join(bad)))
    if not src.is_file():
        raise SystemExit(f'参考片不在原来的位置了：{src}')
    (out / 'thumbs').mkdir(exist_ok=True); (out / 'stills').mkdir(exist_ok=True)
    shots = []
    for i, s in enumerate(bd['shots']):
        e = bd['shots'][i + 1]['s'] if i + 1 < len(bd['shots']) else duration
        d = e - s['s']
        name = f'thumbs/s{i:03d}.jpg'
        grab(src, s['s'] + min(d / 2, 1.0), out / name, 'scale=120:-2')
        shots.append({'s': s['s'], 'e': round(e, 2), 'd': round(d, 2), 't': s['type'], 'note': s['note'], 'in': s['in'], 'thumb': name})
    segs = []
    for i, s in enumerate(bd['segments']):
        e = bd['segments'][i + 1]['s'] if i + 1 < len(bd['segments']) else duration
        segs.append({**{k: s[k] for k in ('s', 'name', 'what', 'does', 'need')}, 'e': round(e, 2), 'd': round(e - s['s'], 2),
                     'pct': round((e - s['s']) / duration * 100, 1)})
    for s, sec in zip(segs, scale_seconds([s['pct'] for s in segs], bd.get('target_s', 90))):
        s['target'] = sec
    cards = {}
    for key, label in CARDS:
        c = dict(bd['cards'][key], name=label)
        stills = []
        for j, st in enumerate(c.get('stills') or []):
            name = f'stills/{key}_{j}.jpg'
            x, y, w, h = st.get('crop') or (0, 0, 1, 1)
            vf = f'crop=iw*{w}:ih*{h}:iw*{x}:ih*{y},scale={480 if w / max(h, 0.01) > 0.9 else 360}:-2'
            if grab(src, st['t'], out / name, vf):
                stills.append({'src': name, 't': st['t'], 'cap': st['cap'], 'grid': bool(st.get('grid')), 'wide': w / max(h, 0.01) > 0.9})
        c['stills'] = stills
        cards[key] = c
    body = [s for s in shots if s['t'] != 'text']
    ins = Counter(s['in'] for s in shots[1:])
    stats = {'duration': round(duration, 2), 'width': scan['width'], 'height': scan['height'], 'fps': scan['fps'],
             'shots': len(shots), 'body_avg': round(sum(s['d'] for s in body) / len(body), 2) if body else 0,
             'cuts': {k: ins[k] for k in INS if ins[k]}}
    found = [out / 'transcript.json'] + sorted((out / 'transcripts').glob('*.json'))   # 后者是 transcribe_cloud.py --edit <dir> 的落点
    tr_file = Path(args.transcript) if args.transcript else next((p for p in found if p.exists()), None)
    stats['voice'] = voice_stats(load(tr_file), shots) if tr_file and tr_file.exists() else None
    q = quoted_chars(bd)
    data = {'schema_version': 1, 'id': bd.get('id') or scan['id'], 'title': bd['title'], 'summary': bd['summary'],
            'target_s': bd.get('target_s', 90), 'video': scan['proxy'], 'types': TYPES, 'ins': INS, 'picks': PICKS,
            'shots': shots, 'segs': segs, 'cards': cards, 'card_order': [k for k, _ in CARDS],
            'palette': palette(src, bd['shots'], duration), 'type_totals': type_totals(shots, duration),
            'stats': stats, 'accuracy': bd['accuracy']}
    (out / 'data.js').write_text('window.DATA = ' + json.dumps(data, ensure_ascii=False, indent=1) + ';\n', encoding='utf-8')
    shutil.copyfile(PAGE, out / 'index.html')
    print(f'{out / "index.html"}：{len(shots)} 个镜头，{len(segs)} 段，九张卡片；'
          + (f'口播约 {stats["voice"]["chars"]} 字' if stats['voice'] else '没有转录文件，网页不显示字数和语速'))
    if q > QUOTE_LIMIT:
        print(f'提醒：卡片里引了参考片原话约 {q} 字，超过 {QUOTE_LIMIT} 字。只留讲解要用的那几句，其余改成描述，原话让人点时间码去听。')
    print('看网页：benchmark.py serve --dir ' + str(out.parent) + f'，然后开 /{out.name}/index.html（直接双击 html 也能看）')


# ---------------------------------------------------------------- brief：交给决策书

def brief_text(data, picks, about=''):
    lines = [f'# 对标单：{data["title"]}', '', data['summary'], '',
             *(['## 本人的情况', '', about.strip(), ''] if about.strip() else []),
             '形式照参考片，内容换成本人的：词句、经历、观点都用本人的，不替本人编经历。', '',
             '## 九项取舍', '', '| 项 | 取舍 | 参考片的做法 | 进决策书哪一格 |', '|---|---|---|---|']
    grid = {'form': '第 2 格脊梁', 'hook': '第 4 格故事线的开头段', 'structure': '第 4 格故事线', 'copy': '第 4、5 格（文案与删留）',
            'style': '第 6 格风格', 'mix': '第 7 格画面配比', 'subtitle': '第 6 格风格备注', 'position': '第 7 格画面配比备注',
            'transition': '第 7 格节奏'}
    for key in data['card_order']:
        c = data['cards'][key]
        lines.append(f'| {c["name"]} | {picks.get(key, PICKS[0])} | {c["method"]} | {grid[key]} |')
    target = data['target_s']
    lines += ['', f'## 同款骨架（按 {target} 秒排）', '', '| 段 | 参考片 | 本片 | 它放了什么 | 本人要给什么 |', '|---|---|---|---|---|']
    for i, s in enumerate(data['segs']):
        lines.append(f'| {i + 1} {s["name"]} | {s["d"]:.1f} 秒 · {s["pct"]}% | {s["target"]} 秒 | {s["does"]} | {s["need"]} |')
    tt = data['type_totals']
    lines += ['', '## 素材配比', '', '、'.join(f'{data["types"][k]} {v["pct"]}%' for k, v in tt.items()) + '。', '',
              '## 逐项怎么换', '']
    for key in data['card_order']:
        c, pick = data['cards'][key], picks.get(key, PICKS[0])
        if pick != PICKS[2]:                          # “不要”的项不带参考片的做法
            lines += [f'**{c["name"]}（{pick}）**：{c["mine"]}', '', f'> {c["ask"]}', '']
    lines += ['取舍是“改”的项先问本人想怎么改；是“不要”的项按频道档案来。逐段向本人要素材，一段问一个问题。']
    return '\n'.join(lines) + '\n'


def picks_from_text(text, data):
    """网页“我的选择”那段话 → {项: 取舍}。按行首认取舍，再看这一行里出现了哪些项的名字
    （不按顿号拆：有的项名字里自己带顿号）。"""
    heads = (('照用', PICKS[0]), ('要改', PICKS[1]), ('不要', PICKS[2]))
    picks = {}
    for line in text.splitlines():
        pick = next((v for h, v in heads if line.strip().startswith(h)), None)
        if pick:
            head, _, rest = line.partition('。')      # 只看第一句，后面是给序幕的嘱咐
            for key in data['card_order']:
                if data['cards'][key]['name'] in head:
                    picks[key] = pick
    return picks


def cmd_brief(args):
    out = Path(args.dir)
    text = (out / 'data.js').read_text(encoding='utf-8')
    data = json.loads(text[text.index('{'):text.rindex('}') + 1])
    picks = picks_from_text(args.from_text or '', data)
    names = {data['cards'][k]['name']: k for k in data['card_order']}
    for item in args.pick or []:
        k, _, v = item.partition('=')
        k = names.get(k, k)                           # 英文键和中文名都认
        if k not in data['cards'] or v not in PICKS:
            raise SystemExit('--pick 写成 项=取舍。项：' + '、'.join(f'{k}（{data["cards"][k]["name"]}）' for k in data['card_order'])
                             + f'；取舍：{"、".join(PICKS)}')
        picks[k] = v
    dest = out / '对标单.md'
    dest.write_text(brief_text(data, picks, args.about or ''), encoding='utf-8')
    print(f'{dest}：{sum(1 for k in data["card_order"] if picks.get(k, PICKS[0]) == PICKS[0])} 项照用，'
          f'{sum(1 for v in picks.values() if v == "改")} 项要改，{sum(1 for v in picks.values() if v == "不要")} 项不要')


# ---------------------------------------------------------------- serve：能跳转播放的本机服务

def parse_range(header, size):
    """'bytes=a-b' → (起, 止)，都含；不合法或越界返回 None。"""
    m = re.fullmatch(r'bytes=(\d*)-(\d*)', (header or '').strip())
    if not m or (not m.group(1) and not m.group(2)):
        return None
    if not m.group(1):
        n = int(m.group(2))
        return (max(0, size - n), size - 1) if n else None
    a = int(m.group(1))
    b = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
    return (a, b) if a <= b and a < size else None


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_head(self):
        path = self.translate_path(self.path)
        rng = self.headers.get('Range')
        if not rng or not os.path.isfile(path):
            return super().send_head()
        size = os.path.getsize(path)
        span = parse_range(rng, size)
        if span is None:
            self.send_error(416)
            return None
        f = open(path, 'rb')
        f.seek(span[0])
        self.range_left = span[1] - span[0] + 1
        self.send_response(206)
        self.send_header('Content-Type', self.guess_type(path))
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Range', f'bytes {span[0]}-{span[1]}/{size}')
        self.send_header('Content-Length', str(self.range_left))
        self.end_headers()
        return f

    def copyfile(self, source, outputfile):
        left = getattr(self, 'range_left', None)
        if left is None:
            return super().copyfile(source, outputfile)
        self.range_left = None
        while left > 0:
            chunk = source.read(min(65536, left))
            if not chunk:
                break
            outputfile.write(chunk)
            left -= len(chunk)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()


def make_server(root, port=8766, host='127.0.0.1'):
    root = str(Path(root).resolve())
    return ThreadingHTTPServer((host, port), lambda *a, **k: Handler(*a, directory=root, **k))


def cmd_serve(args):
    root = Path(args.dir)
    if not root.is_dir():
        raise SystemExit(f'目录不存在：{root}')
    srv = make_server(root, args.port)
    pages = sorted(p.parent.name for p in root.glob('*/index.html'))
    print(f'http://127.0.0.1:{args.port}/  ' + ('  '.join(f'/{p}/index.html' for p in pages) or '（还没有拆好的参考片）'), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('scan', help='清点、切点候选、联络表、预览片')
    p.add_argument('video'); p.add_argument('--dir', required=True); p.add_argument('--id'); p.add_argument('--force', action='store_true')
    p.set_defaults(func=cmd_scan)
    p = sub.add_parser('build', help='检查 breakdown.json 并出网页')
    p.add_argument('--dir', required=True)
    p.add_argument('--transcript', help='序幕的转录文件；默认找 <dir>/transcript.json，再找 <dir>/transcripts/*.json')
    p.set_defaults(func=cmd_build)
    p = sub.add_parser('brief', help='九项取舍与同款骨架 → 对标单.md')
    p.add_argument('--dir', required=True)
    p.add_argument('--pick', nargs='*', metavar='项=取舍', help='项写英文键或中文名，如 hook=改 素材配比=不要；没提到的按照用')
    p.add_argument('--from-text', help='网页“我的选择”里复制出来的那段话，整段传进来')
    p.add_argument('--about', help='快速定位问到的本人情况，写在对标单开头')
    p.set_defaults(func=cmd_brief)
    p = sub.add_parser('strip', help='细看条：某几个时间点前后各 1 秒、每秒 10 帧')
    p.add_argument('--dir', required=True); p.add_argument('--at', nargs='+', type=float, required=True, metavar='秒')
    p.set_defaults(func=cmd_strip)
    p = sub.add_parser('serve', help='本机网页服务')
    p.add_argument('--dir', required=True); p.add_argument('--port', type=int, default=8766)
    p.set_defaults(func=cmd_serve)
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
