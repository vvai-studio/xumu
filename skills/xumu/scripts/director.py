#!/usr/bin/env python3
"""创作板块的文件工具：三层档案（品牌 / 栏目 / 本片）、创作决策书（编剧页 + 导演页）、合并写入 project.md。

只管结构、校验、渲染与合并；内容判断（脊梁、故事线、风格方向）由总控写进 JSON。
"""
import argparse
import datetime as dt
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

SCHEMA_VERSION = 1
MODES = ('full-auto', 'semi', 'pro')
SPINES = ('narration', 'storyline', 'script', 'music', 'order')
FREEDOM = ('L0', 'L1', 'L2', 'L3')
SERIES_ACTIONS = ('reuse', 'new', 'one-off')
STATUSES = ('proposed', 'confirmed', 'edited')
MEDIA_EXT = {'.mp4', '.mov', '.mkv', '.webm', '.m4v', '.mp3', '.wav', '.m4a', '.aac', '.flac',
             '.jpg', '.jpeg', '.png', '.webp', '.heic'}
TEXT_EXT = {'.md', '.txt', '.docx', '.json', '.srt'}

MODE_TEXT = {
    'full-auto': '全托：我只会在故事线、风格方向和前 60 秒参考片三处停下来问你，其余按记录的理由推进；付费、超时渲染、缺素材时另问。说"每步都问我"切到专业，说"默认通过但给我看"切到半托。',
    'semi': '半托：两页都给你看，默认通过，你可以改任何一格；后面在剪辑策略、画面方案、参考片门三处确认。说"你看着办"切到全托，说"每步都问我"切到专业。',
    'pro': '专业：两页都要你逐格确认，后面的每个确认点都停。说"你看着办"切到全托。',
}

# 决策书的格：编号 → (页, 标题, 必填字段, 可选字段)
GRIDS = {
    '0': ('归属', '归属', ('series_action',), ('series', 'series_confidence')),
    '1': ('编剧页', '有什么', ('inputs',), ('gaps',)),
    '2': ('编剧页', '脊梁', ('spine',), ()),
    '3': ('编剧页', '一句话', ('promise',), ()),
    '4': ('编剧页', '故事线', ('storyline',), ()),
    '5': ('编剧页', '删留', ('target_duration',), ('must_keep', 'cut_candidates', 'opener', 'closer')),
    '6': ('导演页', '风格方向', ('style_choice',), ('style_options',)),
    '7': ('导演页', '画面与节奏', ('visual_ratio',), ('strong_motion_slots', 'evidence_segments', 'rhythm')),
    '8': ('导演页', '声音', ('narration',), ('music_direction', 'sfx_level', 'live_sound')),
    '9': ('导演页', '预算与自由度', ('freedom', 'mode'), ('paid_items', 'render_estimate_min')),
}

BRAND_TEMPLATE = {
    'schema_version': SCHEMA_VERSION,
    'name': '',
    'creator': {'on_camera': 'corner', 'portrait': '', 'allow_zoom': True},
    'platforms': [],
    'language': 'zh',
    'palette': {'primary': '', 'secondary': '', 'background': ''},
    'typography': {'title': '', 'body': '', 'handwriting': '', 'license': ''},
    'voice': {'kind': 'original', 'name': ''},
    'intro_outro': {'intro': 'none', 'outro': 'none'},
    'forbidden': [],
    'references': [],
}

SERIES_TEMPLATE = {
    'schema_version': SCHEMA_VERSION,
    'key': '',
    'title': '',
    'description': '',
    'content_hint': '',
    'spine': {'kind': 'narration', 'narration': 'original'},
    'audience': {'who': '', 'knowledge': '', 'goal': ''},
    'platforms': [],
    'style': {'main': '', 'assist': '', 'strength': '中', 'avoid': []},
    'edit_policy': {'cut': 'natural', 'opener': '', 'keep_stumbles': False, 'subtitles_by': 'xumu', 'pace': ''},
    'duration': {'target_s': [60, 180], 'hard_max_s': None, 'form': 'short'},
    'visual_ratio': {'person': 0.3, 'real': 0.4, 'animation': 0.3, 'strong_motion': 'opener'},
    'sound': {'music': '', 'sfx': '轻', 'live_sound': False},
    'freedom': 'L1',
    'preset': '',
}

# 合并到 project.md 的项：(标签, 取值路径, 本片格号.字段 或 None)
MERGE_ITEMS = (
    ('栏目', 'series.title', None),
    ('脊梁', 'series.spine.kind', '2.spine.kind'),
    ('一句话', None, '3.promise'),
    ('受众与目的', 'series.audience', None),
    ('平台', 'series.platforms|brand.platforms', None),
    ('主风格', 'series.style.main', '6.style_choice'),
    ('辅助风格', 'series.style.assist', None),
    ('风格强度', 'series.style.strength', None),
    ('避开清单', 'series.style.avoid', None),
    ('剪辑尺度', 'series.edit_policy.cut', None),
    ('目标时长', 'series.duration', '5.target_duration'),
    ('画面比例', 'series.visual_ratio', '7.visual_ratio'),
    ('强动效位置', 'series.visual_ratio.strong_motion', '7.strong_motion_slots'),
    ('旁白', 'brand.voice.kind', '8.narration'),
    ('音乐方向', 'series.sound.music', '8.music_direction'),
    ('自由度', 'series.freedom', '9.freedom'),
    ('托管模式', None, '9.mode'),
    ('人像', 'brand.creator', None),
    ('品牌色', 'brand.palette', None),
    ('字体', 'brand.typography', None),
    ('禁区', 'brand.forbidden', None),
)
BEGIN = '<!-- director:begin -->'
END = '<!-- director:end -->'


def today():
    return dt.date.today().isoformat()


def now():
    return dt.datetime.now().replace(microsecond=0).isoformat()


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def dump(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def deep_merge(base, override):
    out = json.loads(json.dumps(base))
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def filled(value):
    """空串、空容器、只含空值的容器都算没填。"""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, dict):
        return any(filled(v) for v in value.values())
    if isinstance(value, list):
        return any(filled(v) for v in value)
    return True


def get_path(data, dotted):
    cur = data
    for part in dotted.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def slug(text):
    text = re.sub(r'[^0-9A-Za-z一-鿿]+', '-', text.strip()).strip('-').lower()
    return text or 'series'


# ---------------------------------------------------------------- 档案

def channel_dir(workspace):
    return Path(workspace) / 'channel'


def read_channel(channel):
    channel = Path(channel)
    brand_file = channel / 'brand.json'
    if not brand_file.is_file():
        raise SystemExit(f'没有频道档案：{brand_file}。先运行 director.py init --workspace <工作区>')
    brand = load(brand_file)
    series = {}
    for file in sorted((channel / 'series').glob('*.json')):
        series[file.stem] = load(file)
    return brand, series


def log_change(channel, line):
    path = Path(channel) / 'changelog.md'
    if not path.exists():
        path.write_text('# 频道档案改动日志\n\n', encoding='utf-8')
    with path.open('a', encoding='utf-8') as stream:
        stream.write(f'- {today()} {line}\n')


def cmd_init(args):
    channel = channel_dir(args.workspace)
    brand_file = channel / 'brand.json'
    if brand_file.exists() and not args.force:
        raise SystemExit(f'已有频道档案：{brand_file}（加 --force 覆盖品牌层，栏目不动）')
    brand = deep_merge(BRAND_TEMPLATE, load(args.from_json) if args.from_json else {})
    if args.name:
        brand['name'] = args.name
    if args.platform:
        brand['platforms'] = list(args.platform)
    brand['created'] = brand.get('created') or today()
    brand['updated'] = today()
    dump(brand_file, brand)
    (channel / 'series').mkdir(exist_ok=True)
    if not (channel / 'changelog.md').exists():
        (channel / 'changelog.md').write_text('# 频道档案改动日志\n\n', encoding='utf-8')
    log_change(channel, f'建档：品牌层 {brand["name"] or "(未命名)"}')
    missing = [k for k in ('name', 'platforms') if not filled(brand.get(k))]
    print(f'频道档案已建：{channel}')
    if missing:
        print('品牌层还缺：' + '、'.join(missing) + '（可用 --from 答案.json 补，或直接改 brand.json）')
    print('下一步：director.py series add --channel <channel> --key <栏目> --title <显示名>')


def cmd_series(args):
    channel = Path(args.channel)
    if args.series_cmd == 'list':
        _, series = read_channel(channel)
        if not series:
            print('还没有栏目')
        for key, item in series.items():
            print(f'{key}\t{item.get("title", "")}\t脊梁={get_path(item, "spine.kind")}\t主风格={get_path(item, "style.main") or "-"}')
        return
    read_channel(channel)  # 确认品牌层存在
    key = slug(args.key)
    file = channel / 'series' / f'{key}.json'
    if file.exists() and not args.force:
        raise SystemExit(f'栏目已存在：{file}（加 --force 覆盖）')
    base = SERIES_TEMPLATE
    if args.copy_from:
        src = channel / 'series' / f'{slug(args.copy_from)}.json'
        if not src.is_file():
            raise SystemExit(f'要复制的栏目不存在：{src}')
        base = load(src)
    item = deep_merge(base, load(args.from_json) if args.from_json else {})
    item['key'] = key
    item['title'] = args.title or item.get('title') or key
    if args.spine:
        item.setdefault('spine', {})['kind'] = args.spine
    if args.style:
        item.setdefault('style', {})['main'] = args.style
    item['created'] = item.get('created') if not args.copy_from else today()
    item['created'] = item['created'] or today()
    item['updated'] = today()
    dump(file, item)
    log_change(channel, f'新建栏目 {key}（{item["title"]}）' + (f'，复制自 {args.copy_from}' if args.copy_from else ''))
    print(f'栏目已写：{file}')


# ---------------------------------------------------------------- 清点素材

def ffprobe_facts(path):
    if not shutil.which('ffprobe'):
        return None
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
                             capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    try:
        info = json.loads(out.stdout or '{}')
    except json.JSONDecodeError:
        return None
    streams = info.get('streams', [])
    video = next((s for s in streams if s.get('codec_type') == 'video'), None)
    audio = next((s for s in streams if s.get('codec_type') == 'audio'), None)
    facts = {'has_video': video is not None, 'has_audio': audio is not None}
    try:
        facts['duration_s'] = round(float(info.get('format', {}).get('duration')), 2)
    except (TypeError, ValueError):
        facts['duration_s'] = None
    if video:
        facts['width'] = video.get('width')
        facts['height'] = video.get('height')
    return facts


def inventory(paths):
    items = []
    for raw in paths:
        path = Path(raw)
        files = sorted(p for p in path.rglob('*') if p.is_file()) if path.is_dir() else [path]
        for file in files:
            if not file.exists():
                items.append({'path': str(file), 'kind': 'missing', 'note': '文件不存在'})
                continue
            ext = file.suffix.lower()
            if ext in TEXT_EXT:
                item = {'path': str(file), 'kind': 'text', 'bytes': file.stat().st_size}
            elif ext in MEDIA_EXT:
                item = {'path': str(file), 'kind': 'image' if ext in {'.jpg', '.jpeg', '.png', '.webp', '.heic'} else 'media'}
                facts = ffprobe_facts(file)
                if facts:
                    item.update(facts)
                    if facts.get('has_audio') and facts.get('has_video'):
                        item['kind'] = 'video'
                    elif facts.get('has_audio'):
                        item['kind'] = 'audio'
                    elif facts.get('has_video'):
                        item['kind'] = 'video-silent'
            else:
                continue
            item['summary'] = ''  # 总控看完后填一句话内容
            items.append(item)
    return items


# ---------------------------------------------------------------- 决策书

def resolve_inherited(brand, series_item):
    """栏目继承品牌：同名字段栏目覆盖，platforms 为空时用品牌的。"""
    merged = {'brand': brand, 'series': series_item or {}}
    if series_item and not filled(series_item.get('platforms')):
        merged['series'] = dict(series_item, platforms=brand.get('platforms', []))
    return merged


def blank_grids(brand, series_item, mode):
    g = {k: {'status': 'proposed'} for k in GRIDS}
    g['0'].update({'series': series_item.get('key') if series_item else None,
                   'series_confidence': 'high' if series_item else 'none',
                   'series_action': 'reuse' if series_item else 'new'})
    g['1'].update({'inputs': [], 'gaps': []})
    spine = (series_item or {}).get('spine', {})
    g['2'].update({'spine': {'kind': spine.get('kind', ''), 'source': '', 'reason': ''}})
    g['3'].update({'promise': ''})
    g['4'].update({'storyline': []})
    dur = (series_item or {}).get('duration', {})
    g['5'].update({'must_keep': [], 'cut_candidates': [], 'opener': '', 'closer': '',
                   'target_duration': dur.get('target_s')})
    style = (series_item or {}).get('style', {})
    g['6'].update({'style_options': [], 'style_choice': style.get('main', '')})
    g['7'].update({'visual_ratio': (series_item or {}).get('visual_ratio'), 'strong_motion_slots': [],
                   'evidence_segments': [], 'rhythm': ''})
    voice = brand.get('voice', {})
    sound = (series_item or {}).get('sound', {})
    g['8'].update({'narration': spine.get('narration') or voice.get('kind', ''), 'music_direction': sound.get('music', ''),
                   'sfx_level': sound.get('sfx', ''), 'live_sound': sound.get('live_sound', False)})
    g['9'].update({'paid_items': [], 'render_estimate_min': None,
                   'freedom': (series_item or {}).get('freedom', 'L1'), 'mode': mode})
    return g


def edit_paths(edit):
    edit = Path(edit)
    return edit / 'director.json', edit / '创作决策书.md', edit / 'project.md'


def cmd_propose(args):
    json_file, _, _ = edit_paths(args.edit)
    if json_file.exists() and not args.force:
        raise SystemExit(f'已有决策书：{json_file}（改内容用 --from，重来加 --force）')
    brand, all_series = read_channel(args.channel)
    series_item = None
    if args.series:
        series_item = all_series.get(slug(args.series))
        if series_item is None:
            raise SystemExit(f'栏目不存在：{args.series}。可用：{", ".join(all_series) or "(无)"}')
    elif len(all_series) == 1 and not args.no_default_series:
        series_item = next(iter(all_series.values()))
    mode = args.mode or ('full-auto' if args.first_time else 'semi')
    doc = {
        'schema_version': SCHEMA_VERSION,
        'name': '创作决策书',
        'version': 1,
        'created': now(),
        'confirmed_at': None,
        'channel_path': str(Path(args.channel).resolve()),
        'series': series_item.get('key') if series_item else None,
        'mode': mode,
        'grids': blank_grids(brand, series_item, mode),
        'reasons': [],
    }
    if args.inputs:
        doc['grids']['1']['inputs'] = inventory(args.inputs)
    if args.from_json:
        doc = apply_draft(doc, load(args.from_json))
    dump(json_file, doc)
    md = write_md(doc, args.edit, brand, series_item)
    print(f'决策书草稿已写：{json_file}')
    print(f'渲染：{md}')
    print('下一步：总控把编剧页与导演页的判断写成只含要改字段的 JSON，director.py update --from <内容.json>，再 confirm / merge')


def apply_draft(doc, draft):
    """把总控写的内容合进决策书：grids 按格深合并，顶层 mode/series/reasons 直接覆盖。"""
    for key in ('mode', 'series', 'reasons'):
        if key in draft:
            doc[key] = draft[key]
    for gid, content in (draft.get('grids') or {}).items():
        gid = str(gid)
        if gid not in GRIDS:
            raise SystemExit(f'没有第 {gid} 格')
        doc['grids'][gid] = deep_merge(doc['grids'][gid], content)
    if 'mode' in draft:
        doc['grids']['9']['mode'] = draft['mode']
    return doc


def cmd_update(args):
    json_file, _, _ = edit_paths(args.edit)
    doc = load(json_file)
    doc = apply_draft(doc, load(args.from_json))
    doc['version'] = int(doc.get('version', 1)) + 1
    dump(json_file, doc)
    brand, series_item = channel_for(doc)
    print(f'决策书已更新到 v{doc["version"]}：{json_file}')
    print(f'渲染：{write_md(doc, args.edit, brand, series_item)}')


def channel_for(doc):
    brand, all_series = read_channel(doc['channel_path'])
    return brand, all_series.get(doc.get('series') or '')


def fmt(value, indent=0):
    pad = '  ' * indent
    if value is None or value == '' or value == []:
        return pad + '（待填）'
    if isinstance(value, bool):
        return pad + ('是' if value else '否')
    if isinstance(value, (int, float, str)):
        return pad + str(value)
    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, dict):
                head = item.get('id') or item.get('path') or item.get('key') or item.get('item') or ''
                rest = {k: v for k, v in item.items() if k not in ('id', 'path', 'key', 'item', 'status')}
                desc = '，'.join(f'{k}: {fmt(v).strip()}' for k, v in rest.items() if filled(v))
                lines.append(f'{pad}- {head}{"：" if head and desc else ""}{desc}')
            else:
                lines.append(f'{pad}- {fmt(item).strip()}')
        return '\n'.join(lines)
    if isinstance(value, dict):
        return '\n'.join(f'{pad}- {k}: {fmt(v).strip()}' for k, v in value.items())
    return pad + str(value)


STATUS_TEXT = {'proposed': '建议', 'confirmed': '已确认', 'edited': '已改'}


def render(doc, brand=None, series_item=None):
    lines = [f'# {doc.get("name", "创作决策书")} v{doc.get("version", 1)}', '']
    mode = doc.get('mode', 'semi')
    lines.append(f'> **当前模式** {MODE_TEXT.get(mode, mode)}')
    if brand is not None:
        lines.append(f'> 频道：{brand.get("name") or "(未命名)"}' + (f' · 栏目：{series_item.get("title")}（{series_item.get("key")}）' if series_item else ' · 栏目：未归属'))
    lines.append(f'> 生成 {doc.get("created", "")}' + (f' · 确认 {doc["confirmed_at"]}' if doc.get('confirmed_at') else ' · 未确认'))
    lines.append('')
    current_page = None
    for gid, (page, title, required, optional) in GRIDS.items():
        grid = doc['grids'].get(gid, {})
        if page != current_page:
            lines += [f'## {page}', '']
            current_page = page
        lines.append(f'### {gid}. {title}  ·  {STATUS_TEXT.get(grid.get("status"), grid.get("status"))}')
        lines.append('')
        for field in required + optional:
            if field == 'status':
                continue
            value = grid.get(field)
            mark = '' if field in optional or filled(value) else ' **（必填）**'
            rendered = fmt(value, 1)
            if '\n' in rendered or rendered.lstrip().startswith('-'):
                lines.append(f'- **{field}**{mark}')
                lines.append(rendered)
            else:
                lines.append(f'- **{field}**{mark}：{rendered.strip()}')
        lines.append('')
    if doc.get('reasons'):
        lines += ['## 理由记录', ''] + [f'- {r}' for r in doc['reasons']] + ['']
    lines.append('> 唯一事实源是 director.json；本文件由 director.py render 生成，改内容请改 JSON 再渲染。')
    return lines


def write_md(doc, edit, brand=None, series_item=None):
    _, md_file, _ = edit_paths(edit)
    md_file.write_text('\n'.join(render(doc, brand, series_item)) + '\n', encoding='utf-8')
    return md_file


def cmd_render(args):
    json_file, _, _ = edit_paths(args.edit)
    doc = load(json_file)
    brand, series_item = channel_for(doc)
    print(f'渲染：{write_md(doc, args.edit, brand, series_item)}')


def validate(doc, ready=False):
    errors = []
    if doc.get('schema_version') != SCHEMA_VERSION:
        errors.append('schema_version 不对')
    if doc.get('mode') not in MODES:
        errors.append(f'mode 必须是 {MODES}')
    grids = doc.get('grids', {})
    for gid, (page, title, required, _) in GRIDS.items():
        grid = grids.get(gid)
        if grid is None:
            errors.append(f'缺第 {gid} 格（{title}）')
            continue
        if grid.get('status') not in STATUSES:
            errors.append(f'第 {gid} 格 status 必须是 {STATUSES}')
        if ready:
            for field in required:
                if not filled(grid.get(field)):
                    errors.append(f'第 {gid} 格（{title}）缺 {field}')
            if grid.get('status') == 'proposed':
                errors.append(f'第 {gid} 格（{title}）还没确认')
    g0 = grids.get('0', {})
    if g0.get('series_action') not in SERIES_ACTIONS:
        errors.append(f'第 0 格 series_action 必须是 {SERIES_ACTIONS}')
    spine = (grids.get('2') or {}).get('spine') or {}
    if ready and spine.get('kind') not in SPINES:
        errors.append(f'第 2 格 spine.kind 必须是 {SPINES}')
    g9 = grids.get('9', {})
    if g9.get('freedom') not in FREEDOM:
        errors.append(f'第 9 格 freedom 必须是 {FREEDOM}')
    if g9.get('mode') != doc.get('mode'):
        errors.append('第 9 格 mode 与顶层 mode 不一致')
    if ready:
        for seg in (grids.get('4') or {}).get('storyline') or []:
            if not filled(seg.get('id')) or not filled(seg.get('goal')):
                errors.append(f'故事线每段都要 id 和 goal：{seg}')
    return errors


def cmd_check(args):
    json_file, _, _ = edit_paths(args.edit)
    errors = validate(load(json_file), args.ready)
    for err in errors:
        print('✗ ' + err)
    if errors:
        raise SystemExit(1)
    print('✓ 决策书结构正确' + ('，可以合并' if args.ready else ''))


def cmd_confirm(args):
    json_file, _, _ = edit_paths(args.edit)
    doc = load(json_file)
    targets = list(GRIDS) if args.all else [g.strip() for g in (args.grids or '').split(',') if g.strip()]
    if not targets:
        raise SystemExit('给 --all 或 --grids 0,3,6')
    for gid in targets:
        if gid not in GRIDS:
            raise SystemExit(f'没有第 {gid} 格')
        doc['grids'][gid]['status'] = 'edited' if args.edited else 'confirmed'
    if args.mode:
        doc['mode'] = args.mode
        doc['grids']['9']['mode'] = args.mode
    if args.series_action:
        doc['grids']['0']['series_action'] = args.series_action
    if all(g.get('status') != 'proposed' for g in doc['grids'].values()):
        doc['confirmed_at'] = now()
    dump(json_file, doc)
    brand, series_item = channel_for(doc)
    write_md(doc, args.edit, brand, series_item)
    print(f'已确认第 {", ".join(targets)} 格' + ('；整份决策书已确认' if doc.get('confirmed_at') else ''))


# ---------------------------------------------------------------- 合并到 project.md

LAYER_TEXT = {'film': '本片', 'series': '栏目', 'brand': '品牌', 'none': '待定'}


def resolve_items(doc, brand, series_item):
    layers = resolve_inherited(brand, series_item)
    rows = []
    for label, inherited_path, film_path in MERGE_ITEMS:
        inherited, inherited_layer = None, 'none'
        for option in (inherited_path or '').split('|'):
            candidate = get_path(layers, option) if option else None
            if filled(candidate):
                inherited, inherited_layer = candidate, option.split('.')[0]
                break
        value, layer, status = inherited, inherited_layer, ''
        if film_path:
            gid, _, field = film_path.partition('.')
            grid = doc['grids'].get(gid, {})
            candidate = get_path(grid, field)
            if filled(candidate):
                status = STATUS_TEXT.get(grid.get('status'), '')
                # 和继承值一样的，仍算继承，只带上本片的确认状态
                value, layer = candidate, ('film' if candidate != inherited else inherited_layer)
        rows.append((label, value, layer, status))
    return rows


def one_line(value):
    if isinstance(value, dict):
        return '；'.join(f'{k} {one_line(v)}' for k, v in value.items() if filled(v)) or '待定'
    if isinstance(value, list):
        return '、'.join(one_line(v) for v in value) or '待定'
    if isinstance(value, bool):
        return '是' if value else '否'
    if value is None or value == '':
        return '待定'
    return str(value).replace('\n', ' ').replace('|', '/')


def merged_section(doc, brand, series_item):
    lines = [BEGIN, '',
             f'当前模式 {MODE_TEXT.get(doc.get("mode"), doc.get("mode"))}', '',
             f'决策书：`director.json` v{doc.get("version", 1)}' + ('（已确认 ' + doc['confirmed_at'] + '）' if doc.get('confirmed_at') else '（未全部确认）'),
             '', '| 项 | 值 | 来自 | 状态 |', '|---|---|---|---|']
    for label, value, layer, status in resolve_items(doc, brand, series_item):
        lines.append(f'| {label} | {one_line(value)} | {LAYER_TEXT[layer]} | {status or ("继承" if layer in ("series", "brand") else "")} |')
    # 本片格里是继承值时也写明，免得读者以为是本期特意定的
    g4 = doc['grids'].get('4', {}).get('storyline') or []
    if g4:
        lines += ['', '故事线：'] + [f'- {seg.get("id", "")} {seg.get("beat", "")}：{seg.get("goal", "")}' for seg in g4]
    g1 = doc['grids'].get('1', {}).get('gaps') or []
    if g1:
        lines += ['', '缺口：'] + [f'- {one_line(g)}' for g in g1]
    lines += ['', END]
    return '\n'.join(lines)


def cmd_merge(args):
    json_file, _, project_file = edit_paths(args.edit)
    doc = load(json_file)
    errors = validate(doc, ready=not args.draft)
    if errors:
        for err in errors:
            print('✗ ' + err)
        raise SystemExit('决策书还不能合并（草稿先看一眼可加 --draft）')
    brand, series_item = channel_for(doc)
    section = merged_section(doc, brand, series_item)
    project_file = Path(args.project) if args.project else project_file
    heading = '## 制作定位'
    if project_file.exists():
        text = project_file.read_text(encoding='utf-8')
        if BEGIN in text and END in text:
            text = text[:text.index(BEGIN)] + section + text[text.index(END) + len(END):]
        elif heading in text:
            idx = text.index(heading) + len(heading)
            text = text[:idx] + '\n\n' + section + '\n' + text[idx:]
        else:
            text = text.rstrip('\n') + f'\n\n{heading}\n\n{section}\n'
    else:
        text = f'# {Path(args.edit).resolve().parent.name}\n\n{heading}\n\n{section}\n'
    project_file.write_text(text, encoding='utf-8')
    print(f'制作定位已写入：{project_file}')


# ---------------------------------------------------------------- CLI

def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('init', help='建频道档案（品牌层）')
    p.add_argument('--workspace', required=True)
    p.add_argument('--name')
    p.add_argument('--platform', action='append')
    p.add_argument('--from', dest='from_json', help='答案 JSON，按品牌层字段')
    p.add_argument('--force', action='store_true')
    p.set_defaults(func=cmd_init)

    p = sub.add_parser('series', help='栏目层')
    s = p.add_subparsers(dest='series_cmd', required=True)
    a = s.add_parser('add')
    a.add_argument('--channel', required=True)
    a.add_argument('--key', required=True)
    a.add_argument('--title')
    a.add_argument('--spine', choices=SPINES)
    a.add_argument('--style', help='主风格 key')
    a.add_argument('--copy-from', help='复制已有栏目再改')
    a.add_argument('--from', dest='from_json')
    a.add_argument('--force', action='store_true')
    ls = s.add_parser('list')
    ls.add_argument('--channel', required=True)
    p.set_defaults(func=cmd_series)

    p = sub.add_parser('propose', help='生成决策书草稿（继承档案 + 清点素材）')
    p.add_argument('--edit', required=True)
    p.add_argument('--channel', required=True)
    p.add_argument('--series')
    p.add_argument('--no-default-series', action='store_true', help='只有一个栏目时也不自动归属')
    p.add_argument('--inputs', nargs='*', help='素材文件或目录')
    p.add_argument('--mode', choices=MODES)
    p.add_argument('--first-time', action='store_true', help='新手首次：默认全托')
    p.add_argument('--from', dest='from_json', help='总控写好的内容，按 grids 合并')
    p.add_argument('--force', action='store_true')
    p.set_defaults(func=cmd_propose)

    p = sub.add_parser('update', help='把总控写的内容合进决策书并重渲')
    p.add_argument('--edit', required=True)
    p.add_argument('--from', dest='from_json', required=True)
    p.set_defaults(func=cmd_update)

    p = sub.add_parser('render', help='JSON → 创作决策书.md')
    p.add_argument('--edit', required=True)
    p.set_defaults(func=cmd_render)

    p = sub.add_parser('check', help='结构校验；--ready 要求全部确认且必填齐')
    p.add_argument('--edit', required=True)
    p.add_argument('--ready', action='store_true')
    p.set_defaults(func=cmd_check)

    p = sub.add_parser('confirm', help='记录用户确认')
    p.add_argument('--edit', required=True)
    p.add_argument('--all', action='store_true')
    p.add_argument('--grids', help='逗号分隔的格号，如 0,4,6')
    p.add_argument('--edited', action='store_true', help='标为用户改过而不是原样确认')
    p.add_argument('--mode', choices=MODES)
    p.add_argument('--series-action', choices=SERIES_ACTIONS)
    p.set_defaults(func=cmd_confirm)

    p = sub.add_parser('merge', help='三层合并，写 project.md 的制作定位')
    p.add_argument('--edit', required=True)
    p.add_argument('--project', help='默认 <edit>/project.md')
    p.add_argument('--draft', action='store_true', help='未确认也先写一版草稿')
    p.set_defaults(func=cmd_merge)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
