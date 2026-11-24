#!/usr/bin/env python3
"""按蓝图剪之前对账、样片和成片复测。蓝图是 vvai-xumu-refcheck 写的 蓝图.json，只读不改。

  check    开剪前对账：每条照用 / 改的取舍落在画面方案（visual-plan.json）哪里，做到 / 部分 / 没做 / 冲突；
           同时做素材体检：实拍的人像位置、分辨率满不满足取舍的前提（下半屏有没有留空、能不能放大成近景）。
           没做、部分、冲突和体检不满足的项列成“要问学员”，放进开剪时一次问完的那条消息。有要问的退出码 1。
  measure  复测对比表：口播占比、B-roll 叠加占比、全屏素材占比、花字占比、每分钟切换、语速，和蓝图 measured 并排，
           超出阈值的标出来；--until 30 只量样片那一段，并列出全片用到、样片里没有的版式。

  python blueprint_check.py check   --blueprint <蓝图.json> [--plan <edit>/visual-plan.json] [--footage <素材文件夹或文件> …]
                                    [--subject 0.22:0.60 | --subject 文件名=0.22:0.60] [--out <edit>/verify/blueprint-check.md] [--json]
  python blueprint_check.py measure --blueprint <蓝图.json> --plan <edit>/visual-plan.json [--until 30] [--video <成片.mp4>]
                                    [--captions <edit>/captions.json] [--out <edit>/verify/remeasure.md] [--json]

画面方案里一个镜头做的是蓝图里哪一层：镜头 id 就是蓝图的编号（s04-1a），或者写 "blueprint": "s04-1a"（可以是列表）。
版式写在镜头的 "layout" 上：full 全屏素材、lower 下半屏画中画、pip 小窗、split 分屏、card 证据卡片、text 花字大字、
caption 字幕、transition 转场、talk 口播底层；没写时按 props 和用途猜，猜的会标“猜”。只用标准库，量分辨率用 ffprobe。
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

PICKS = ('照用', '改', '不要')
FACE_TYPES = {'talk', 'interview'}
NEED_SIZE = {'live', 'talk', 'interview'}
EDIT_KINDS = {'text', 'graphic'}
EDIT_BASES = {'text', 'chart'}
BROLL_OVERS = {'video', 'image', 'pip'}
TYPES = {'talk': '口播出镜', 'interview': '同期声采访'}
OVERS = {'pip': '人物小窗', 'video': 'B-roll 视频', 'image': 'B-roll 图片', 'text': '花字大字', 'graphic': '贴纸图形'}
LAYOUTS = {'full': '全屏素材', 'lower': '下半屏画中画', 'pip': '小窗', 'split': '分屏', 'card': '证据卡片', 'text': '花字大字',
           'caption': '字幕', 'transition': '转场', 'talk': '口播底层', 'other': '其他'}
PIP_LAYOUTS = {'lower', 'pip', 'split'}            # 人还在画面里、素材叠在一部分上
COVER_LAYOUTS = {'full', 'card'}                   # 盖住整个口播画面
PLAIN_LAYOUTS = {'caption', 'transition', 'talk', 'other'}
STATUS = ('做到', '部分', '没做', '冲突')
VIDEO_EXT = {'.mp4', '.mov', '.m4v', '.mkv', '.avi', '.webm'}
# 和 vvai-xumu-refcheck/scripts/refcheck.py 的冲突规则一致；蓝图里有 conflicts 时以蓝图为准，这里只给旧蓝图补查
ALWAYS_ON = re.compile(r'口播一直在|人一直在|人脸永远|上人下素材|下半屏|软分屏|分屏')
NO_PERSON = re.compile(r'画外音|旁白|不出镜|不露脸|全屏[^，。；;]{0,8}(图|画面|素材|空镜)')
# 和参考片差多少算超出：(最小差值, 下限比例, 上限比例)
LIMITS = {'%': (10, 0.6, 1.6), '次': (3, 0.6, 1.6), '字/秒': (0.8, 0.8, 1.25)}


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def kept(p):
    return bool(p) and p.get('pick') != PICKS[2]


def says(p, own=False):
    if not kept(p):
        return ''
    if own:
        return str((p.get('change') if p.get('pick') == PICKS[1] and p.get('change') else p.get('method')) or '')
    return ' '.join(str(p.get(f) or '') for f in ('rule', 'method', 'change'))


def conflicts_of(bp):
    """蓝图记下的冲突；旧蓝图没有这一项时按同样的规则补查（补查出来的一律算没定）。"""
    if 'conflicts' in bp:
        return bp['conflicts'] or []
    picks, out = bp.get('picks') or {}, []
    on = [k for k in ('pip', 'mix') if ALWAYS_ON.search(says(picks.get(k)))]
    form = says(picks.get('form'), own=True)
    if on and NO_PERSON.search(form):
        out.append({'id': 'form-pip', 'between': ['form', *on], 'chosen': None,
                    'why': f'表现形式要“{form}”，可' + '、'.join(picks[k]['name'] for k in on) + '要口播一直在、素材叠在下半屏',
                    'options': [{'id': 'keep-pip', 'label': '人一直在：全片保留口播画面，素材叠在下半屏'},
                                {'id': 'keep-form', 'label': f'按表现形式：{form}；画中画只用在本人出镜的那部分'}]})
    if 'pip' in on and (picks.get('position') or {}).get('pick') == PICKS[2]:
        out.append({'id': 'position-pip', 'between': ['position', 'pip'], 'chosen': None,
                    'why': '画中画要下半屏叠素材，景别与人物位置却选了“不要”',
                    'options': [{'id': 'keep-pip', 'label': '拍的时候下半屏留空'}, {'id': 'own-frame', 'label': '按本人构图拍，素材改成不挡脸的小窗'}]})
    return out


# ---------------------------------------------------------------- 蓝图的镜头表

def mine_layers(bp):
    """蓝图 mine → ({编号: 层}, 全片秒数)。层带 kind（base / over）、seg、dur、box。"""
    layers, film = {}, 0.0
    for s in (bp.get('mine') or {}).get('segments') or []:
        film += s.get('target_s') or 0
        for sh in s.get('shots') or []:
            layers[sh['id']] = {**sh, 'layer': 'base', 'seg': s['id']}
            for o in sh.get('over') or []:
                layers[o['id']] = {**o, 'layer': 'over', 'seg': s['id'], 'base_of': sh['id'], 'dur_s': min(num(o.get('dur_s')), num(sh.get('dur_s')))}
    return layers, film


def num(v):
    return v if isinstance(v, (int, float)) else 0


def landing(key, bp, layers):
    """旧蓝图没有 applied_to 时按 refcheck 的规则推：这条取舍会落在哪些镜头上。"""
    p = (bp.get('picks') or {}).get(key) or {}
    if 'applied_to' in p:
        return p['applied_to']
    base = [x for x in layers.values() if x['layer'] == 'base']
    over = [x for x in layers.values() if x['layer'] == 'over']
    real = lambda x: x.get('source') in ('shoot', 'own')
    segs = (bp.get('mine') or {}).get('segments') or []
    if key == 'hook':
        return [sh['id'] for sh in segs[0]['shots']] if segs else []
    if key == 'position':
        return [x['id'] for x in base if x.get('base') in NEED_SIZE and real(x)]
    if key in ('angle', 'light', 'scene'):
        return [x['id'] for x in base if real(x)]
    if key == 'pip':
        return [x['id'] for x in over if x.get('box') and x.get('kind') not in EDIT_KINDS]
    if key == 'mix':
        return [x['id'] for x in over if x.get('kind') in BROLL_OVERS] + [x['id'] for x in base if x.get('base') not in FACE_TYPES | EDIT_BASES]
    return 'global'


def ref_numbers(bp, form_first=False, talk_share=None):
    """蓝图 measured → 参考片的口播占比、B-roll 叠加、全屏素材、花字占比、每分钟切换、语速。"""
    m = bp.get('measured') or {}
    tp, op, out = m.get('type_pct') or {}, m.get('over_pct') or {}, {}
    if tp:
        out['talk'] = round(sum(tp.get(v, 0) for v in TYPES.values()), 1)
        out['full'] = round(100 - out['talk'], 1)
    if op:
        out['broll'] = round(sum(op.get(OVERS[k], 0) for k in BROLL_OVERS), 1)
        out['text'] = round(sum(op.get(OVERS[k], 0) for k in EDIT_KINDS), 1)
        if form_first and talk_share is not None:
            out['broll_scaled'] = round(out['broll'] * talk_share / 100, 1)
    if 'cuts_per_min' in m:
        out['cuts'] = m['cuts_per_min']
    if 'chars_per_s' in m:
        out['cps'] = m['chars_per_s']
    return out


# ---------------------------------------------------------------- 画面方案

def layout_of(shot, layer=None):
    """(版式, 是不是猜的)。"""
    for v in (shot.get('layout'), (shot.get('props') or {}).get('layout')):
        if v in LAYOUTS:
            return v, False
    props, purpose = shot.get('props') or {}, str(shot.get('purpose') or '')
    box = str(props.get('box') or (layer or {}).get('box') or '') if props.get('box') else ''
    frames = shot.get('duration_frames') or 0
    if shot.get('id') == 'captions' or (re.search(r'字幕', purpose) and not props.get('image')):
        return 'caption', True
    if re.search(r'黑场|转场|叠化', purpose) and frames and frames <= 30:
        return 'transition', True
    if box:
        return ('lower' if re.search(r'下半屏|下方|底部', box) else 'pip'), True
    if shot.get('evidence') or props.get('url'):
        return 'card', True
    if props.get('image') or props.get('video') or (shot.get('route') in ('external', 'real') and shot.get('role') == 'overlay'):
        return 'full', True
    if shot.get('role') == 'background' and shot.get('route') == 'real':
        return 'talk', True
    if shot.get('screen_text') or props.get('lines'):
        return 'text', True
    return 'other', True


def plan_shots(plan, layers):
    """画面方案的镜头 → [{id, refs（对上的蓝图编号）, layout, guessed, s, e}]。没算出帧数的镜头 s/e 是 None。"""
    fps = (plan.get('timeline') or {}).get('fps') or 30
    out = []
    for sh in plan.get('shots') or []:
        refs = sh.get('blueprint') or ([sh['id']] if sh.get('id') in layers else [])
        refs = [refs] if isinstance(refs, str) else list(refs)
        lay, guessed = layout_of(sh, layers.get(refs[0]) if refs else None)
        s = sh.get('from_frame') / fps if isinstance(sh.get('from_frame'), (int, float)) else None
        e = s + sh['duration_frames'] / fps if s is not None and isinstance(sh.get('duration_frames'), (int, float)) else None
        out.append({'id': sh.get('id'), 'refs': refs, 'layout': lay, 'guessed': guessed, 's': s, 'e': e, 'role': sh.get('role')})
    return out


def film_len(plan):
    t = plan.get('timeline') or {}
    return (t.get('total_frames') or 0) / (t.get('fps') or 30)


def union(spans, lo, hi):
    """[(s, e)] 在 [lo, hi) 里合起来有多少秒。"""
    total, cur = 0.0, None
    for s, e in sorted((max(s, lo), min(e, hi)) for s, e in spans if s is not None and e is not None and min(e, hi) > max(s, lo)):
        if cur and s <= cur[1]:
            cur[1] = max(cur[1], e)
        else:
            if cur:
                total += cur[1] - cur[0]
            cur = [s, e]
    return total + (cur[1] - cur[0] if cur else 0.0)


def talk_base(plan):
    """底层是不是口播：video 模式带整条口播底片，或者底层镜头标了 talk。"""
    return bool(plan.get('base_video')) and plan.get('input_mode') == 'video'


# ---------------------------------------------------------------- 素材体检

def probe(path):
    if not shutil.which('ffprobe'):
        return None
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:stream_side_data=rotation',
                        '-of', 'json', str(path)], capture_output=True, text=True, encoding='utf-8', errors='replace')
    try:
        st = json.loads(r.stdout)['streams'][0]
    except (ValueError, KeyError, IndexError):
        return None
    w, h = st['width'], st['height']
    rot = next((abs(int(d.get('rotation', 0))) for d in st.get('side_data_list') or [] if 'rotation' in d), 0)
    return (h, w) if rot in (90, 270) else (w, h)


def footage_files(paths):
    out = []
    for p in paths or []:
        p = Path(p)
        if p.is_dir():
            out += sorted(f for f in p.iterdir() if f.suffix.lower() in VIDEO_EXT)
        elif p.is_file():
            out.append(p)
    return out


def parse_subjects(items):
    """--subject 0.22:0.60（全部文件）或 文件名=0.22:0.60 → {文件名或 '*': (头顶, 下巴)}，画面高度的比例。"""
    out = {}
    for item in items or []:
        name, _, val = item.rpartition('=')
        try:
            top, chin = (float(x) for x in val.split(':'))
        except ValueError:
            raise SystemExit(f'--subject 写成 头顶:下巴（画面高度的比例，如 0.22:0.60），或 文件名=0.22:0.60；收到 {item!r}')
        if not 0 <= top < chin <= 1:
            raise SystemExit(f'--subject {item}：头顶要小于下巴，都在 0～1 之间')
        out[name or '*'] = (top, chin)
    return out


def detect_subject(path):
    """装了 opencv 就自动量人脸（取片中三帧，最大那张脸）；没装返回 None。"""
    try:
        import cv2
    except ImportError:
        return None
    cap = cv2.VideoCapture(str(path))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    found = []
    for at in (0.25, 0.5, 0.75):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * at))
        ok, frame = cap.read()
        if not ok:
            continue
        h = frame.shape[0]
        faces = cascade.detectMultiScale(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), 1.1, 5, minSize=(60, 60))
        if len(faces):
            x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
            found.append(((y - fh * 0.35) / h, (y + fh * 1.1) / h))    # 框是眉到嘴，往上补额头、往下补下巴
    cap.release()
    if not found:
        return None
    return round(min(f[0] for f in found), 3), round(max(f[1] for f in found), 3)


def grab_frame(path, dest):
    if shutil.which('ffmpeg'):
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '3', '-i', str(path), '-frames:v', '1', '-vf', 'scale=360:-2', str(dest)],
                       capture_output=True)
        return dest if dest.exists() else None


def pip_top(bp):
    """画中画规则里下半屏占多少 → 素材上沿在画面高度的哪里（0.55 = 下半屏 45%）。"""
    m = re.search(r'下半屏[^0-9%]{0,6}(\d{2})\s*%', says((bp.get('picks') or {}).get('pip')))
    return 1 - int(m.group(1)) / 100 if m else 0.5


def zoom_need(bp):
    picks = bp.get('picks') or {}
    m = re.search(r'(\d(?:\.\d+)?)\s*倍', ' '.join(says(picks.get(k)) for k in ('angle', 'position')))
    return float(m.group(1)) if m else None


def health(bp, files, subjects, out_size, frames_dir=None):
    """素材体检：每个视频文件一行，和取舍的前提对一遍。返回 (行, 要问的)。"""
    picks, rows, ask = bp.get('picks') or {}, [], []
    need_lower = kept(picks.get('pip')) and ALWAYS_ON.search(says(picks.get('pip')))
    top_line, zoom = pip_top(bp), zoom_need(bp)
    ow, oh = out_size
    for f in files:
        size = probe(f)
        subj = subjects.get(f.name) or subjects.get('*')
        how = '手量'
        if not subj:
            subj, how = detect_subject(f), '自动量'
        notes, fixes = [], []
        if size and zoom:
            room = min(size[0] / ow, size[1] / oh)
            if room < zoom - 0.01:
                notes.append(f'分辨率 {size[0]}×{size[1]}，近景要放大 {zoom} 倍，最多只能无损放大 {room:.2f} 倍')
                fixes.append(f'近景放大不超过 {max(1.0, room * 1.1):.2f} 倍（略糊可接受），或者补拍 4K')
        if subj and need_lower:
            head, chin = subj
            limit = top_line - 0.03
            if chin > limit:
                shift = chin - limit
                notes.append(f'下巴在 {chin:.0%} 高度，下半屏 {1 - top_line:.0%} 的素材上沿在 {top_line:.0%}，直接叠会挡脸')
                fixes.append(f'人像整体上移 {shift:.0%}（{round(shift * oh)} 像素，露出的底边正好被素材盖住）'
                             + (f'，或者以头顶为基准缩小到 {limit / chin:.0%}' if head - shift < 0.02 else '')
                             + '；还不够就把素材收窄成不挡脸的小窗')
        if subj and kept(picks.get('position')) and re.search(r'上三分之一', says(picks.get('position'))):
            mid = (subj[0] + subj[1]) / 2
            if mid > 0.42:
                notes.append(f'脸的中心在 {mid:.0%} 高度，规则要脸在画面上三分之一')
                fixes.append('剪辑时人像上移，或者近景裁切时把脸放到上三分之一')
        frame = None
        if not subj:
            frame = grab_frame(f, frames_dir / f'{f.stem}.jpg') if frames_dir else None
            notes.append('人像位置没量' + (f'：看 {frame} 后用 --subject {f.name}=头顶:下巴 传进来' if frame else '：用 --subject 传头顶和下巴的高度'))
        rows.append({'file': f.name, 'size': f'{size[0]}×{size[1]}' if size else '量不出', 'subject': subj, 'how': how if subj else '',
                     'ok': not fixes and bool(subj), 'notes': notes, 'fixes': fixes})
        if fixes:
            ask.append(f'素材 {f.name}：' + '；'.join(notes) + '。补救：' + '；'.join(fixes) + '。照这样处理可以吗？')
    return rows, ask


# ---------------------------------------------------------------- check：开剪前对账

def check(bp, plan=None, files=(), subjects=None, frames_dir=None):
    picks = bp.get('picks') or {}
    layers, film = mine_layers(bp)
    conflicts = conflicts_of(bp)
    open_ = [c for c in conflicts if not c.get('chosen')]
    form_first = any(c['id'] == 'form-pip' and c.get('chosen') == 'keep-form' for c in conflicts)
    talk_mine = sum(num(x.get('dur_s')) for x in layers.values() if x['layer'] == 'base' and x.get('base') in FACE_TYPES)
    ref = ref_numbers(bp, form_first, talk_mine / film * 100 if film else None)
    shots = plan_shots(plan, layers) if plan else []
    by_ref = {r: s for s in shots for r in s['refs']}
    total = film_len(plan) if plan else film
    out_size = ((plan or {}).get('timeline') or {}).get('width') or 1080, ((plan or {}).get('timeline') or {}).get('height') or 1920
    rows_h, ask_h = health(bp, files, subjects or {}, out_size, frames_dir)
    bad_h = {k for k in ('position', 'angle') if any(r['fixes'] for r in rows_h)}
    rows = []
    for k, p in picks.items():
        if not kept(p):
            continue
        where = landing(k, bp, layers)
        status, plan_where, note, via_health = STATUS[0], '', '', False
        clash = [c for c in open_ if k in c['between']]
        if where != 'global' and not where:
            status, note = STATUS[2], '蓝图镜头表里没有落点（unrealized）'
        elif k == 'pip' and plan:
            hits = [(i, by_ref.get(i)) for i in where] if where != 'global' else []
            done = [i for i, s in hits if s and s['layout'] in PIP_LAYOUTS]
            wrong = [f'{i} 做成了{LAYOUTS[s["layout"]]}' for i, s in hits if s and s['layout'] not in PIP_LAYOUTS]
            miss = [i for i, s in hits if not s]
            pip_s = union([(s['s'], s['e']) for s in shots if s['layout'] in PIP_LAYOUTS], 0, total)
            got = round(pip_s / total * 100, 1) if total else 0
            plan_where = '、'.join(s['id'] for s in shots if s['layout'] in PIP_LAYOUTS) or '—'
            want = ref.get('broll_scaled', ref.get('broll'))
            thin = want is not None and want >= 10 and got < want * 0.5
            note = '；'.join(x for x in [f'画中画版式占全片 {got}%' + (f'，参考片 B-roll 叠加 {want}%' if want is not None else ''),
                                          '、'.join(wrong), ('画面方案里没有 ' + '、'.join(miss)) if miss else ''] if x)
            status = STATUS[2] if not done and not pip_s else STATUS[1] if (wrong or miss or thin) else STATUS[0]
        elif k == 'mix' and plan:
            broll = [s for s in shots if s['layout'] in PIP_LAYOUTS | {'full'}]
            full_s = union([(s['s'], s['e']) for s in broll if s['layout'] == 'full'], 0, total)
            all_s = union([(s['s'], s['e']) for s in broll], 0, total)
            plan_where = '、'.join(s['id'] for s in broll) or '—'
            if not broll:
                status, note = STATUS[2], '画面方案里没有 B-roll'
            elif ALWAYS_ON.search(says(p)) and all_s and full_s / all_s > 0.5 and not form_first:
                status, note = STATUS[1], f'B-roll 有 {full_s / all_s:.0%} 是全屏，规则要口播一直在、素材叠在下半屏'
        elif k == 'subtitle' and plan:
            caps = [s['id'] for s in shots if s['layout'] == 'caption']
            plan_where = '、'.join(caps) or '—'
            status, note = (STATUS[0], '') if caps else (STATUS[2], '画面方案里没有字幕层')
        elif k == 'motion' and plan:
            texts = [s['id'] for s in shots if s['layout'] == 'text']
            plan_where = f'{len(texts)} 处花字'
            if ref.get('text') is not None and total:
                got = round(union([(s['s'], s['e']) for s in shots if s['layout'] == 'text'], 0, total) / total * 100, 1)
                note = f'花字占全片 {got}%，参考片 {ref["text"]}%'
                if far(ref['text'], got, '%'):
                    status = STATUS[1]
        elif k in bad_h:
            status, note, via_health = STATUS[1], '素材体检不满足，见下表', True
        if clash:                                     # 冲突优先，但画面方案里查到的情况照样写上
            status, note = STATUS[3], '；'.join([f'冲突 {c["id"]}' for c in clash] + ([note] if note else []))
        if not plan_where:
            plan_where = '全片规则' if where == 'global' else ('（还没有画面方案）' if not plan else '底层口播' if all(
                layers.get(i, {}).get('layer') == 'base' for i in where) else '、'.join(i for i in where if i in by_ref) or '—')
        rows.append({'key': k, 'name': p['name'], 'pick': p['pick'], 'blueprint': where, 'plan': plan_where,
                     'status': status, 'note': note, 'thin': p.get('status') == 'thin', 'via_health': via_health})
        if status == STATUS[0] and p.get('status') == 'thin' and not plan:
            rows[-1].update(status=STATUS[1], note='蓝图对账标了“没落实到位”')
    ask = []
    for c in open_:
        now = [f'{r["name"]}：{r["note"].split("；", 1)[1]}' for r in rows if r['key'] in c['between'] and '；' in r['note']]
        ask.append(f'取舍冲突（{c["id"]}）：{c["why"]}。' + (f'画面方案现在是：{"；".join(now)}。' if now else '')
                   + '二选一：' + '；'.join(f'{o["label"]}' for o in c['options']) + '。'
                   '选完交回拆解那边记下（refcheck.py pick --resolve），再按新蓝图剪')
    for r in rows:
        if r['status'] in (STATUS[1], STATUS[2]) and not r['via_health']:          # 体检的问题在下面单独问
            ask.append(f'{r["name"]}（{r["pick"]}）{r["status"]}：{r["note"] or "画面方案里没有落点"}。是按蓝图补上，还是就这样？')
    return {'picks': rows, 'health': rows_h, 'ask': ask + ask_h, 'conflicts': conflicts}


def check_text(res):
    lines = ['## 蓝图对账', '', '| 项 | 取舍 | 蓝图落点 | 画面方案落点 | 状态 | 说明 |', '|---|---|---|---|---|---|']
    for r in res['picks']:
        where = '全片' if r['blueprint'] == 'global' else '、'.join(r['blueprint']) or '—'
        lines.append(f'| {r["name"]} | {r["pick"]} | {cell(where)} | {cell(r["plan"])} | {r["status"]} | {cell(r["note"])} |')
    if res['health']:
        lines += ['', '## 素材体检', '', '| 文件 | 分辨率 | 人像（头顶–下巴） | 结论 | 补救 |', '|---|---|---|---|---|']
        for h in res['health']:
            subj = f'{h["subject"][0]:.0%}–{h["subject"][1]:.0%}（{h["how"]}）' if h['subject'] else '没量'
            lines.append(f'| {h["file"]} | {h["size"]} | {subj} | {cell("；".join(h["notes"]) or "满足")} | {cell("；".join(h["fixes"]))} |')
    lines += ['', '## 要问学员（放进开剪时一次问完的那条消息）', '']
    lines += [f'{i}. {a}' for i, a in enumerate(res['ask'], 1)] or ['没有：蓝图里的取舍都有落点，素材满足前提。']
    return '\n'.join(lines) + '\n'


def cell(v):
    return str(v or '').replace('|', '／').replace('\n', ' ')


# ---------------------------------------------------------------- measure：样片、成片复测

def far(ref, got, unit):
    gap, lo, hi = LIMITS[unit]
    return abs(got - ref) >= gap and (got < ref * lo or got > ref * hi)


def speech_rate(captions, lo, hi):
    """字幕或逐字时间戳 → 每秒几个字（只算起点落在 [lo, hi) 的）。"""
    if not captions:
        return None
    data = load(captions)
    if isinstance(data, dict):
        items = [(l.get('text', ''), l.get('start'), l.get('end')) for l in data.get('lines') or []]
    else:
        items = [(c.get('c', ''), c.get('t'), c.get('e')) for c in data]
    chars = sec = 0
    for text, s, e in items:
        if isinstance(s, (int, float)) and isinstance(e, (int, float)) and lo <= s < hi:
            chars += len(re.findall(r'[一-鿿]|[A-Za-z]+|\d+(?:\.\d+)?', str(text)))
            sec += max(0.0, e - s)
    return round(chars / sec, 1) if sec else None


def refcheck_module():
    """同级的 vvai-xumu-refcheck：用它量参考片的那套切点算法量成片，两边才比得上。"""
    here = Path(__file__).resolve().parent.parent.parent / 'vvai-xumu-refcheck' / 'scripts'
    if not (here / 'refcheck.py').exists():
        return None
    sys.path.insert(0, str(here))
    try:
        import refcheck
        return refcheck
    except Exception:
        return None
    finally:
        sys.path.remove(str(here))


def video_cuts(video, lo, hi):
    """成片里 [lo, hi) 有几个切点：硬切、黑场、叠化（不算待看的弱切点），和拆解量参考片同一套算法。量不了返回 None。"""
    rc = refcheck_module()
    if not video or not rc or not shutil.which('ffmpeg'):
        return None
    found = rc.candidates(rc.scene_scores(video), rc.gray_stream(video))
    return sum(1 for c in found if c['kind'] != 'weak' and lo <= c['t'] < hi)


def measure(bp, plan, until=None, captions=None, video=None):
    layers, _ = mine_layers(bp)
    shots = plan_shots(plan, layers)
    total = film_len(plan)
    hi = min(until, total) if until else total
    conflicts = conflicts_of(bp)
    form_first = any(c['id'] == 'form-pip' and c.get('chosen') == 'keep-form' for c in conflicts)
    span = lambda lays: union([(s['s'], s['e']) for s in shots if s['layout'] in lays], 0, hi)
    cover = span(COVER_LAYOUTS)
    if talk_base(plan):
        talk = hi - cover
    else:
        talk = span({'talk'})
    pct = lambda x: round(x / hi * 100, 1) if hi else 0
    ref = ref_numbers(bp, form_first, pct(talk))
    times = sorted({round(t, 1) for s in shots if s['layout'] not in PLAIN_LAYOUTS | {'text'}
                    for t in (s['s'], s['e']) if t is not None and 0 < t < hi})
    cuts = video_cuts(video, 0, hi)
    cpm = round((cuts if cuts is not None else len(times)) / hi * 60, 1) if hi else 0
    rows = []

    def row(key, name, mine, unit, ref_key, note=''):
        r = ref.get(ref_key)
        rows.append({'key': key, 'name': name, 'ref': r, 'mine': mine, 'unit': unit, 'note': note,
                     'far': r is not None and mine is not None and far(r, mine, unit)})
    row('talk', '口播占比', pct(talk), '%', 'talk', '已定后半段全屏图，低于参考片是预期的' if form_first else '')
    if form_first and rows[-1]['far']:
        rows[-1]['far'] = False
    row('broll', 'B-roll 叠加占比（画中画、小窗、分屏）', pct(span(PIP_LAYOUTS)), '%', 'broll_scaled' if form_first else 'broll',
        '按本人出镜的部分折算' if form_first else '')
    row('full', '全屏素材占比（全屏图、证据卡片）', pct(cover), '%', 'full', '参考片按非口播镜头算')
    row('text', '花字占比', pct(span({'text'})), '%', 'text')
    row('cuts', '每分钟切换', cpm, '次', 'cuts', '按成片量：硬切、黑场、叠化' if cuts is not None else '按画面方案估：素材层的进出')
    row('cps', '语速', speech_rate(captions, 0, hi), '字/秒', 'cps', '按字幕时间算，含句间停顿，会略低')
    used = {s['layout'] for s in shots if s['layout'] not in PLAIN_LAYOUTS}
    seen = {s['layout'] for s in shots if s['layout'] not in PLAIN_LAYOUTS and s['s'] is not None and s['s'] < hi}
    guessed = sorted({s['id'] for s in shots if s['guessed'] and s['layout'] not in PLAIN_LAYOUTS})
    return {'window_s': round(hi, 1), 'total_s': round(total, 1), 'rows': rows, 'layouts_used': sorted(used),
            'layouts_in_window': sorted(seen), 'layouts_missing': sorted(used - seen) if until else [], 'guessed': guessed}


def measure_text(res):
    head = f'前 {res["window_s"]} 秒（样片）' if res['window_s'] < res['total_s'] else f'全片 {res["total_s"]} 秒（成片）'
    lines = [f'## 复测对比：{head}', '', '| 指标 | 参考片（蓝图 measured） | 本片 | 结论 |', '|---|---|---|---|']
    for r in res['rows']:
        ref = '—' if r['ref'] is None else f'{r["ref"]}{r["unit"]}'
        got = '量不出' if r['mine'] is None else f'{r["mine"]}{r["unit"]}'
        verdict = '⚠ 超出' if r['far'] else ('—' if r['ref'] is None or r['mine'] is None else '可以')
        lines.append(f'| {r["name"]} | {ref} | {got} | {verdict}' + (f'（{cell(r["note"])}）' if r['note'] else '') + ' |')
    lines += ['', '全片用到的版式：' + ('、'.join(LAYOUTS[x] for x in res['layouts_used']) or '只有口播和字幕')]
    if res['layouts_missing']:
        lines.append('**样片里没有的版式：' + '、'.join(LAYOUTS[x] for x in res['layouts_missing'])
                     + '**。每种单独做一段类型样片，和样片一起给学员看。')
    if res['guessed']:
        lines.append('这几个镜头没写 layout，版式是猜的：' + '、'.join(res['guessed']) + '。猜错了就在 visual-plan.json 里写上 layout 再量。')
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------- 命令

def emit(text, data, args):
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding='utf-8')
    print(json.dumps(data, ensure_ascii=False, indent=1) if args.json else text)


def cmd_check(args):
    bp = load(args.blueprint)
    plan = load(args.plan) if args.plan else None
    footage = args.footage
    if footage is None and bp.get('footage'):
        footage = [bp['footage']]
    frames = Path(args.out).parent / 'blueprint-frames' if args.out else None
    res = check(bp, plan, footage_files(footage), parse_subjects(args.subject), frames)
    emit(check_text(res), res, args)
    return 1 if res['ask'] else 0


def cmd_measure(args):
    bp, plan = load(args.blueprint), load(args.plan)
    captions = args.captions
    if captions is None:
        near = Path(args.plan).parent
        captions = next((str(near / n) for n in ('captions.json', 'cue_chars.json') if (near / n).exists()), None)
    res = measure(bp, plan, args.until, captions, args.video)
    emit(measure_text(res), res, args)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('check', help='开剪前对账和素材体检')
    p.add_argument('--blueprint', required=True); p.add_argument('--plan')
    p.add_argument('--footage', nargs='*', help='素材文件夹或文件；默认用蓝图 footage 记的文件夹')
    p.add_argument('--subject', nargs='*', help='人像头顶和下巴在画面高度的哪里：0.22:0.60，或 文件名=0.22:0.60')
    p.add_argument('--out'); p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_check)
    p = sub.add_parser('measure', help='样片、成片复测对比表')
    p.add_argument('--blueprint', required=True); p.add_argument('--plan', required=True)
    p.add_argument('--until', type=float, help='只量开头几秒（样片）'); p.add_argument('--video', help='渲好的样片或成片，用来数画面切换')
    p.add_argument('--captions', help='字幕 captions.json 或逐字时间 cue_chars.json；默认找画面方案旁边的')
    p.add_argument('--out'); p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_measure)
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
