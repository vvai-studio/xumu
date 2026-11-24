#!/usr/bin/env python3
"""参考片拆解：参考片 → 三个框架 17 项 → 本机网页 → 蓝图、口播文案、拍摄单。规则见 references/breakdown.md。

  scan   <视频> --dir <拆解目录>      清点、找切点候选、量声音、出联络表与小体积预览片，写 scan.json 和 breakdown.json 骨架
  strip  --dir <拆解目录> --at 秒…    某几个时间点前后各 1 秒、每秒 10 帧的细看条，用来定“待看”的切点、看运镜和动效
  numbers --dir <拆解目录>            只看 shots 和 segments，先把量出来的数字打印出来（写卡片之前用）
  build  --dir <拆解目录>             检查 breakdown.json，截缩略图与示例帧，算配比、色板、语速、节奏、声音，写 data.js 和 index.html
  pick   --dir <拆解目录>             记下 17 项的取舍 → 蓝图.json 和 对标单.md
  plan   --dir <拆解目录>             检查 mine.json（本人的文案与镜头）和取舍对账 → 并进蓝图，出 口播文案.md 和 拍摄单.md
  audit  --dir <拆解目录>             只读对账：取舍冲突、每条取舍落到哪些镜头、覆盖率和参考片比，不改文件
  status --dir <拆解目录>             看这条参考片做到哪一步；--set 改进度；--workspace <工作区> 列出全部
  serve  --dir <含多个拆解目录的根>   本机网页服务（支持跳转播放），只监听 127.0.0.1
  doctor                              这台电脑能不能跑：ffmpeg、网页模板、同级的序幕

脚本只量得出来的东西：时长、切点候选、占比、色板、语速、节奏、响度。镜头属于哪一类、景别、叠加层、用了什么方法、
光线和机位，由 Agent 看联络表判断后写进 breakdown.json。蓝图.json 只由本脚本写。只用标准库和 ffmpeg。
"""
import argparse
from array import array
from collections import Counter
import datetime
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
PAGE = SKILL / 'assets' / 'page.html'
ME = 'refcheck.py'

TYPES = {'live': '实拍跟拍', 'talk': '口播出镜', 'interview': '同期声采访', 'empty': '空镜', 'screen': '录屏',
         'ai': 'AI 生成画面', 'chart': '图表与动效', 'photo': '照片图片', 'text': '文字卡'}
NO_PALETTE = {'text', 'screen', 'chart'}          # 这几类不是拍出来的画面，不进色板
NEED_SIZE = {'live', 'talk', 'interview'}         # 有人的实拍镜头要写景别
FACE_TYPES = {'talk', 'interview'}                # 真人的脸：不能用 AI 生成来顶
OVERS = {'pip': '人物小窗', 'video': 'B-roll 视频', 'image': 'B-roll 图片', 'text': '花字大字', 'graphic': '贴纸图形'}
EDIT_KINDS = {'text', 'graphic'}                  # 这两种叠加层是剪辑时做的：留在蓝图里，不进拍摄单
EDIT_BASES = {'text', 'chart'}                    # 整屏文字卡和图表动效也是剪辑时做的，来源可以写 edit
SIZES = {'far': '远景', 'full': '全景', 'mid': '中景', 'close': '近景', 'detail': '特写'}
MOVES = {'fixed': '固定', 'push': '推近', 'pull': '拉远', 'pan': '摇', 'track': '移动跟拍', 'hand': '手持晃动'}
GROUPS = {'content': '内容', 'shoot': '拍摄', 'edit': '剪辑'}
CARDS = [('form', '表现形式', 'content'), ('persona', '人设', 'content'), ('hook', '钩子', 'content'),
         ('structure', '内容结构', 'content'), ('copy', '文案形式', 'content'), ('rhythm', '节奏', 'content'),
         ('position', '景别与人物位置', 'shoot'), ('angle', '角度与运镜', 'shoot'), ('light', '光线', 'shoot'),
         ('scene', '场景与道具', 'shoot'),
         ('mix', '素材配比与 B-roll', 'edit'), ('pip', '画中画与版式', 'edit'), ('subtitle', '字幕样式', 'edit'),
         ('motion', '动态效果', 'edit'), ('transition', '转场', 'edit'), ('style', '风格、色调、字体', 'edit'),
         ('sound', 'BGM 与音效', 'edit')]
CARD_FIELDS = ('method', 'did', 'what', 'look', 'mine')
RULE_GROUPS = {'shoot', 'edit'}                    # 这两个框架的卡片要写 rule：一句照着做的规则，给拍摄单和剪辑用
NEED_STILLS = {'position', 'light', 'subtitle'}    # 这三张卡片一定要配图
INS = {'hard': '硬切', 'fade': '黑场', 'dissolve': '叠化', 'jump': '景别跳切', 'start': '开头'}
PICKS = ('照用', '改', '不要')
QUOTE_LIMIT = 150                                  # 网页里引用参考片原话的总字数上限，超了只警告
HARD, WEAK, DARK, SLOW = 0.30, 0.12, 24.0, 40.0    # 切点候选的四个门槛，见 candidates()
G_FPS, G_W = 5, 32                                 # 找黑场与叠化用的灰度小图：每秒 5 帧，32×32
A_RATE = 8000                                      # 量响度用的采样率：只判断有没有声音、哪里突然变响，够用
STATES = ('拆解中', '待拍摄', '待剪辑', '剪辑中', '已交付')
SOURCES = {'shoot': '必须实拍', 'own': '用已有素材', 'ai-image': 'AI 生成图片', 'ai-video': 'AI 生成视频',
           'web': '剪辑时截取网页', 'pdf': '剪辑时截取 PDF', 'clip': '剪辑时截取公开视频'}
CITED = {'web', 'pdf', 'clip'}                     # 从公开出处截取的画面：剪辑时打开 url 截取，学员不用准备，都算证据画面
SELF = '本人'                                      # claims 里 by 写“本人”：本人自己的经历和数字，不用网址
CLIP_MAX = 5.0                                     # 公开视频片段每段最长几秒
NUM = re.compile(r'\d+(?:[.,]\d+)*|百分之[零一二两三四五六七八九十点]+'
                 r'|[零一二两三四五六七八九十百千万亿]+多?(?:万|亿|千|块|元|澳币|美元|岁|年|个月|天|周|位|名|倍|个等级|级)')   # 一句里有几个数
FACT = re.compile(r'\d|百分之|[零一二两三四五六七八九十百千万亿]+多?(?:万|亿|千|块|元|澳币|美元|岁|年|个月|天|周|位|名|倍|个等级|级)'
                  r'|研究发现|数据显示|统计|报告显示|调查显示|官方数据|规定|法案|条例')   # 台词里讲了数字、政策的句子：要有出处
VOICES = {'on_camera': '本人原声', 'clone': '本人的克隆音', 'preset': '平台自带音色'}
SAYS = {'camera': '对着镜头说', 'record': '照稿录音', 'both': '镜头里有台词的对着镜头说，其余照稿录音',
        'tts': '剪辑时合成配音', 'none': '没有台词'}
AI_CLIP_MAX = 6.0                                  # AI 视频每段最长几秒
SAMPLE_S = 30                                      # 剪辑时先给学员看的开头样片
DEFAULT_CPS = 4.0                                  # 没有转录时按每秒 4 字估字数上限
BLUEPRINT = '蓝图.json'
NEXT_LINE = '素材拍好了，按蓝图剪'


def run(cmd, timeout=1800, **kw):
    return subprocess.run(cmd, capture_output=True, timeout=timeout, **kw)


def need(tool):
    if not shutil.which(tool):
        raise SystemExit(f'找不到 {tool}：装了序幕就运行它的 setup_env.py，没装就自己装 ffmpeg')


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


def over_kinds(shot):
    """镜头的叠加层 → [{'kind', 'box', …}]。breakdown.json 里可以只写种类的字符串。"""
    out = []
    for o in shot.get('over') or []:
        out.append({'kind': o} if isinstance(o, str) else dict(o))
    return out


def skeleton(scan):
    blank = lambda s, how: {'s': s, 'type': '', 'size': '', 'move': '', 'note': '', 'in': how, 'over': []}
    shots = [blank(0.0, 'start')]
    for c in scan['candidates']:
        if c['kind'] in ('hard', 'fade'):             # 待看的两类不预填，看过联络表再手工加
            shots.append(blank(c['t'], c['kind']))

    def card(group):
        c = {'method': '', 'did': [], 'what': '', 'look': '', 'mine': '', 'stills': []}
        if group in RULE_GROUPS:
            c['rule'] = ''
        return c
    return {'id': scan['id'], 'title': '', 'summary': '', 'target_s': 90,
            'shots': shots, 'segments': [{'s': 0.0, 'name': '钩子', 'what': '', 'does': '', 'need': ''}],
            'cards': {k: card(g) for k, _, g in CARDS},
            'accuracy': {'measured': [], 'judged': [], 'issues': [], 'skipped': []}}


def audio_envelope(path):
    """每 0.1 秒一个响度（dBFS 取整，最低 -90）。只用来判断有没有声音、间隙里响不响、哪里突然变响。"""
    out = run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-vn', '-ac', '1', '-ar', str(A_RATE), '-f', 's16le', '-'])
    raw = out.stdout[:len(out.stdout) // 2 * 2]
    pcm = array('h')
    pcm.frombytes(raw)
    if sys.byteorder == 'big':
        pcm.byteswap()
    win, env = A_RATE // 10, []
    for i in range(0, len(pcm) - win + 1, win):
        ms = sum(x * x for x in pcm[i:i + win]) / win
        env.append(max(-90, round(10 * math.log10(ms / 32768 ** 2))) if ms > 0 else -90)
    return env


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
    scan = {'schema_version': 2, 'id': args.id or out.name, 'source': str(src), **info,
            'candidates': cands, 'sheets': sheets, 'proxy': proxy.name,
            'audio': {'step_s': 0.1, 'env': audio_envelope(src)} if info['has_audio'] else None}
    dump(out / 'scan.json', scan)
    made = ''
    if not (out / 'breakdown.json').exists():
        dump(out / 'breakdown.json', skeleton(scan))
        made = '；breakdown.json 骨架已写好，镜头起点按候选预填'
    kinds = Counter(c['kind'] for c in cands)
    print(f'{src.name}：{clock(info["duration"])}，{info["width"]}×{info["height"]}，{info["fps"]} 帧，'
          + ('有声音，响度已量' if info['has_audio'] else '没有声音'))
    print(f'切点候选 {len(cands)} 个：硬切 {kinds["hard"]}、黑场 {kinds["fade"]}，已预填；'
          f'待看 {kinds["weak"] + kinds["dissolve"]} 个没预填（scan.json 里 review 为 true 的）')
    review = ' '.join(str(c['t']) for c in cands if c['review'])
    if review:
        print(f'待看的用细看条定：{ME} strip --dir {out} --at {review}')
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

def check(bd, duration, cards=True):
    """breakdown.json 的问题列表；空列表才往下做。cards=False 只查镜头和段落。"""
    bad = []
    for k in ('title', 'summary') if cards else ():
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
        size = s.get('size') or ''
        if size not in SIZES and (size or s.get('type') in NEED_SIZE):
            bad.append(f'shots[{i}]（{t} 秒）的 size={size!r}：实拍、口播、采访镜头要写景别，只能是 {"、".join(SIZES)}')
        if (s.get('move') or 'fixed') not in MOVES:
            bad.append(f'shots[{i}] 的 move={s.get("move")!r}，只能是 {"、".join(MOVES)}（固定可以不写）')
        for o in over_kinds(s):
            if o.get('kind') not in OVERS:
                bad.append(f'shots[{i}]（{t} 秒）的叠加层 {o.get("kind")!r}，只能是 {"、".join(OVERS)}')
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
    given = bd.get('cards') or {}
    for key, label, group in CARDS if cards else ():
        c = given.get(key)
        if not isinstance(c, dict):
            bad.append(f'cards 缺 {key}（{label}）')
            continue
        absent = bool(c.get('absent'))                # 参考片没有这一项（没有画中画、没有 BGM）：只写 did 和 mine
        fields = ('did', 'mine') if absent else CARD_FIELDS + (('rule',) if group in RULE_GROUPS else ())
        for f in fields:
            v = c.get(f)
            if not (str(v or '').strip() if f != 'did' else isinstance(v, list) and v and all(str(x).strip() for x in v)):
                bad.append(f'cards.{key}（{label}）没填 {f}')
        if key in NEED_STILLS and not absent and not c.get('stills'):
            bad.append(f'cards.{key}（{label}）要配图：stills 至少一张')
        for j, st in enumerate(c.get('stills') or []):
            if not isinstance(st.get('t'), (int, float)) or not 0 <= st['t'] < duration or not st.get('cap'):
                bad.append(f'cards.{key}.stills[{j}] 要有片长以内的 t 和说明 cap')
            crop = st.get('crop')
            if crop is not None and not (isinstance(crop, list) and len(crop) == 4 and all(0 <= v <= 1 for v in crop)
                                         and crop[0] + crop[2] <= 1.001 and crop[1] + crop[3] <= 1.001):
                bad.append(f'cards.{key}.stills[{j}].crop 是 [x, y, 宽, 高]，都按占画面的比例写（0～1）')
    acc = bd.get('accuracy') or {}
    for k in ('measured', 'judged') if cards else ():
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


def count_chars(text):
    return len(re.sub(r'[^一-鿿A-Za-z0-9]', '', str(text or '')))


def spoken_words(transcript):
    """序幕的转录文件（words 列表）→ [{'start', 'end', 'n'}]，n 是这个词的字数。"""
    out = []
    for w in (transcript or {}).get('words', []):
        if w.get('type', 'word') == 'word' and w.get('text'):
            out.append({'start': float(w['start']), 'end': float(w['end']), 'n': count_chars(w['text'])})
    return out


def voice_stats(words, lo=0.0, hi=float('inf')):
    """口播字数和语速的估计：字数 ÷ 各个词的时长之和，只算起点落在 [lo, hi) 里的词。
    转录听到的都算，同期声也在内；转录漏掉的不在内。"""
    inside = [w for w in words if lo <= w['start'] < hi]
    if not inside:
        return None
    chars = sum(w['n'] for w in inside)
    sec = sum(max(0.0, w['end'] - w['start']) for w in inside)
    return {'chars': chars, 'sec': round(sec, 1), 'cps': round(chars / sec, 1) if sec else 0}


def middle(values):
    values = sorted(values)
    return values[len(values) // 2] if values else None


def audio_stats(env, cuts, words, unheard=()):
    """声音的粗量。脚本听不出是什么声音，只回答三件事：人声间隙里还响不响（多半是 BGM 或环境声）、
    声音从第几秒到第几秒、哪些切点上正好有一下突然变响（可能是音效）。有转录时按词的时间分人声和间隙，
    没有时只能按响度的高低两头估。unheard 是有人说话、转录却没认出来的时段：不能当成间隙。"""
    if not env:
        return None
    loud = [i for i, v in enumerate(env) if v > -50]
    if not loud:
        return {'silent': True}
    lo, hi = loud[0], loud[-1]
    in_word = [False] * len(env)
    for w in words:
        for i in range(max(0, int(w['start'] * 10)), min(len(env), int(w['end'] * 10) + 1)):
            in_word[i] = True
    for a, b in unheard:
        for i in range(max(0, int(a * 10)), min(len(env), int(b * 10) + 1)):
            in_word[i] = True
    if words:
        basis = 'transcript'
        speech = middle([env[i] for i in range(len(env)) if in_word[i]])
        gaps = [i for i in range(lo, hi + 1) if not any(in_word[max(0, i - 2):i + 3])]   # 离任何一个词至少 0.2 秒
        gap = middle([env[i] for i in gaps])
    else:
        basis = 'loudness'
        body = sorted(env[lo:hi + 1])
        speech, gap, gaps = body[int(len(body) * 0.75)], body[int(len(body) * 0.1)], []
    starts = [w['start'] for w in words]
    hits = []
    for i in range(3, len(env)):
        t = i / 10
        if env[i] - min(env[i - 3:i]) >= 9 and env[i] >= (speech if speech is not None else -30) - 8:
            if any(abs(t - s) <= 0.15 for s in starts):
                continue                              # 一句话的开头也会突然变响，不算
            if any(lo_ - 0.15 <= t <= hi_ for lo_, hi_ in unheard):
                continue                              # 转录漏掉的说话声同理
            if not hits or t - hits[-1] > 0.3:
                hits.append(t)
    on_cut = [c for c in cuts if any(abs(c - h) <= 0.25 for h in hits)]
    bed = None if gap is None else bool(gap > -45 and speech - gap < 24)
    return {'basis': basis, 'speech_db': speech, 'gap_db': gap, 'gap_s': round(len(gaps) / 10, 1), 'bed': bed,
            'head_s': round(lo / 10, 1), 'tail_s': round((hi + 1) / 10, 1),
            'hits': len(hits), 'cuts': len(cuts), 'cut_hits': [round(c, 2) for c in on_cut],
            'unheard_s': round(sum(b - a for a, b in unheard), 1)}


SEG_MIN_S, HOOK_MAX_S = 3, 8       # 折算骨架时每段至少 3 秒；钩子按参考片的秒数保留，最多 8 秒


def seg_floors(durs, target):
    """每段的最少秒数。长片压成短片时按占比折算，钩子会只剩一两秒：钩子保留参考片的秒数（3～8 秒），其余每段至少 3 秒。
    放不下（段太多、片太短）就退回每段 1 秒。"""
    if not durs:
        return []
    floors = [SEG_MIN_S] * len(durs)
    floors[0] = max(SEG_MIN_S, min(HOOK_MAX_S, round(durs[0])))
    return floors if sum(floors) <= target else [1] * len(durs)


def scale_seconds(pcts, target, floors=None):
    """按占比把 target 秒分给各段，每段不少于 floors（默认 1 秒），合计正好是 target。"""
    floors = floors or [1] * len(pcts)
    # 先把按占比不够最少秒数的段定在最少秒数，剩下的时间再按占比分给其余段（拿掉几段后占比合计不到 100 也照样分满）
    fixed, raw = set(), [0.0] * len(pcts)
    while True:
        rest = [i for i in range(len(pcts)) if i not in fixed]
        left = target - sum(floors[i] for i in fixed)
        total = sum(pcts[i] for i in rest) or 1
        for i in rest:
            raw[i] = pcts[i] * left / total
        for i in fixed:
            raw[i] = floors[i]
        low = [i for i in rest if raw[i] < floors[i]]
        if not low or len(low) == len(rest):
            break
        fixed |= set(low)
    out = [max(f, int(r)) for f, r in zip(floors, raw)]
    order = sorted(range(len(raw)), key=lambda i: raw[i] - int(raw[i]), reverse=True)
    i = 0
    while sum(out) < target:
        out[order[i % len(order)]] += 1
        i += 1
    while sum(out) > target:
        spare = [j for j in range(len(out)) if out[j] > floors[j]]
        if not spare:
            break
        j = max(spare, key=lambda j: (out[j] - floors[j], out[j]))
        out[j] -= 1
    return out


def grab(src, t, dest, vf):
    r = run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{t:.2f}', '-i', str(src),
             '-frames:v', '1', '-vf', vf, '-q:v', '4', str(dest)], timeout=120)
    return r.returncode == 0 and dest.exists()


def spread(shots, key, labels, duration, only=None):
    """按镜头的某个字段分时长：{值: {'sec', 'pct', 'n'}}，大的在前。"""
    tot, cnt = Counter(), Counter()
    for s in shots:
        for v in (s[key] if isinstance(s[key], list) else [s[key]]):
            if v in labels and (only is None or s['t'] in only):
                tot[v] += s['d']; cnt[v] += 1
    return {k: {'sec': round(tot[k], 1), 'pct': round(tot[k] / duration * 100, 1), 'n': cnt[k]}
            for k in sorted(tot, key=lambda k: -tot[k])}


def read_data(out):
    file = Path(out) / 'data.js'
    if not file.exists():
        raise SystemExit(f'{out} 还没有出过网页：先 {ME} build --dir {out}')
    text = file.read_text(encoding='utf-8')
    return json.loads(text[text.index('{'):text.rindex('}') + 1])


def write_plan_js(out, bp):
    """网页的“口播文案”“拍摄单”两页和已记下的取舍读 plan.js；还没有时是 null。"""
    plan = None
    if bp and bp.get('mine'):
        segs = [{**s, 'shots': [{**sh, 'how': cited_how(sh), 'over': [{**o, 'how': cited_how(o)} for o in sh['over']]} for sh in s['shots']]}
                for s in bp['mine']['segments']]           # 网页的“怎么拍”和拍摄单一样：截取网页的层写清网址和要划的原句
        plan = {'status': bp['status'], 'voice': bp['voice'], 'voice_label': VOICES[bp['voice']['mode']],
                'segments': segs, 'props': bp['mine'].get('props') or [], 'totals': bp['mine']['totals'],
                'target_s': bp['mine']['totals']['film_s'], 'next_line': NEXT_LINE, 'footage': str(Path(out).resolve() / '素材'),
                'sources': SOURCES, 'types': TYPES, 'overs': OVERS, 'says': SAYS, 'record_note': record_note(bp),
                'claims': source_rows(bp)[0], 'unsourced': source_rows(bp)[2], 'checks': bp['mine'].get('checks'),
                'applied': {k: {'name': p['name'], 'pick': p['pick'], 'applied_to': p['applied_to'], 'status': p.get('status')}
                            for k, p in bp['picks'].items() if 'applied_to' in p}}
    picked = None                                 # 蓝图里记下的取舍：网页按它显示，免得和蓝图对不上
    if bp:
        picked = {'revision': bp['revision'], 'picks': {k: {'pick': p['pick'], 'change': p.get('change', '')} for k, p in bp['picks'].items()},
                  'conflicts': bp.get('conflicts') or []}
    (Path(out) / 'plan.js').write_text('window.PLAN = ' + json.dumps(plan, ensure_ascii=False, indent=1) + ';\n'
                                       + 'window.PICKED = ' + json.dumps(picked, ensure_ascii=False) + ';\n', encoding='utf-8')


def find_transcript(out, given=None):
    """转录文件：指定的，或 <dir>/transcript.json，或序幕 transcribe_cloud.py --edit <dir> 落在 <dir>/transcripts/ 的。"""
    if given:
        return Path(given)
    return next((f for f in [out / 'transcript.json', *sorted((out / 'transcripts').glob('*.json'))] if f.exists()), None)


def timeline(scan, bd, words):
    """镜头、段落和量出来的数字。只看 breakdown.json 的 shots 和 segments，不看卡片。"""
    duration = scan['duration']
    shots = []
    for i, s in enumerate(bd['shots']):
        e = bd['shots'][i + 1]['s'] if i + 1 < len(bd['shots']) else duration
        shots.append({'s': s['s'], 'e': round(e, 2), 'd': round(e - s['s'], 2), 't': s['type'], 'note': s['note'], 'in': s['in'],
                      'size': s.get('size') or '', 'move': s.get('move') or ('fixed' if s['type'] in NEED_SIZE else ''),
                      'over': [o['kind'] for o in over_kinds(s)],
                      'box': '；'.join(o['box'] for o in over_kinds(s) if o.get('box'))})
    segs = []
    for i, s in enumerate(bd['segments']):
        e = bd['segments'][i + 1]['s'] if i + 1 < len(bd['segments']) else duration
        inside = [x for x in shots if s['s'] <= x['s'] < e]
        voice = voice_stats(words, s['s'], e)
        segs.append({'id': f's{i + 1:02d}', **{k: s.get(k, '') for k in ('s', 'name', 'what', 'does', 'need')}, 'e': round(e, 2),
                     'd': round(e - s['s'], 2), 'pct': round((e - s['s']) / duration * 100, 1), 'shots': len(inside),
                     'shot_avg': round((e - s['s']) / max(1, len(inside)), 1),
                     'chars': voice['chars'] if voice else None, 'cps': voice['cps'] if voice else None})
    target = bd.get('target_s', 90)
    for s, sec in zip(segs, scale_seconds([s['pct'] for s in segs], target, seg_floors([s['d'] for s in segs], target))):
        s['target'] = sec
    body = [s for s in shots if s['t'] != 'text']
    ins = Counter(s['in'] for s in shots[1:])
    # 口播、采访镜头里转录的词盖不到四成时长：多半是转录漏了（方言、同期声），这些时段不能当人声间隙
    heard = lambda s: sum(min(w['end'], s['e']) - w['start'] for w in words if s['s'] <= w['start'] < s['e'])
    unheard = [(s['s'], s['e']) for s in shots if words and s['t'] in FACE_TYPES and heard(s) < s['d'] * 0.4]
    env = (scan.get('audio') or {}).get('env') or []
    stats = {'duration': round(duration, 2), 'width': scan['width'], 'height': scan['height'], 'fps': scan['fps'],
             'shots': len(shots), 'body_avg': round(sum(s['d'] for s in body) / len(body), 2) if body else 0,
             'cuts': {k: ins[k] for k in INS if ins[k]}, 'cuts_per_min': round((len(shots) - 1) / duration * 60, 1),
             'voice': voice_stats(words), 'overs': spread(shots, 'over', OVERS, duration),
             'sizes': spread(shots, 'size', SIZES, duration), 'moves': spread(shots, 'move', MOVES, duration),
             'audio': audio_stats(env, [s['s'] for s in shots[1:]], words, unheard) if scan.get('has_audio') else None,
             'unheard': [[a, b] for a, b in unheard]}
    return shots, segs, stats


def audio_line(a):
    """声音粗量的一句话。"""
    if not a:
        return '这条片子没有声音。'
    if a.get('silent'):
        return '有音轨，但全程几乎没有声音。'
    bed = ('口播几乎没有停顿，量不出间隙里响不响' if a['bed'] is None else
           f'人声间隙里一直有声音（间隙约 {a["gap_db"]} dB，人声约 {a["speech_db"]} dB，量了 {a["gap_s"]} 秒间隙），多半有 BGM 或环境声' if a['bed'] else
           f'人声间隙基本安静（间隙约 {a["gap_db"]} dB，人声约 {a["speech_db"]} dB），多半没有 BGM')
    return (f'粗量，没有听：{bed}。声音从 {clock(a["head_s"])} 到 {clock(a["tail_s"])}。{a["cuts"]} 个切点里有 {len(a["cut_hits"])} 个正好有一下突然变响'
            + ('（' + ' '.join(clock(c) for c in a['cut_hits'][:12]) + '）' if a['cut_hits'] else '') + '。'
            + (f'有 {a["unheard_s"]} 秒是有人说话但转录没认出来的，没有算进间隙。' if a.get('unheard_s') else ''))


def transcript_note(tr_file, stats):
    lines = [f'转录：{tr_file}' if tr_file else '转录：没有转录文件，不出字数和语速，声音只能按响度的高低两头估']
    if stats['unheard']:
        lines.append('提醒：这些口播、采访镜头里转录出来的词很少，多半是漏了（方言、同期声）：'
                     + '、'.join(f'{clock(a)}–{clock(b)}' for a, b in stats['unheard'][:12])
                     + '。字数和语速没算上它们，写进 accuracy.issues；它们也不算人声间隙。')
    return lines


def cmd_numbers(args):
    out = Path(args.dir)
    scan, bd = load(out / 'scan.json'), load(out / 'breakdown.json')
    bad = check(bd, scan['duration'], cards=False)
    if bad:
        raise SystemExit('shots 和 segments 还有 %d 处要补，补完才量得出数字：\n- %s' % (len(bad), '\n- '.join(bad)))
    tr_file = find_transcript(out, args.transcript)
    words = spoken_words(load(tr_file)) if tr_file and tr_file.exists() else []
    shots, segs, S = timeline(scan, bd, words)
    table = lambda rows, labels, unit='pct': '、'.join(f'{labels[k]} {v[unit]}{"%" if unit == "pct" else " 个"}' for k, v in rows.items()) or '没有'
    print(f'节奏：{len(shots)} 个镜头，每分钟切 {S["cuts_per_min"]} 次，不算文字卡平均 {S["body_avg"]} 秒一个镜头'
          + (f'；口播约 {S["voice"]["chars"]} 字，约每秒 {S["voice"]["cps"]} 字' if S['voice'] else ''))
    print('素材配比：' + table(type_totals(shots, scan['duration']), TYPES))
    print('叠加层占全片：' + table(S['overs'], OVERS))
    print('景别：' + table(S['sizes'], SIZES) + '；运镜：' + table(S['moves'], MOVES, 'n'))
    print('转场：' + ('、'.join(f'{INS[k]} {n} 个' for k, n in S['cuts'].items()) or '没有切点'))
    for s in segs:
        print(f'  {s["id"]} {s["name"] or "（没起名）"}：{s["d"]:.1f} 秒 · {s["pct"]}%，{s["shots"]} 个镜头，每镜 {s["shot_avg"]} 秒'
              + (f'，{s["chars"]} 字，每秒 {s["cps"]} 字' if s['chars'] is not None else ''))
    print('声音：' + audio_line(S['audio']))
    for line in transcript_note(tr_file, S):
        print(line)
    print('这些数字会自动显示在对应的卡片上；卡片的 did 里写它们说明了什么，不用重抄。')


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
    tr_file = find_transcript(out, args.transcript)
    words = spoken_words(load(tr_file)) if tr_file and tr_file.exists() else []
    shots, segs, stats = timeline(scan, bd, words)
    for i, s in enumerate(shots):
        s['thumb'] = f'thumbs/s{i:03d}.jpg'
        grab(src, s['s'] + min(s['d'] / 2, 1.0), out / s['thumb'], 'scale=120:-2')
    cards = {}
    for key, label, group in CARDS:
        c = dict(bd['cards'][key], name=label, group=group, absent=bool(bd['cards'][key].get('absent')))
        stills = []
        for j, st in enumerate(c.get('stills') or []):
            name = f'stills/{key}_{j}.jpg'
            x, y, w, h = st.get('crop') or (0, 0, 1, 1)
            vf = f'crop=iw*{w}:ih*{h}:iw*{x}:ih*{y},scale={480 if w / max(h, 0.01) > 0.9 else 360}:-2'
            if grab(src, st['t'], out / name, vf):
                stills.append({'src': name, 't': st['t'], 'cap': st['cap'], 'grid': bool(st.get('grid')), 'wide': w / max(h, 0.01) > 0.9})
        c['stills'] = stills
        cards[key] = c
    q = quoted_chars(bd)
    data = {'schema_version': 2, 'id': bd.get('id') or scan['id'], 'title': bd['title'], 'summary': bd['summary'],
            'target_s': bd.get('target_s', 90), 'video': scan['proxy'], 'types': TYPES, 'ins': INS, 'picks': PICKS,
            'groups': GROUPS, 'overs': OVERS, 'sizes': SIZES, 'moves': MOVES, 'sample_s': SAMPLE_S,
            'shots': shots, 'segs': segs, 'cards': cards, 'card_order': [k for k, _, _ in CARDS],
            'palette': palette(src, bd['shots'], duration), 'type_totals': type_totals(shots, duration),
            'stats': stats, 'accuracy': bd['accuracy']}
    (out / 'data.js').write_text('window.DATA = ' + json.dumps(data, ensure_ascii=False, indent=1) + ';\n', encoding='utf-8')
    write_plan_js(out, load(out / BLUEPRINT) if (out / BLUEPRINT).exists() else None)
    shutil.copyfile(PAGE, out / 'index.html')
    print(f'{out / "index.html"}：{len(shots)} 个镜头，{len(segs)} 段，{len(CARDS)} 张卡片；'
          + (f'口播约 {stats["voice"]["chars"]} 字' if stats['voice'] else '没有转录文件，网页不显示字数和语速'))
    if q > QUOTE_LIMIT:
        print(f'提醒：卡片里引了参考片原话约 {q} 字，超过 {QUOTE_LIMIT} 字。只留讲解要用的那几句，其余改成描述，原话让人点时间码去听。')
    for line in transcript_note(tr_file, stats):
        print(line)
    print(f'看网页：{ME} serve --dir {out.parent}，然后开 /{out.name}/index.html（直接双击 html 也能看）')


# ---------------------------------------------------------------- pick：取舍 → 蓝图

def today():
    return datetime.date.today().isoformat()


def cell(text):
    return str(text or '').replace('|', '／').replace('\n', ' ').strip()


def parse_picks(text, data):
    """网页“我的取舍”那段话 → {项: {'pick', 'change'}}。一行一项，用竖线分开：
        改｜钩子｜想用提问开头
        不要｜光线
        不要｜拍摄框架          （整个框架）
        其余照用                （或“全部照用”）
    读不出任何一行取舍、也没有“其余照用 / 全部照用”时报错，不当成全部照用。"""
    names = {data['cards'][k]['name']: [k] for k in data['card_order']}
    for g, label in GROUPS.items():
        names[label] = names[label + '框架'] = [k for k in data['card_order'] if data['cards'][k]['group'] == g]
    picks, marker = {}, False
    for line in (text or '').splitlines():
        parts = [p.strip() for p in re.split(r'[｜|]', line.strip())]
        if parts[0] in ('其余照用', '全部照用'):
            marker = True
        if parts[0] not in PICKS or len(parts) < 2:
            continue
        if parts[1] not in names:
            raise SystemExit(f'不认识的项“{parts[1]}”。项的名字：' + '、'.join(data['cards'][k]['name'] for k in data['card_order']))
        for k in names[parts[1]]:
            picks[k] = {'pick': parts[0], 'change': parts[2] if parts[0] == PICKS[1] and len(parts) > 2 else ''}
    if not picks and not marker:
        raise SystemExit('这段话里没有读到取舍。要的是网页“骨架与取舍”页里复制出来的那段，'
                         '每行像“改｜钩子｜想怎么改”“不要｜光线”，末尾是“其余照用”或“全部照用”。')
    return picks


def measured_for(data, kept):
    """量出来的数字，进蓝图给剪辑用。取舍是“不要”的项，它的数字不带。"""
    S, m = data['stats'], {}
    named = lambda table, labels: {labels[k]: v['pct'] for k, v in table.items()}
    if kept('rhythm'):
        m['cuts_per_min'], m['shot_avg_s'] = S['cuts_per_min'], S['body_avg']
        if S.get('voice'):
            m['chars_per_s'] = S['voice']['cps']
    if kept('mix'):
        m['type_pct'] = named(data['type_totals'], TYPES)
    if kept('mix') or kept('pip'):
        if S['overs']:
            m['over_pct'] = named(S['overs'], OVERS)
    if kept('position') and S['sizes']:
        m['size_pct'] = named(S['sizes'], SIZES)
    if kept('angle') and S['moves']:
        m['move_n'] = {MOVES[k]: v['n'] for k, v in S['moves'].items()}
    if kept('transition'):
        m['cut_n'] = {INS[k]: n for k, n in S['cuts'].items()}
    if kept('style') and data['palette']:
        m['palette'] = [p['hex'] for p in data['palette']]
    if kept('sound') and S.get('audio') and not S['audio'].get('silent'):
        a = S['audio']
        m['audio'] = {'bed_in_gaps': a['bed'], 'speech_db': a['speech_db'], 'gap_db': a['gap_db'],
                      'cuts_with_hit': len(a['cut_hits']), 'cuts': a['cuts']}
    return m


def resolve_drops(data, names):
    """--drop 给的段名或编号 → 段编号；认不出的报错。"""
    ids = {s['id']: s['id'] for s in data['segs']} | {s['name']: s['id'] for s in data['segs'] if s.get('name')}
    bad = [n for n in names if n not in ids]
    if bad:
        raise SystemExit('--drop 认不出 ' + '、'.join(bad) + '；骨架的段：' + '、'.join(f'{s["id"]} {s["name"]}' for s in data['segs']))
    out = [ids[n] for n in names]
    if data['segs'] and data['segs'][0]['id'] in out:
        raise SystemExit('钩子那一段不能拿掉：开头换写法用“钩子=改”')
    if len(out) >= len(data['segs']) - 1:
        raise SystemExit('拿掉的段太多，至少留两段；结构全部按本人的来，就把内容结构选“不要”')
    return out


def make_blueprint(data, scan, picks, about, target, old=None, drops=None, resolves=None):
    old = old or {}
    target = int(target or old.get('target_s') or data['target_s'])
    w, h = scan['width'], scan['height']
    aspect = '9:16' if h > w * 1.4 else '16:9' if w > h * 1.4 else '1:1' if abs(w - h) < min(w, h) * 0.1 else f'{w}:{h}'
    table = {}
    for key in data['card_order']:
        c, p = data['cards'][key], picks.get(key) or {'pick': PICKS[0], 'change': ''}
        row = {'name': c['name'], 'group': c['group'], 'pick': p['pick']}
        if p['pick'] != PICKS[2]:                     # “不要”的项不带参考片的做法
            row['method'] = '参考片没有这一项' if c['absent'] else c['method']
            if c['group'] in RULE_GROUPS:
                row['rule'] = '参考片没有这一项：不加' if c['absent'] else c['rule']
        if p['pick'] == PICKS[1]:
            row['change'] = p.get('change') or ''
        table[key] = row
    kept = lambda k: table[k]['pick'] != PICKS[2]
    conflicts = detect_conflicts(table, old.get('conflicts'), resolves)   # 取舍之间打架的地方：让本人二选一，不默默取其一
    for c in conflicts:
        for k, note in (chosen_option(c) or {}).get('note', {}).items():
            table[k]['resolved'] = note
    bp = {'schema_version': 1, 'kind': 'vvai-xumu-refcheck/blueprint', 'id': data['id'], 'title': data['title'],
          'summary': data['summary'], 'status': STATES[0], 'revision': int(old.get('revision', 0)) + 1, 'updated': today(),
          'ref': {'source': scan['source'], 'duration_s': round(scan['duration'], 1), 'width': w, 'height': h},
          'about': (about if about is not None else old.get('about')) or '', 'target_s': target, 'aspect': aspect,
          'sample_s': SAMPLE_S, 'picks': table, 'conflicts': conflicts, 'measured': measured_for(data, kept)}
    if kept('structure'):
        # 内容结构选“改”时可以拿掉几段（--drop），剩下的段按占比重新分满目标时长；“照用”就不拿
        dropped = set(drops if drops is not None else old.get('dropped') or []) if table['structure']['pick'] == PICKS[1] else set()
        segs = [s for s in data['segs'] if s['id'] not in dropped]
        secs = scale_seconds([s['pct'] for s in segs], target, seg_floors([s['d'] for s in segs], target))
        bp['segments'] = [{'id': s['id'], 'name': s['name'], 'what': s['what'], 'does': s['does'], 'need': s['need'],
                           'ref_s': s['d'], 'ref_pct': s['pct'], 'target_s': sec} for s, sec in zip(segs, secs)]
        if dropped:
            bp['dropped'] = [s['id'] for s in data['segs'] if s['id'] in dropped]
            bp['dropped_names'] = [s['name'] for s in data['segs'] if s['id'] in dropped]
    else:
        bp['segments'] = []
        bp['segments_note'] = '内容结构选了“不要”：骨架不照参考片，段落按本人自己的结构排，写在 mine.json 里。'
    bp['voice'], bp['mine'] = old.get('voice'), old.get('mine')
    return bp


def measured_lines(m):
    out = []
    if 'cuts_per_min' in m:
        out.append(f'节奏：每分钟切 {m["cuts_per_min"]} 次，不算文字卡平均 {m["shot_avg_s"]} 秒一个镜头'
                   + (f'，口播约每秒 {m["chars_per_s"]} 字' if 'chars_per_s' in m else '') + '。')
    for key, label in (('type_pct', '素材配比'), ('over_pct', '叠加层占全片'), ('size_pct', '景别')):
        if m.get(key):
            out.append(f'{label}：' + '、'.join(f'{k} {v}%' for k, v in m[key].items()) + '。')
    for key, label in (('move_n', '运镜'), ('cut_n', '转场')):
        if m.get(key):
            out.append(f'{label}：' + '、'.join(f'{k} {v} 个' for k, v in m[key].items()) + '。')
    if m.get('palette'):
        out.append('色板：' + ' '.join(m['palette']) + '。')
    if m.get('audio'):
        a = m['audio']
        bed = {True: '人声间隙里一直有声音，多半有 BGM 或环境声', False: '人声间隙基本安静，多半没有 BGM', None: '口播没有停顿，量不出有没有 BGM'}[a['bed_in_gaps']]
        out.append(f'声音（粗量，没有听）：{bed}；{a["cuts"]} 个切点里有 {a["cuts_with_hit"]} 个正好有一下突然变响。')
    return out


def brief_text(bp):
    """给人看的对标单，由蓝图生成。"""
    lines = [f'# 对标单：{bp["title"]}', '', bp['summary'], '']
    if bp.get('about'):
        lines += ['## 本人的情况', '', bp['about'].strip(), '']
    lines += [f'进度：{bp["status"]}。目标时长 {bp["target_s"]} 秒，画幅 {bp["aspect"]}。', '',
              '形式照参考片，内容换成本人的：词句、经历、观点都用本人的，不替本人编经历；素材和音乐不照搬。', '']
    for g, label in GROUPS.items():
        lines += [f'## {label}框架', '', '| 项 | 取舍 | 参考片的做法 | 照着做 |', '|---|---|---|---|']
        for p in bp['picks'].values():
            if p['group'] != g:
                continue
            if p['pick'] == PICKS[2]:
                how, method = '不照参考片，按本人自己的来', ''
            elif p['pick'] == PICKS[1]:
                how, method = '改成：' + (p.get('change') or '先问本人想怎么改'), p['method']
            else:
                how, method = p.get('rule') or '见拆解网页这一项的“换成你的”', p['method']
            if p.get('resolved'):
                how += f'（取舍冲突已定：{p["resolved"]}）'
            lines.append(f'| {cell(p["name"])} | {p["pick"]} | {cell(method)} | {cell(how)} |')
        lines.append('')
    if bp['segments']:
        lines += [f'## 同款骨架（按 {bp["target_s"]} 秒排）', '', '| 段 | 参考片 | 本片 | 它放了什么 | 本人要给什么 |', '|---|---|---|---|---|']
        for s in bp['segments']:
            lines.append(f'| {s["id"]} {cell(s["name"])} | {s["ref_s"]:.1f} 秒 · {s["ref_pct"]}% | {s["target_s"]} 秒 | {cell(s["does"])} | {cell(s["need"])} |')
        lines.append('')
        if bp.get('dropped'):
            lines += ['拿掉的段：' + '、'.join(f'{i} {n}' for i, n in zip(bp['dropped'], bp.get('dropped_names') or bp['dropped']))
                      + '。它们的时间已经分给上面的段。', '']
        elif bp['picks'].get('structure', {}).get('pick') == PICKS[1]:
            lines += ['内容结构选了“改”：改法里要拿掉哪几段，用 pick --drop 记下，骨架才会重新排；秒数不合适的段在 mine.json 里写 target_s。', '']
    else:
        lines += ['## 骨架', '', bp.get('segments_note', ''), '']
    open_ = conflict_lines(bp.get('conflicts') or [])
    if open_:
        lines += ['## 取舍冲突（要本人二选一）', '', *[f'- {c}' for c in open_], '',
                  '在拆解网页上方的“取舍冲突”里选，或直接问本人，再跑 pick --resolve 冲突编号=选项。没定之前不能出拍摄单。', '']
    checks = (bp.get('mine') or {}).get('checks')
    if checks:
        lines += ['## 取舍落实', '', '| 项 | 取舍 | 落到哪 | 状态 |', '|---|---|---|---|']
        label = {'global': '全片规则', 'ok': '有落点', 'thin': '没落实到位'}
        for p in bp['picks'].values():
            if 'applied_to' in p:
                where = '全片' if p['applied_to'] == 'global' else '、'.join(p['applied_to'])
                lines.append(f'| {cell(p["name"])} | {p["pick"]} | {cell(where)} | {label.get(p["status"], p["status"])} |')
        if checks.get('coverage'):
            lines += ['', '| 指标 | 参考片 | 本片 | |', '|---|---|---|---|']
            for r in checks['coverage']:
                lines.append(f'| {r["name"]} | {r["ref"]}{r["unit"]} | {r["mine"]}{r["unit"]} | {"⚠ 差得多" if r["far"] else "可以"}'
                             + (f'（{cell(r["note"])}）' if r.get('note') else '') + ' |')
        lines.append('')
    nums = measured_lines(bp.get('measured') or {})
    if nums:
        lines += ['## 量出来的数字', '', *[f'- {n}' for n in nums], '']
    lines += ['取舍是“改”而没写怎么改的项，先问本人；是“不要”的项按本人自己的来。要素材时把问题一次列完，让本人一次答完。']
    return '\n'.join(lines) + '\n'


def save_blueprint(out, bp):
    dump(out / BLUEPRINT, bp)
    (out / '对标单.md').write_text(brief_text(bp), encoding='utf-8')
    write_plan_js(out, bp)


def cmd_pick(args):
    out = Path(args.dir)
    data, scan = read_data(out), load(out / 'scan.json')
    if args.from_text is None and not args.pick and not args.keep_all:
        raise SystemExit('没有收到取舍：传 --from-text "<网页里复制的那段话>"，或 --pick 项=取舍，学员全部照用就加 --keep-all')
    picks = parse_picks(args.from_text, data) if args.from_text is not None else {}
    names = {data['cards'][k]['name']: k for k in data['card_order']}
    for item in args.pick or []:
        k, _, v = item.partition('=')
        v, _, change = v.partition(':')
        k = names.get(k, k)                           # 英文键和中文名都认
        if k not in data['cards'] or v not in PICKS:
            raise SystemExit('--pick 写成 项=取舍，改的可以带说明：钩子=改:想用提问开头。项：'
                             + '、'.join(f'{k}（{data["cards"][k]["name"]}）' for k in data['card_order']) + f'；取舍：{"、".join(PICKS)}')
        picks[k] = {'pick': v, 'change': change}
    old = load(out / BLUEPRINT) if (out / BLUEPRINT).exists() else None
    drops = resolve_drops(data, args.drop) if args.drop is not None else None
    if drops and (picks.get('structure') or {}).get('pick') != PICKS[1]:
        raise SystemExit('--drop 只在内容结构选“改”时用：加上 --pick 内容结构=改:拿掉哪几段')
    resolves = parse_resolves(args.from_text, args.resolve)
    bp = make_blueprint(data, scan, picks, args.about, args.target, old, drops, resolves)
    gone = [k for k in resolves if k not in {c['id'] for c in bp['conflicts']}]
    save_blueprint(out, bp)
    count = Counter(p['pick'] for p in bp['picks'].values())
    print(f'{out / BLUEPRINT}（第 {bp["revision"]} 版）：{count[PICKS[0]]} 项照用，{count[PICKS[1]]} 项要改，{count[PICKS[2]]} 项不要；'
          f'骨架 {len(bp["segments"])} 段，按 {bp["target_s"]} 秒排'
          + (f'（拿掉了 {"、".join(bp["dropped_names"])}）' if bp.get('dropped') else '') + '：'
          + '、'.join(f'{s["name"]} {s["target_s"]} 秒' for s in bp['segments']) + '。对标单.md 已更新。')
    if bp['picks']['structure']['pick'] == PICKS[1] and not bp.get('dropped'):
        print('内容结构选了“改”：改法里要拿掉哪几段，用 --drop 段名 … 记下，骨架才会重新排。')
    if gone:
        print('这几条冲突按现在的取舍已经没有了，不用再选：' + '、'.join(gone))
    open_ = conflict_lines(bp['conflicts'])
    if open_:
        print(f'取舍之间有 {len(open_)} 处冲突，要本人二选一（不能默默取其一）：' + '\n' + '- ' + ('\n' + '- ').join(open_)
              + '\n' + f'刷新拆解网页，上方“取舍冲突”里能选；或者直接问本人，再跑 pick --dir {out} --resolve 冲突编号=选项。没定之前 plan 不出拍摄单。')
    if old and old.get('mine'):
        print('取舍变了：按新取舍核一遍 mine.json，再跑 plan，进度先回到“拆解中”。')


# ---------------------------------------------------------------- plan：本人的文案与镜头 → 口播文案、拍摄单

def check_mine(bp, mine):
    """mine.json 的问题和提醒。返回 (问题, 提醒, 整理好的段落)；有问题就不往下做。"""
    bad, warn, segs = [], [], []
    mode = (mine.get('voice') or {}).get('mode')
    if mode not in VOICES:
        bad.append('voice.mode 只能是 ' + '、'.join(f'{k}（{v}）' for k, v in VOICES.items()))
    cps = (bp.get('measured') or {}).get('chars_per_s') or DEFAULT_CPS
    ref = {s['id']: s for s in bp.get('segments') or []}
    given = mine.get('segments') or []
    ids = [s.get('id') for s in given]
    if not given:
        bad.append('segments 是空的')
    if len(set(ids)) != len(ids):
        bad.append('segments 的 id 有重复')
    if ref:
        for i in ref:
            if i not in ids:
                bad.append(f'蓝图的 {i}（{ref[i]["name"]}）在 mine.json 里没有：本人没有这段内容就写 {{"id": "{i}", "drop": true, "why": "…"}}')
        gone = set(bp.get('dropped') or [])           # pick --drop 已经拿掉的段：mine.json 里不用再写，写了只能是 drop
        for s in given:
            i = s.get('id')
            if i in gone and not s.get('drop'):
                bad.append(f'{i} 在 pick 时已经拿掉了；要放回来就重跑 pick，把它从 --drop 里去掉')
            elif i not in ref and i not in gone:
                bad.append(f'mine.json 的 {i} 不在蓝图的骨架里')

    claims, cbad = read_claims(mine)
    bad += cbad

    def cite(tag, item):
        """画面层挂的出处：编号要在 claims 里，AI 画面不能挂。"""
        cid = item.get('claim')
        if not cid:
            return
        if cid not in claims:
            bad.append(f'{tag} 的 claim={cid!r} 在 claims 里没有')
        elif str(item.get('source')).startswith('ai'):
            bad.append(f'{tag} 挂了出处 {cid}，可它是 AI 示意图：讲数据的画面换成网页截图（web）或图表（底层 chart），出处挂在那上面')

    def layer(tag, item, what_base):
        """一层画面（底层或叠加层）的检查。"""
        cite(tag, item)
        src, d = item.get('source'), item.get('dur_s')
        if not str(item.get('what', '')).strip():
            bad.append(f'{tag} 没写 what：画面里是什么')
        if src not in SOURCES:
            bad.append(f'{tag} 的 source={src!r}，只能是 ' + '、'.join(f'{k}（{v}）' for k, v in SOURCES.items()))
        if not isinstance(d, (int, float)) or d <= 0:
            bad.append(f'{tag} 的 dur_s 要是大于 0 的秒数')
        if src == 'shoot' and not str(item.get('how', '')).strip():
            bad.append(f'{tag} 要实拍：写 how（景别、角度、运镜、光线，手机放哪、人在哪）')
        if str(src).startswith('ai'):
            if item.get('evidence'):
                bad.append(f'{tag} 是证据镜头，不能用 AI 生成：向本人要真实素材')
            if what_base in FACE_TYPES or item.get('kind') == 'pip':
                bad.append(f'{tag} 是真人出镜的画面，不能用 AI 生成来顶')
            if src == 'ai-video' and isinstance(d, (int, float)) and d > AI_CLIP_MAX:
                bad.append(f'{tag} 是 AI 视频，{d} 秒超过每段 {AI_CLIP_MAX:.0f} 秒：拆成几段，或换成图片')
        if src in CITED:
            what = {'web': '截取网页', 'pdf': '截取 PDF', 'clip': '截取公开视频'}[src]
            if not is_url(item.get('url')):
                bad.append(f'{tag} 要{what}：写 url，对应的官方页面链接（http 或 https 开头），或者挂 claims 里的出处')
            if src == 'pdf' and item.get('page') is not None and not (isinstance(item['page'], int) and item['page'] > 0):
                bad.append(f'{tag} 的 page 要是页码（大于 0 的整数）；不知道第几页就不写')
            if src == 'clip':
                if not str(item.get('license') or '').strip():
                    bad.append(f'{tag} 要截取公开视频：写 license，发布方写明可以转载的许可（如 CC BY 4.0）；'
                               '新闻媒体的视频版权在媒体，换成截新闻标题（web）')
                if isinstance(d, (int, float)) and d > CLIP_MAX:
                    bad.append(f'{tag} 截的公开视频 {d} 秒，每段不超过 {CLIP_MAX:.0f} 秒')
            if what_base in FACE_TYPES or item.get('kind') == 'pip':
                bad.append(f'{tag} 是真人出镜的画面，不能用' + {'web': '网页截图', 'pdf': 'PDF 截图', 'clip': '别人的视频'}[src] + '来顶')
            if not item.get('claim'):
                warn.append(f'{tag} {what}但没挂出处：写进 claims，再写 claim 编号，出处核对清单里才有它')

    for s in given:
        sid, base = s.get('id'), ref.get(s.get('id'), {})
        if s.get('drop'):
            if not str(s.get('why', '')).strip():
                bad.append(f'{sid} 标了 drop，要写 why：为什么拿掉这一段')
            continue
        name, target = s.get('name') or base.get('name'), s.get('target_s') or base.get('target_s')
        if not name or not isinstance(target, (int, float)) or target <= 0:
            bad.append(f'{sid} 要有 name 和 target_s（骨架不照参考片时每段自己写）')
            continue
        script = str(s.get('script') or '').strip()
        chars, limit = count_chars(script), max(1, round(target * cps))
        if chars > limit * 1.15:
            warn.append(f'{sid} {name}：台词 {chars} 字，{target} 秒按每秒 {cps} 字大约只放得下 {limit} 字')
        elif script and chars < limit * 0.6:
            warn.append(f'{sid} {name}：台词只有 {chars} 字，按每秒 {cps} 字大约 {chars / cps:.0f} 秒，这一段排了 {target} 秒：'
                        '在 mine.json 这一段写 target_s 把它缩短，或者确认多出来的时间靠画面撑。不要加本人没说过的内容')
        shots, total = [], 0.0
        if not s.get('shots'):
            bad.append(f'{sid} {name} 没有镜头')
        for j, sh in enumerate(s.get('shots') or []):
            tag, sh = f'{sid}-{j + 1}', fill_cited(sh, claims)
            if sh.get('base') not in TYPES:
                bad.append(f'{tag} 的 base={sh.get("base")!r}，只能是 {"、".join(TYPES)}')
            if sh.get('base') in EDIT_BASES and sh.get('source') in (None, 'edit'):
                sh = {**sh, 'source': 'edit'}             # 整屏字卡、图表动效是剪辑时做的，不用学员准备
                if not str(sh.get('what', '')).strip():
                    bad.append(f'{tag} 没写 what：卡上的字，或者图表画什么')
                if not isinstance(sh.get('dur_s'), (int, float)) or sh['dur_s'] <= 0:
                    bad.append(f'{tag} 的 dur_s 要是大于 0 的秒数')
                cite(tag, sh)                             # 图表挂出处：剪辑时角落标来源
            else:
                layer(tag, sh, sh.get('base'))
            overs, on_ai = [], str(sh.get('source')).startswith('ai')
            for n, o in enumerate(over_kinds(sh)):
                otag, o = f'{tag}{"abcdefgh"[n % 8]}', fill_cited(o, claims)
                if o.get('kind') not in OVERS:
                    bad.append(f'{otag} 的 kind={o.get("kind")!r}，只能是 {"、".join(OVERS)}')
                o.setdefault('dur_s', sh.get('dur_s'))
                if o.get('kind') in EDIT_KINDS:
                    o['source'] = 'edit'                  # 花字和贴纸是剪辑时做的，学员不用准备
                    if not str(o.get('what', '')).strip():
                        bad.append(f'{otag} 没写 what：花字写上面的字，贴纸写是什么')
                    if on_ai and (o.get('claim') or re.search(r'来源|出处', str(o.get('what') or ''))):
                        bad.append(f'{otag} 把数据来源标在 AI 示意图上，观众会当成真的数据画面：这句换成网页截图（web）'
                                   '或图表（底层 chart），挂上 claims 里的出处，来源标在那上面')
                    elif o.get('claim'):
                        cite(otag, o)
                else:
                    layer(otag, o, None)
                overs.append({'id': otag, 'kind': o.get('kind'), 'box': o.get('box') or '', 'what': o.get('what') or '',
                              'how': o.get('how') or '', 'dur_s': o.get('dur_s'), 'source': o.get('source'),
                              'evidence': bool(o.get('evidence')) or o.get('source') in CITED, **cite_fields(o)})
            total += sh['dur_s'] if isinstance(sh.get('dur_s'), (int, float)) else 0
            shots.append({'id': tag, 'base': sh.get('base'), 'what': sh.get('what') or '', 'how': sh.get('how') or '',
                          'line': sh.get('line') or '', 'dur_s': sh.get('dur_s'), 'source': sh.get('source'),
                          'evidence': bool(sh.get('evidence')) or sh.get('source') in CITED, **cite_fields(sh), 'over': overs})
        if shots and abs(total - target) > max(1.5, target * 0.3):
            warn.append(f'{sid} {name}：镜头加起来 {total:.1f} 秒，这一段要 {target} 秒')
        faces = sum(x['dur_s'] for x in shots if x['base'] in FACE_TYPES and isinstance(x['dur_s'], (int, float)))
        say = s.get('say')                            # 这一段的台词怎么出声；不写就按镜头推
        if not script:
            say = 'none'
        elif mode in ('clone', 'preset'):
            say = 'tts'
        elif say not in ('camera', 'record', 'both'):
            say = 'record' if not faces else 'camera' if faces >= target * 0.8 else 'both'
        segs.append({'id': sid, 'name': name, 'target_s': target, 'script': script, 'chars': chars, 'limit': limit, 'say': say, 'shots': shots})
    _, b2, w2 = claim_report(claims, segs)
    return bad + b2, warn + w2, segs


# ---------------------------------------------------------------- 对账：取舍之间、取舍和镜头之间对不对得上

BROLL_OVERS = {'video', 'image', 'pip'}            # 叠在画面上的素材；花字、贴纸另算
ALWAYS_ON = re.compile(r'口播一直在|人一直在|人脸永远|上人下素材|下半屏|软分屏|分屏')
NO_PERSON = re.compile(r'画外音|旁白|不出镜|不露脸|全屏[^，。；;]{0,8}(图|画面|素材|空镜)')
SHOT_KEYS = {'position': '本人出镜、实拍的镜头', 'angle': '实拍的镜头', 'light': '实拍的镜头', 'scene': '实拍的镜头'}
LANDS = {'pip': '在本人出镜的镜头上加带 box 的叠加层，如 {"kind": "image", "box": "下半屏约 45%", …}',
         'mix': '加 B-roll 叠加层或空镜', 'hook': '第一段要有镜头'} | {k: f'要有{v}' for k, v in SHOT_KEYS.items()}
FAR = {'%': 10, '次': 3}                           # 和参考片差多少算“差得多”：差值至少这么多，而且比例低于 0.6 或高于 1.6


def pick_says(row, own=False):
    """这一项实际要照着做的话。own：改法整句换掉参考片的做法（表现形式这种），否则规则加改法一起算。"""
    if not row or row.get('pick') == PICKS[2]:
        return ''
    if own:
        return str((row.get('change') if row.get('pick') == PICKS[1] and row.get('change') else row.get('method')) or '')
    return ' '.join(str(row.get(f) or '') for f in ('rule', 'method', 'change'))


def conflict_rules(picks):
    """取舍之间互相打架的地方。每条：id、牵涉的项、为什么、两个选项（各自落到哪几项上的注）。"""
    out, form = [], pick_says(picks.get('form'), own=True)
    on = [k for k in ('pip', 'mix') if ALWAYS_ON.search(pick_says(picks.get(k)))]
    if on and NO_PERSON.search(form):
        names = '、'.join(picks[k]['name'] for k in on)
        out.append({'id': 'form-pip', 'between': ['form', *on],
                    'why': f'表现形式要“{form}”，可{names}要口播一直在、素材叠在下半屏：人不在画面里的时候，画中画没有地方放',
                    'options': [{'id': 'keep-pip', 'label': '人一直在：全片保留本人口播画面，素材叠在下半屏；全屏图只用在开头和最关键的数字处',
                                 'note': {'form': '让位给画中画：全片保留本人口播画面，素材叠在下半屏，全屏图只用在开头和最关键的数字处'}},
                                {'id': 'keep-form', 'label': f'按表现形式：{form}；画中画和“口播一直在”只用在本人出镜的那部分',
                                 'note': {k: '只用在本人出镜的镜头上；人不在画面里的部分按表现形式' for k in on}}]})
    if 'pip' in on and (picks.get('position') or {}).get('pick') == PICKS[2]:
        out.append({'id': 'position-pip', 'between': ['position', 'pip'],
                    'why': '画中画要把素材放在下半屏，拍的时候就得把人放在上半屏、下半屏留空；景别与人物位置却选了“不要”',
                    'options': [{'id': 'keep-pip', 'label': '拍的时候还是把人放在上半屏，下半屏留空给素材',
                                 'note': {'position': '只留一条：人在上半屏，下半屏留空给素材'}},
                                {'id': 'own-frame', 'label': '按本人自己的构图拍；素材改成不挡脸的小窗，位置剪辑时看素材定',
                                 'note': {'pip': '让位给本人的构图：素材改成不挡脸的小窗，位置剪辑时看素材定'}}]})
    return out


def detect_conflicts(picks, old=None, resolves=None):
    """按当前取舍重新找冲突。上一版已经定过的（同一条、说法没变）沿用；resolves 是这次新定的 {冲突 id: 选项 id}。"""
    before = {c['id']: c for c in old or []}
    out = []
    for c in conflict_rules(picks):
        c['names'] = [picks[k]['name'] for k in c['between']]
        prev = before.get(c['id'])
        chosen = prev.get('chosen') if prev and prev.get('why') == c['why'] else None
        if resolves and c['id'] in resolves:
            chosen = resolves[c['id']]
        if chosen and chosen not in [o['id'] for o in c['options']]:
            raise SystemExit(f'冲突 {c["id"]} 没有选项 {chosen}；可选：' + '、'.join(f'{o["id"]}（{o["label"]}）' for o in c['options']))
        out.append({**c, 'chosen': chosen})
    return out


def chosen_option(c):
    return next((o for o in c['options'] if o['id'] == c.get('chosen')), None)


def parse_resolves(text, given=()):
    """“冲突｜form-pip｜keep-pip”这样的行，和 --resolve form-pip=keep-pip → {冲突 id: 选项 id}。"""
    out = {}
    for line in (text or '').splitlines():
        parts = [p.strip() for p in re.split(r'[｜|]', line.strip())]
        if parts[0] == '冲突' and len(parts) >= 3:
            out[parts[1]] = parts[2]
    for item in given or ():
        k, _, v = item.partition('=')
        if not v:
            raise SystemExit('--resolve 写成 冲突编号=选项，如 form-pip=keep-pip')
        out[k.strip()] = v.strip()
    return out


def conflict_lines(conflicts):
    return [f'{c["id"]}（{"×".join(c["names"])}）：{c["why"]}。二选一：'
            + '；'.join(f'{o["id"]} = {o["label"]}' for o in c['options']) for c in conflicts if not c.get('chosen')]


def secs(x):
    return x['dur_s'] if isinstance(x.get('dur_s'), (int, float)) else 0


def mine_layers(segs):
    """整理好的段落 → (底层镜头, [(叠加层, 它所在的镜头)])。"""
    shots = [sh for s in segs for sh in s['shots']]
    return shots, [(o, sh) for sh in shots for o in sh['over']]


def far(ref, got, unit):
    return abs(got - ref) >= FAR[unit] and (got < ref * 0.6 or got > ref * 1.6)


def coverage_rows(bp, segs, conflicts=()):
    """本人的镜头表和参考片量出来的数字并排：口播出镜、B-roll 叠加、花字贴纸各占全片多少，每分钟换几次画面（估）。
    表现形式定成“后半段全屏图”（keep-form）时，B-roll 叠加按本人出镜的那部分折算，口播占比低于参考片不报。"""
    m, (shots, overs) = bp.get('measured') or {}, mine_layers(segs)
    film = sum(s['target_s'] for s in segs) or 1
    pct = lambda x: round(x / film * 100, 1)
    talk = sum(secs(sh) for sh in shots if sh['base'] in FACE_TYPES)
    lay = lambda kinds: sum(min(secs(o), secs(sh)) for o, sh in overs if o['kind'] in kinds)
    form_first = any(c['id'] == 'form-pip' and c.get('chosen') == 'keep-form' for c in conflicts)
    tp, op, rows = m.get('type_pct') or {}, m.get('over_pct') or {}, []

    def row(key, name, ref, got, unit, note='', check=True):
        rows.append({'key': key, 'name': name, 'ref': round(ref, 1), 'mine': got, 'unit': unit, 'note': note,
                     'far': bool(check and far(ref, got, unit))})
    if tp:
        row('talk', '口播出镜占全片', sum(tp.get(TYPES[k], 0) for k in FACE_TYPES), pct(talk), '%',
            '已定按表现形式：后半段不出镜' if form_first else '', check=not form_first)
    if op:
        ref = sum(op.get(OVERS[k], 0) for k in BROLL_OVERS)
        note = ''
        if form_first:
            ref, note = ref * talk / film, f'按本人出镜的 {pct(talk)}% 折算（参考片 {round(sum(op.get(OVERS[k], 0) for k in BROLL_OVERS), 1)}%）'
        row('broll', 'B-roll 叠加占全片', ref, pct(lay(BROLL_OVERS)), '%', note)
        row('text', '花字贴纸占全片', sum(op.get(OVERS[k], 0) for k in EDIT_KINDS), pct(lay(EDIT_KINDS)), '%')
    if 'cuts_per_min' in m:
        changes = len(shots) + sum(1 for o, _ in overs if o['kind'] in BROLL_OVERS)
        row('cuts', '每分钟换画面（估）', m['cuts_per_min'], round(max(changes - 1, 0) / film * 60, 1), '次',
            '按镜头表数：底层镜头加 B-roll 叠加层')
    return rows


def coverage_text(r):
    return f'{r["name"]}：本片 {r["mine"]}{r["unit"]}，参考片 {r["ref"]}{r["unit"]}' + (f'（{r["note"]}）' if r['note'] else '')


def landing(key, segs):
    """这一项照理会落在哪些镜头上；全片规则返回 'global'。"""
    shots, overs = mine_layers(segs)
    real = lambda sh: sh['source'] in ('shoot', 'own')
    if key == 'hook':
        return [sh['id'] for sh in segs[0]['shots']] if segs else []
    if key == 'position':
        return [sh['id'] for sh in shots if sh['base'] in NEED_SIZE and real(sh)]
    if key in SHOT_KEYS:
        return [sh['id'] for sh in shots if real(sh)]
    if key == 'pip':
        return [o['id'] for o, _ in overs if o['box'] and o['kind'] not in EDIT_KINDS]
    if key == 'mix':
        return [o['id'] for o, _ in overs if o['kind'] in BROLL_OVERS] + \
               [sh['id'] for sh in shots if sh['base'] not in FACE_TYPES | EDIT_BASES]
    return 'global'


def check_picks(bp, segs, mine=None, conflicts=None):
    """取舍对账。返回 (问题, 提醒, 报告)：
    - 取舍之间的冲突没定 → 问题；
    - 照用 / 改的项一个镜头都没落到（unrealized）→ 问题；mine.json 的 applied 可以手写落点或写 "global"；
    - 画中画、素材配比只落到很少几处（比参考片的 B-roll 叠加少一半以上）→ 提醒；
    - 镜头表算出来的覆盖率和参考片差得多 → 提醒。"""
    picks = bp['picks']
    conflicts = detect_conflicts(picks, bp.get('conflicts')) if conflicts is None else conflicts
    bad = ['取舍冲突还没定：' + line + '。在拆解网页上方的“取舍冲突”里二选一，或者问本人，再跑 pick --resolve 冲突编号=选项'
           for line in conflict_lines(conflicts)]
    warn, report = [], {'picks': {}, 'coverage': coverage_rows(bp, segs, conflicts), 'conflicts': conflicts}
    shots, overs = mine_layers(segs)
    ids = {x['id'] for x in shots} | {o['id'] for o, _ in overs}
    given = (mine or {}).get('applied') or {}
    for k, v in given.items():
        if k not in picks:
            bad.append(f'applied 里的 {k} 不是取舍的项')
        elif v != 'global' and (not isinstance(v, list) or any(i not in ids for i in v)):
            bad.append(f'applied.{k} 要写镜头编号的列表（编号要在镜头表里）或 "global"')
    cover = {r['key']: r for r in report['coverage']}
    for k, p in picks.items():
        if p['pick'] == PICKS[2]:
            continue
        where = given.get(k, landing(k, segs))
        status = 'global' if where == 'global' else 'ok' if where else 'unrealized'
        note = ''
        if status == 'unrealized':
            bad.append(f'{p["name"]}（{p["pick"]}）没有落到任何镜头上：{LANDS.get(k, "在镜头表里写出它用在哪")}；'
                       '本人不要这一项就回到取舍改成“不要”，确实是全片规则就在 mine.json 写 applied.' + k + ' = "global"')
        elif k in ('pip', 'mix') and k not in given and 'broll' in cover:
            r = cover['broll']
            box = [o for o, _ in overs if o['id'] in where and o['kind'] in BROLL_OVERS] if k == 'pip' else \
                  [o for o, _ in overs if o['kind'] in BROLL_OVERS]
            got = round(sum(min(secs(o), secs(sh)) for o, sh in overs if o in box) / (sum(s['target_s'] for s in segs) or 1) * 100, 1)
            if r['ref'] >= FAR['%'] and got < r['ref'] * 0.5:
                status = 'thin'
                note = (f'只落到 {"、".join(o["id"] for o in box) or "0 处"}（{len(box)} 处，占全片 {got}%），'
                        f'参考片 B-roll 叠加占 {r["ref"]}%')
                warn.append(f'{p["name"]}（{p["pick"]}）没落实到位：{note}。按规则“{p.get("rule") or p.get("method")}”在本人出镜的镜头上补叠加层，'
                            f'或者在 mine.json 写 applied.{k} 说明就这几处')
        report['picks'][k] = {'name': p['name'], 'pick': p['pick'], 'applied_to': where, 'status': status, 'note': note}
    for r in report['coverage']:
        if r['far']:
            warn.append('覆盖率和参考片差得多：' + coverage_text(r))
    return bad, warn, report


def apply_report(bp, report):
    """对账结果写进蓝图：每条取舍的 applied_to 和 status，蓝图 mine.checks 放覆盖率。"""
    for k, r in report['picks'].items():
        bp['picks'][k]['applied_to'], bp['picks'][k]['status'] = r['applied_to'], r['status']
    bp['conflicts'] = report['conflicts']
    bp['mine']['checks'] = {'coverage': report['coverage'],
                            'thin': [k for k, r in report['picks'].items() if r['status'] == 'thin']}


def audit_text(bp, report):
    """对账报告，给人看的。"""
    lines = ['## 取舍对账', '', '| 项 | 取舍 | 落到哪 | 状态 |', '|---|---|---|---|']
    label = {'global': '全片规则', 'ok': '有落点', 'thin': '没落实到位', 'unrealized': '没落到镜头（unrealized）'}
    for r in report['picks'].values():
        where = '全片' if r['applied_to'] == 'global' else '、'.join(r['applied_to']) or '—'
        lines.append(f'| {cell(r["name"])} | {r["pick"]} | {cell(where)} | {label[r["status"]]}{"：" + cell(r["note"]) if r["note"] else ""} |')
    if report['coverage']:
        lines += ['', '| 指标 | 参考片 | 本片 | |', '|---|---|---|---|']
        for r in report['coverage']:
            lines.append(f'| {r["name"]} | {r["ref"]}{r["unit"]} | {r["mine"]}{r["unit"]} | {"⚠ 差得多" if r["far"] else "可以"}'
                         + (f'（{cell(r["note"])}）' if r['note'] else '') + ' |')
    for c in report['conflicts']:
        o = chosen_option(c)
        lines += ['', f'冲突 {c["id"]}（{"×".join(c["names"])}）：' + (f'已定 {o["id"]}：{o["label"]}' if o else '还没定：' + c['why'])]
    return '\n'.join(lines) + '\n'


def cmd_audit(args):
    """只读：拿蓝图里已经有的取舍和镜头表对账，打印出来，不改文件。"""
    out = Path(args.dir)
    if not (out / BLUEPRINT).exists():
        raise SystemExit(f'还没有蓝图：先 {ME} pick --dir {out}')
    bp = load(out / BLUEPRINT)
    segs = (bp.get('mine') or {}).get('segments')
    if not segs:
        conflicts = detect_conflicts(bp['picks'], bp.get('conflicts'))
        print('\n'.join(['还没有镜头表（plan 之前），只查取舍冲突。'] + (conflict_lines(conflicts) or ['取舍之间没有冲突。'])))
        return 1 if any(not c.get('chosen') for c in conflicts) else 0
    mine = load(out / 'mine.json') if (out / 'mine.json').exists() else None
    bad, warn, report = check_picks(bp, segs, mine)
    if args.json:
        print(json.dumps({'bad': bad, 'warn': warn, **report}, ensure_ascii=False, indent=1))
    else:
        print(audit_text(bp, report))
        for b in bad:
            print('问题：' + b)
        for w in warn:
            print('提醒：' + w)
    return 1 if bad else 0


# ---------------------------------------------------------------- 出处：台词里的数字、政策、日期从哪来

def is_url(v):
    return bool(re.match(r'https?://\S+$', str(v or '').strip()))


def read_claims(mine):
    """mine.json 的 claims：{编号: 出处}，和出处本身的问题。"""
    out, bad = {}, []
    for n, c in enumerate(mine.get('claims') or []):
        cid = str(c.get('id') or '').strip()
        tag = f'claims 第 {n + 1} 条' + (f'（{cid}）' if cid else '')
        if not cid:
            bad.append(f'{tag} 没写 id：编号，如 c1')
            continue
        if cid in out:
            bad.append(f'{tag} 的 id 重复了')
            continue
        if len(str(c.get('say') or '').strip()) < 2:
            bad.append(f'{tag} 没写 say：台词里讲这件事的那句话，从文案里照抄')
        by = str(c.get('by') or '').strip()
        if not by:
            bad.append(f'{tag} 没写 by：谁说的。官网、机构、报告写发布方；本人自己的经历写“{SELF}”')
        elif by != SELF:
            if not is_url(c.get('url')):
                bad.append(f'{tag} 没写 url：对应的官方页面链接（政府、机构官网或报告原文，不用转述的文章）')
        out[cid] = c
    return out, bad


def fill_cited(item, claims):
    """截取出处的层没写网址和原句时，从它挂的出处里带过来；返回新的一层，不改 mine.json 读进来的东西。"""
    c = claims.get(item.get('claim')) if item.get('claim') else None
    if not c or item.get('source') not in CITED:
        return item
    return {**item, 'url': item.get('url') or c.get('url'), 'mark': item.get('mark') or c.get('quote'),
            'by': item.get('by') or c.get('by'), 'about': c.get('say')}


def cite_fields(item):
    """进蓝图的出处字段：挂了出处的层带编号；截取出处的层另带网址、原句、发布方和各自要的东西。"""
    out = {'claim': item['claim']} if item.get('claim') else {}
    if item.get('source') in CITED:
        out.update(url=str(item.get('url') or '').strip(), mark=str(item.get('mark') or '').strip(),
                   by=str(item.get('by') or '').strip(), about=str(item.get('about') or '').strip())
        for k in {'pdf': ('page',), 'clip': ('at', 'license')}.get(item['source'], ()):
            out[k] = item.get(k)
    return out


def cited_how(row):
    """拍摄单“怎么拍”一栏：截取出处的层写清去哪截、划哪句，学员一眼看出不用他拍。"""
    src = row.get('source')
    if src not in CITED:
        return row['how']
    corner = f'，角落标出处：{row["by"]}' if row.get('by') else ''
    mark = (f'黄色荧光笔划出原句：“{row["mark"]}”' if row.get('mark')
            else f'找到讲“{row.get("about") or row["what"]}”的那一段，黄色荧光笔划出来')
    page = f'第 {row["page"]} 页' if row.get('page') else '讲这件事的那一页'
    head = {'web': f'不用拍，剪辑时截取 {row["url"]}，{mark}{corner}',
            'pdf': f'不用拍，剪辑时打开 {row["url"]} {page}截图，推近到那段，{mark}{corner}',
            'clip': f'不用拍，剪辑时从 {row["url"]} 截取' + (f' {row["at"]}' if row.get('at') else '讲这件事的几秒')
                    + f'（{row.get("license")}），配本人的声音{corner}'}[src]
    return head + (f'；{row["how"]}' if row['how'] else '')


def fact_lines(script):
    """台词里讲了数字、政策、研究的句子：这些要有出处。"""
    return [x.strip() for x in re.split(r'[。！？!?；;\n]', script) if x.strip() and FACT.search(x)]


def squash(text):
    return re.sub(r'\s+', '', str(text or ''))


def claim_report(claims, segs):
    """(整理好的出处, 问题, 提醒)：出处对得上台词吗、画面用上了吗、还有哪些讲数字的句子没出处。"""
    found, bad, warn, used, idle = [], [], [], {}, []
    for s in segs:
        for sh in s['shots']:
            for x in [sh] + sh['over']:
                if x.get('claim'):
                    used.setdefault(x['claim'], []).append(x['id'])
    for cid, c in claims.items():
        say = squash(c.get('say'))
        seg = next((s['id'] for s in segs if say and say in squash(s['script'])), None)
        if say and not seg:
            warn.append(f'{cid} 的 say 在台词里找不到，不进出处清单：台词改过了就照新台词改 say，原文也重新核对一遍；这一段拿掉了就删掉这条')
            continue
        public = str(c.get('by') or '').strip() != SELF
        if seg and public and not used.get(cid) and c.get('show') is not False:
            hint = ('做图表' if len(NUM.findall(str(c.get('say') or ''))) >= 3
                    else '截 PDF 那页' if str(c.get('url') or '').lower().split('?')[0].endswith('.pdf') else '截官网')
            idle.append(f'{cid} {hint}')
        found.append({'id': cid, 'seg': seg, 'say': str(c.get('say') or '').strip(), 'by': str(c.get('by') or '').strip(),
                      'url': str(c.get('url') or '').strip(), 'quote': str(c.get('quote') or '').strip(),
                      'checked': str(c.get('checked') or ''), 'note': str(c.get('note') or ''), 'self': not public,
                      'used': used.get(cid, [])})
    if idle:
        warn.append('有出处、画面没用上：' + '；'.join(idle) + '。截官网用 source web，图表用底层 chart，都挂 claim；'
                    '只在嘴上说、不配画面的，在那条出处写 "show": false')
    unsourced = []
    for s in segs:
        says = [squash(c['say']) for c in found if c['seg'] == s['id']]
        miss = [x for x in fact_lines(s['script']) if not any(a in squash(x) or squash(x) in a for a in says)]
        unsourced += [{'seg': s['id'], 'line': x} for x in miss]
        if miss:
            first = not any('没写出处' in w for w in warn)
            warn.append(f'{s["id"]} 有 {len(miss)} 句讲了数字或政策，没写出处：' + '；'.join(f'“{x[:30]}”' for x in miss)
                        + (f'。公开的数据写进 claims（say、by、url），给出对应的官方页面链接；'
                           f'本人自己的经历写 "by": "{SELF}"；找不到官方出处的数字，改成不带数字的说法' if first else ''))
    return {'claims': found, 'unsourced': unsourced}, bad, warn


def plan_layers(segs):
    """每一层要准备的画面一行：拍摄单和统计都按它算。剪辑时做的花字、贴纸、文字卡不在里面。"""
    for s in segs:
        for sh in s['shots']:
            if sh['source'] != 'edit':
                yield s, {**sh, 'how': cited_how(sh), 'layer': '底层 · ' + TYPES.get(sh['base'], '')}
            for o in sh['over']:
                if o['source'] == 'edit':
                    continue
                yield s, {**o, 'how': cited_how(o), 'line': '',
                          'layer': '叠加 · ' + OVERS.get(o['kind'], '') + (f'（{o["box"]}）' if o['box'] else '')}


def script_text(bp):
    v = bp['voice']
    total = sum(s['chars'] for s in bp['mine']['segments'])
    lines = [f'# 口播文案（对标“{bp["title"]}”）', '',
             f'声音：{VOICES[v["mode"]]}' + (f'（{v["note"]}）' if v.get('note') else '') + f'。全片 {bp["mine"]["totals"]["film_s"]} 秒，台词约 {total} 字。', '']
    for s in bp['mine']['segments']:
        lines += [f'## {s["id"]} {s["name"]}（{s["target_s"]} 秒，约 {s["limit"]} 字以内，现在 {s["chars"]} 字；{SAYS[s["say"]]}）', '',
                  s['script'] or '（这一段没有台词）', '']
    return '\n'.join(lines)


def record_note(bp):
    """要学员另外录音的段落，一句话；没有就是空串。"""
    ids = [s['id'] for s in bp['mine']['segments'] if s.get('say') in ('record', 'both')]
    if not ids:
        return ''
    return ('要录的声音：' + '、'.join(ids) + ' 这几段的台词不是全部对着镜头说的。照着口播文案用手机录音，一段录一条，'
            '找安静的地方，嘴离手机一拳远；镜头里标了台词的那几句还是对着镜头说。')


def voice_script_text(bp):
    """给序幕配音工具读的配音稿：每段一个“## 段落编号”，下面只有要念的字。"""
    lines = []
    for s in bp['mine']['segments']:
        if s['script']:
            lines += [f'## {s["id"]}', '', s['script'], '']
    return '\n'.join(lines)


def source_rows(bp):
    """(公开出处, 本人说的, 还没出处的句子)。旧蓝图没有这几项时都是空的。"""
    cs = bp['mine'].get('claims') or []
    return [c for c in cs if not c['self']], [c for c in cs if c['self']], bp['mine'].get('unsourced') or []


def sources_text(bp):
    """给本人核对的出处清单：每个数字、政策、日期从哪来，画面里怎么用。"""
    public, own, miss = source_rows(bp)
    lines = [f'# 出处核对（对标“{bp["title"]}”）', '',
             '文案里讲到的数据、政策和日期从哪来，都列在下面' + ('；公开出处附了对应的官方页面，数字以页面上最新的为准' if public else '')
             + '。请本人看一遍：数字对不对、是不是最新的、说法有没有走样。哪条不对，回来说一句，改完重跑 plan。', '']
    if public:
        lines += ['## 公开出处', '', '| 编号 | 段 | 台词 | 出处 | 画面 |', '|---|---|---|---|---|']
        lines += [f'| {c["id"]} | {c["seg"]} | {cell(c["say"])} | {cell(c["by"])} {c["url"]}'
                  + (f'<br>原文：{cell(c["quote"])}' if c['quote'] else '') + (f'<br>{cell(c["note"])}' if c['note'] else '') + (f'<br>{c["checked"]} 看过' if c['checked'] else '')
                  + f' | {"、".join(c["used"]) or "只在嘴上说"} |' for c in public]
        lines.append('')
    if own:
        lines += ['## 本人自己说的', '', '这几句的数字来自本人的回答，没有网页出处：', '']
        lines += [f'- {c["id"]}（{c["seg"]}）{c["say"]}' for c in own]
        lines.append('')
    if miss:
        lines += ['## 还没有出处的句子', '', '这几句讲了数字或政策，还没找到出处。找到官方出处再用；找不到就改成不带数字的说法：', '']
        lines += [f'- {m["seg"]}：{m["line"]}' for m in miss]
        lines.append('')
    if not (public or own or miss):
        lines += ['这条片子的台词没有讲数字、政策或研究，不需要出处。', '']
    return '\n'.join(lines)


def shotlist_text(bp, out):
    t = bp['mine']['totals']
    lines = [f'# 拍摄单（对标“{bp["title"]}”）', '',
             '要准备的画面一共 %d 个：' % sum(t['by_source'].values()) + '、'.join(f'{SOURCES[k]} {n} 个' for k, n in t['by_source'].items() if n) + '。', '',
             '标“AI 生成”“剪辑时截取”的不用拍，剪辑时由序幕做；标“用已有素材”的把文件找出来；标“必须实拍”的照下面拍。', '']
    if bp['mine'].get('props'):
        lines += ['要准备的东西：' + '、'.join(bp['mine']['props']) + '。', '']
    proof = [row['id'] for _, row in plan_layers(bp['mine']['segments']) if row['evidence']]
    if proof:
        lines += ['证据画面（必须是真的，不能生成）：' + '、'.join(proof) + '。', '']
    if record_note(bp):
        lines += [record_note(bp), '']
    for s in bp['mine']['segments']:
        lines += [f'## {s["id"]} {s["name"]}（{s["target_s"]} 秒；{SAYS[s["say"]]}）', '', '| 镜号 | 哪一层 | 拍什么 | 怎么拍 | 秒 | 台词或动作 | 来源 |', '|---|---|---|---|---|---|---|']
        for seg, row in plan_layers([s]):
            lines.append(f'| {row["id"]} | {cell(row["layer"])} | {cell(row["what"])} | {cell(row["how"])} | {row["dur_s"]} | {cell(row["line"])} '
                         f'| {SOURCES[row["source"]]}{"（证据）" if row["evidence"] else ""} |')
        lines.append('')
    public = source_rows(bp)[0]
    if public:
        lines += ['## 用到的数据和出处', '', '标“剪辑时截取”的画面从这些出处截，学员不用准备。完整的核对清单在 出处核对.md。', '']
        lines += [f'- {c["id"]} {c["say"]} — {c["by"]} {c["url"]}' for c in public]
        lines.append('')
    lines += [f'拍完把素材放进 {out.resolve() / "素材"}，然后说：“{NEXT_LINE}”。', '']
    return '\n'.join(lines)


def shotlist_html(bp):
    """一个不依赖别的文件的拍摄单网页：发到手机上，边拍边勾。"""
    esc = lambda s: str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    t, parts = bp['mine']['totals'], []
    for s in bp['mine']['segments']:
        cards = []
        for _, r in plan_layers([s]):
            cards.append(f'<label class="shot"><input type="checkbox" data-id="{r["id"]}"><div><div class="h"><b>{r["id"]}</b> {esc(r["layer"])} '
                         f'<span class="src {r["source"]}">{SOURCES[r["source"]]}{" · 证据" if r["evidence"] else ""}</span> <small>{r["dur_s"]} 秒</small></div>'
                         f'<div class="d"><b>拍什么：</b>{esc(r["what"])}</div>'
                         + (f'<div class="d"><b>怎么拍：</b>{esc(r["how"])}</div>' if r['how'] else '')
                         + (f'<div class="d"><b>台词或动作：</b>{esc(r["line"])}</div>' if r['line'] else '') + '</div></label>')
        parts.append(f'<section><h2>{s["id"]} {esc(s["name"])} <small>{s["target_s"]} 秒 · {SAYS[s["say"]]}</small></h2>'
                     + (f'<p class="say">{esc(s["script"])}</p>' if s['script'] else '') + ''.join(cards) + '</section>')
    props = f'<p><b>要准备的东西：</b>{esc("、".join(bp["mine"].get("props") or []))}。</p>' if bp['mine'].get('props') else ''
    count = '、'.join(f'{SOURCES[k]} {n} 个' for k, n in t['by_source'].items() if n)
    public = source_rows(bp)[0]
    cites = ('<div class="top"><p><b>用到的数据和出处</b>（标“剪辑时截取”的画面从这里截，不用你准备）</p>'
             + ''.join(f'<p class="d">{c["id"]} {esc(c["say"])} — {esc(c["by"])} '
                       f'<a href="{esc(c["url"])}" target="_blank" rel="noopener">打开</a></p>' for c in public) + '</div>') if public else ''
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>拍摄单</title>
<style>
body{{margin:0;padding:16px;background:#f6f4ef;color:#1d1c1a;font:16px/1.7 "PingFang SC","Microsoft YaHei",system-ui,sans-serif}}
@media (prefers-color-scheme: dark){{body{{background:#161513;color:#ece8df}} section,.top{{background:#1f1e1b!important;border-color:#3a3731!important}} .say{{background:#2b2924!important}}}}
h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:17px;margin:0 0 6px}} h2 small,.h small{{font-weight:400;opacity:.65;font-size:13px}}
section,.top{{background:#fffdf8;border:1px solid #dcd7cc;border-radius:12px;padding:12px 14px;margin:0 0 12px}} .top p{{margin:4px 0}}
.say{{background:#efe9db;border-radius:8px;padding:8px 10px;margin:0 0 4px;white-space:pre-wrap}}
.shot{{display:flex;gap:10px;padding:10px 0;border-top:1px solid rgba(128,128,128,.3)}} .shot input{{flex:none;width:22px;height:22px;margin-top:3px}}
.d{{font-size:14px;opacity:.85}} .src{{font-size:12px;border:1px solid rgba(128,128,128,.5);border-radius:999px;padding:0 8px;white-space:nowrap}}
.src.shoot{{background:#b8860b;color:#fff;border-color:#b8860b}} .src.web,.src.pdf,.src.clip{{border-color:#2f6fb0;color:#2f6fb0}} .shot.done{{opacity:.45}}
</style></head><body>
<h1>拍摄单</h1>
<div class="top"><p><b>要准备的画面：</b>{count}。标“AI 生成”“剪辑时截取”的不用拍。</p>{props}{f'<p>{esc(record_note(bp))}</p>' if record_note(bp) else ''}<p>全片 {t['film_s']} 秒。每段上面那一块是这一段要说的话。拍完一个勾一个。</p></div>
{''.join(parts)}
{cites}
<div class="top"><p>拍完把素材传回电脑，放进拆解文件夹里的“素材”文件夹，然后对序幕说：<b>{NEXT_LINE}</b></p></div>
<script>
var KEY = 'shotlist-{bp['id']}', done = {{}};
try {{ done = JSON.parse(localStorage.getItem(KEY)) || {{}}; }} catch (e) {{}}
document.querySelectorAll('[data-id]').forEach(function (c) {{
  c.checked = !!done[c.dataset.id]; c.closest('.shot').classList.toggle('done', c.checked);
  c.addEventListener('change', function () {{ done[c.dataset.id] = c.checked; c.closest('.shot').classList.toggle('done', c.checked);
    try {{ localStorage.setItem(KEY, JSON.stringify(done)); }} catch (e) {{}} }});
}});
</script></body></html>
"""


def cmd_plan(args):
    out = Path(args.dir)
    if not (out / BLUEPRINT).exists():
        raise SystemExit(f'还没有蓝图：先 {ME} pick --dir {out}')
    bp = load(out / BLUEPRINT)
    file = Path(args.mine) if args.mine else out / 'mine.json'
    if not file.exists():
        raise SystemExit(f'没有 {file}：本人的文案和镜头写在这个文件里，写法见 references/plan.md')
    mine = load(file)
    bad, warn, segs = check_mine(bp, mine)
    b2, w2, report = check_picks(bp, segs, mine)       # 取舍对账：冲突、没落到镜头的取舍、覆盖率
    bad, warn = bad + b2, w2 + warn
    if bad:
        raise SystemExit('mine.json 还有 %d 处要补：\n- %s' % (len(bad), '\n- '.join(bad))
                         + ('\n另外，对账提醒：\n- ' + '\n- '.join(w2) if w2 else ''))
    by = Counter(row['source'] for _, row in plan_layers(segs))
    dropped = [s['id'] for s in mine['segments'] if s.get('drop')]
    bp['voice'] = {'mode': mine['voice']['mode'], 'note': mine['voice'].get('note') or ''}
    found = claim_report(read_claims(mine)[0], segs)[0]
    bp['mine'] = {'segments': segs, 'props': mine.get('props') or [], 'dropped': dropped, **found,
                  'totals': {'film_s': round(sum(s['target_s'] for s in segs), 1), 'chars': sum(s['chars'] for s in segs),
                             'speech_s': round(sum(s['chars'] for s in segs) / ((bp.get('measured') or {}).get('chars_per_s') or DEFAULT_CPS)),
                             'by_source': {k: by[k] for k in SOURCES},
                             'claims': sum(1 for c in found['claims'] if not c['self']), 'unsourced': len(found['unsourced'])}}
    apply_report(bp, report)
    bp['status'], bp['revision'], bp['updated'] = STATES[1], int(bp.get('revision', 0)) + 1, today()
    (out / '素材').mkdir(exist_ok=True)
    save_blueprint(out, bp)
    (out / '口播文案.md').write_text(script_text(bp), encoding='utf-8')
    if bp['voice']['mode'] != 'on_camera':
        (out / '配音稿.md').write_text(voice_script_text(bp), encoding='utf-8')
    (out / '拍摄单.md').write_text(shotlist_text(bp, out), encoding='utf-8')
    (out / '拍摄单.html').write_text(shotlist_html(bp), encoding='utf-8')
    (out / '出处核对.md').write_text(sources_text(bp), encoding='utf-8')
    t = bp['mine']['totals']
    print(f'蓝图第 {bp["revision"]} 版，进度“{bp["status"]}”：{len(segs)} 段 {t["film_s"]} 秒，台词约 {t["chars"]} 字（念完约 {t["speech_s"]} 秒）；画面 '
          + '、'.join(f'{SOURCES[k]} {n}' for k, n in t['by_source'].items() if n)
          + (f'；拿掉了 {"、".join(dropped)}' if dropped else '')
          + f'；公开出处 {t["claims"]} 条' + (f'，还有 {t["unsourced"]} 句讲数字或政策的没出处' if t['unsourced'] else ''))
    for w in warn:
        print('提醒：' + w)
    print(f'口播文案.md、拍摄单.md、出处核对.md 已写到 {out}' + ('，配音稿.md 给序幕配音用' if bp['voice']['mode'] != 'on_camera' else '') + '；网页多了“口播文案”“拍摄单”两页；拍摄单.html 是单独一个文件，可以发到手机上边拍边勾。')
    print(f'给学员的下一句话：拍完把素材放进 {out.resolve() / "素材"}，然后说“{NEXT_LINE}”。')


# ---------------------------------------------------------------- status：做到哪一步了

def state_of(folder):
    """(进度, 蓝图或 None)。扫过但还没选取舍的也算“拆解中”。"""
    folder = Path(folder)
    if (folder / BLUEPRINT).exists():
        bp = load(folder / BLUEPRINT)
        return bp['status'], bp
    return (STATES[0], None) if (folder / 'scan.json').exists() else (None, None)


def footage_count(folder):
    d = Path(folder) / '素材'
    return sum(1 for p in d.rglob('*') if p.is_file()) if d.is_dir() else 0


def cmd_status(args):
    if args.workspace:
        root = Path(args.workspace) / 'refcheck'
        rows = []
        for d in sorted(root.iterdir()) if root.is_dir() else []:
            state, bp = state_of(d)
            if state:
                rows.append({'id': d.name, 'dir': str(d.resolve()), 'status': state, 'title': (bp or {}).get('title', ''),
                             'revision': (bp or {}).get('revision', 0), 'footage': footage_count(d)})
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
        elif not rows:
            print(f'{root} 里还没有拆过的参考片')
        for r in ([] if args.json else rows):
            print(f'{r["id"]}：{r["status"]}' + (f'（蓝图第 {r["revision"]} 版，素材 {r["footage"]} 个文件）' if r['revision'] else '（还没选取舍）')
                  + (f' · {r["title"]}' if r['title'] else ''))
        return
    if not args.dir:
        raise SystemExit('给 --dir <拆解目录>，或 --workspace <工作区>')
    out = Path(args.dir)
    state, bp = state_of(out)
    if state is None:
        raise SystemExit(f'{out} 还没有扫描过')
    if args.set:
        if bp is None:
            raise SystemExit(f'还没有蓝图，进度改不了：先 {ME} pick')
        if STATES.index(args.set) >= 2 and not bp.get('mine'):
            raise SystemExit(f'蓝图里还没有本人的文案和镜头，不能进“{args.set}”：先 {ME} plan')
        if args.footage:
            if not Path(args.footage).is_dir():
                raise SystemExit(f'素材文件夹不存在：{args.footage}')
            bp['footage'] = str(Path(args.footage).resolve())
        if args.set == STATES[2] and not bp.get('footage'):
            if not footage_count(out):
                raise SystemExit(f'{out / "素材"} 是空的，先别交给剪辑：问学员素材在哪，请他放进这个文件夹，'
                                 f'或者用 --footage <他给的文件夹> 记下来')
            bp['footage'] = str((out / '素材').resolve())
        bp['status'], bp['updated'] = args.set, today()
        save_blueprint(out, bp)
        state = args.set
    steps = {STATES[0]: f'还在拆：breakdown.json → build → 学员在网页上选取舍 → pick → 写 mine.json → plan',
             STATES[1]: f'等学员拍：拍摄单.md；拍完素材放进 {out.resolve() / "素材"}，学员说“{NEXT_LINE}”后，把进度设成“待剪辑”交给序幕',
             STATES[2]: '交给序幕按蓝图剪；本 skill 不剪辑', STATES[3]: '序幕正在剪', STATES[4]: '成片已交付'}
    print(f'{out.name}：{state}' + (f'（蓝图第 {bp["revision"]} 版，{bp["updated"]}，素材 {footage_count(out)} 个文件）' if bp else '（还没选取舍）'))
    print('下一步：' + steps[state])


def xumu_dir():
    """同级目录里的序幕；没装返回 None。"""
    p = SKILL.parent / 'xumu'
    return p if (p / 'SKILL.md').is_file() else None


def cmd_doctor(args):
    ok = True
    for tool in ('ffmpeg', 'ffprobe'):
        found = shutil.which(tool)
        ok = ok and bool(found)
        print(f'{"✓" if found else "✗"} {tool}' + ('' if found else '：没找到。装了序幕就运行它的 setup_env.py，没装就自己装 ffmpeg'))
    print(f'{"✓" if PAGE.is_file() else "✗"} 网页模板 {PAGE}')
    x = xumu_dir()
    if x:
        print(f'✓ 序幕在 {x}：转录用 "{sys.executable}" "{x / "scripts" / "transcribe_cloud.py"}" run --engine local --edit <拆解目录> <视频>；拍完由它剪辑')
    else:
        print('· 没找到同级的序幕（xumu）：拆解、文案、拍摄单照做；语速和字数不出；剪辑要装序幕')
    return 0 if ok and PAGE.is_file() else 1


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
    p = sub.add_parser('scan', help='清点、切点候选、响度、联络表、预览片')
    p.add_argument('video'); p.add_argument('--dir', required=True); p.add_argument('--id'); p.add_argument('--force', action='store_true')
    p.set_defaults(func=cmd_scan)
    p = sub.add_parser('strip', help='细看条：某几个时间点前后各 1 秒、每秒 10 帧')
    p.add_argument('--dir', required=True); p.add_argument('--at', nargs='+', type=float, required=True, metavar='秒')
    p.set_defaults(func=cmd_strip)
    p = sub.add_parser('numbers', help='只看镜头和段落，打印量出来的数字')
    p.add_argument('--dir', required=True); p.add_argument('--transcript')
    p.set_defaults(func=cmd_numbers)
    p = sub.add_parser('build', help='检查 breakdown.json 并出网页')
    p.add_argument('--dir', required=True)
    p.add_argument('--transcript', help='序幕的转录文件；默认找 <dir>/transcript.json，再找 <dir>/transcripts/*.json')
    p.set_defaults(func=cmd_build)
    p = sub.add_parser('pick', help='17 项取舍 → 蓝图.json 和 对标单.md')
    p.add_argument('--dir', required=True)
    p.add_argument('--from-text', help='网页“骨架与取舍”页里复制出来的那段话，整段传进来')
    p.add_argument('--pick', nargs='*', metavar='项=取舍', help='项写英文键或中文名，如 hook=改:想用提问开头 光线=不要；没提到的按照用')
    p.add_argument('--keep-all', action='store_true', help='学员全部照用')
    p.add_argument('--about', help='快速定位问到的本人情况，写在对标单开头')
    p.add_argument('--target', type=int, help='本人想做多长，按秒；默认用 breakdown.json 的 target_s')
    p.add_argument('--drop', nargs='*', metavar='段', help='内容结构选“改”时拿掉的段，写段名或编号，如 --drop 摆数据 s05；不传沿用上一版，传空就全部放回')
    p.add_argument('--resolve', nargs='*', metavar='冲突=选项', help='取舍冲突本人选了哪个，如 form-pip=keep-pip；网页复制的那段话里的“冲突｜…”行也认')
    p.set_defaults(func=cmd_pick)
    p = sub.add_parser('plan', help='mine.json → 蓝图、口播文案.md、拍摄单.md')
    p.add_argument('--dir', required=True); p.add_argument('--mine', help='默认 <dir>/mine.json')
    p.set_defaults(func=cmd_plan)
    p = sub.add_parser('audit', help='只读对账：取舍冲突、每条取舍落到哪些镜头、覆盖率和参考片比')
    p.add_argument('--dir', required=True); p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_audit)
    p = sub.add_parser('status', help='看进度或改进度')
    p.add_argument('--dir'); p.add_argument('--workspace', help='列出 <工作区>/refcheck/ 下所有参考片的进度')
    p.add_argument('--set', choices=STATES); p.add_argument('--json', action='store_true')
    p.add_argument('--footage', help='学员的素材不在 <dir>/素材 时，记下它在哪')
    p.set_defaults(func=cmd_status)
    p = sub.add_parser('serve', help='本机网页服务')
    p.add_argument('--dir', required=True); p.add_argument('--port', type=int, default=8766)
    p.set_defaults(func=cmd_serve)
    p = sub.add_parser('doctor', help='这台电脑能不能跑')
    p.set_defaults(func=cmd_doctor)
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):           # Windows 的管道默认不是 UTF-8
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
