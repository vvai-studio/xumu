#!/usr/bin/env python3
"""风格规范与合规检查。

  sync-catalog   从 references/style-catalog.md 生成或补齐 library/styles/<key>/style.json（已有的不覆盖）
  list / show    看有哪些规范、某条写了什么
  set            改规范里的字段（例如补色板）：set whiteboard-world spec.palette='["#ffffff","#2b2b2b"]'
  check          按决策书的自由度与主风格检查 visual-plan.json；可选对渲染静帧做色板比对；报告写进 verify/
  dims           学风格七项（字幕、画中画、出镜人、声音、开头结尾、图表、重复与变化）填了哪些
  learn          参考片 → 特征与关键帧；--deep 出深度测量包（转写、切点、4 fps 长图、统计），见 references/style-learn.md
  archive        把拆解、区分说明收进测量包，style.json 写 learned.breakdown
  strip          测量包里某几个时刻前后的 30 fps 帧条，逐帧量动画；--key 存关键帧

规范是"锁住什么"的清单：时序与可读性、风格标志动作、禁用项锁死；色板、字体、插画这些放开给频道档案。
分数之外的判断（像不像这种风格）仍靠看帧。
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

SKILL = Path(__file__).resolve().parent.parent
CATALOG = SKILL / 'references' / 'style-catalog.md'
STYLES = SKILL / 'library' / 'styles'
TEMPLATES = SKILL / 'assets' / 'templates'
STRENGTH = {'克制': 0, '中': 1, '强': 2}
FREEDOM = ('L0', 'L1', 'L2', 'L3')
CUSTOM_SHARE_L2 = 0.2
# 大类 → 默认动作档位上限（规范里可改）
FAMILY_STRENGTH = {'A': '中', 'B': '中', 'C': '中', 'D': '强', 'E': '中', 'F': '强', 'G': '强', 'H': '中', 'I': '强', 'J': '中', 'K': '中',
                   'L': '克制', 'M': '克制', 'N': '中', 'O': '中'}


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def dump(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


# ---------------------------------------------------------------- 目录 → 规范

def parse_catalog(text):
    """每一行 `| `key` 名 **标签** | 观感 | 标志动作 | 适合内容 | 实现 |` → dict；组合方式只有两列。"""
    family, rows = '', []
    for line in text.splitlines():
        m = re.match(r'^## ([A-Z])\. (.+)$', line.strip())
        if m:
            family = f'{m.group(1)}. {m.group(2)}'
            continue
        if not line.startswith('| `'):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        head = cells[0]
        key = re.search(r'`([^`]+)`', head).group(1)
        tags = re.findall(r'\*\*(.+?)\*\*', head)
        name = re.sub(r'`[^`]+`', '', head)
        name = re.sub(r'\*\*.+?\*\*', '', name)
        name = re.sub(r'（\[.*?\]\(.*?\)）|\(\[.*?\]\(.*?\)\)', '', name).strip(' ·')
        row = {'key': key, 'name': name, 'family': family, 'tags': [t.strip(' ·') for t in tags]}
        if len(cells) >= 5:
            row.update({'kind': 'style', 'look': cells[1], 'signature': cells[2], 'fits': cells[3], 'implementation': cells[4]})
        else:
            row.update({'kind': 'combo', 'look': '', 'signature': '', 'fits': '', 'implementation': cells[1] if len(cells) > 1 else ''})
        rows.append(row)
    return rows


def spec_from_row(row):
    impl = row.get('implementation', '')
    reference = re.findall(r'(?:mg15|opus):[\w-]+', impl)
    components = re.findall(r'(?:gn|hf|gn-recipe):[\w-]+', impl)
    template = TEMPLATES / row['key']
    letter = row['family'][:1]
    moves = [s.strip() for s in re.split(r'[；;，,]', row.get('signature', '')) if s.strip()]
    return {
        'schema_version': 1,
        'key': row['key'], 'name': row['name'], 'family': row['family'], 'kind': row['kind'],
        'look': row.get('look', ''), 'signature': row.get('signature', ''), 'fits': row.get('fits', ''),
        'implementation': impl, 'tags': row['tags'],
        'template': str(template.relative_to(SKILL)).replace('\\', '/') if template.is_dir() else None,
        'reference': reference[0] if reference else None,
        'needs_assets': '需素材' in row['tags'] or '需素材' in impl,
        'components': components,
        'spec': {
            'palette': [],
            'fonts': {'title': '', 'body': '', 'handwriting': ''},
            'strength_max': FAMILY_STRENGTH.get(letter, '中'),
            'max_chars_per_s': 4.0,
            'min_dwell_s': 1.2,
            'signature_moves': moves,
            'forbidden': [],
            'notes': '',
        },
        'gallery': {'frame': '', 'sample': '', 'frame_kind': ''},
        'verified_in': [],
    }


REAL_MATERIAL = ('real_screenshot', 'real_footage', 'screen_recording', 'user')


def is_hand_written(spec):
    return str(spec.get('family', '')).startswith('X.') or bool(spec.get('spec', {}).get('signature_moves_custom'))


def content_needs_assets(spec):
    """content.material_mix 里任何一类真实素材的上限 > 0，就是需要素材的风格。"""
    mix = (spec.get('content') or {}).get('material_mix') or {}
    for kind in REAL_MATERIAL:
        v = mix.get(kind)
        top = v[-1] if isinstance(v, (list, tuple)) and v else v
        if isinstance(top, (int, float)) and top > 0:
            return True
    return False


def cmd_sync(args):
    catalog = Path(args.catalog) if args.catalog else CATALOG
    out = Path(args.out) if args.out else STYLES
    rows = parse_catalog(catalog.read_text(encoding='utf-8'))
    created, updated, kept = [], [], []
    for row in rows:
        file = out / row['key'] / 'style.json'
        fresh = spec_from_row(row)
        if file.exists() and not args.force:
            current = load(file)
            changed = False
            # 目录文字变了就跟着更新描述性字段；spec / content / gallery / verified_in 是人填的，不动。
            # 用户新增的风格（X. 大类）和标了 signature_moves_custom 的，描述和标志动作是手写的，目录只有缩写，不覆盖
            hand = is_hand_written(current)
            fresh['needs_assets'] = fresh['needs_assets'] or content_needs_assets(current)
            fields = ('name', 'family', 'template', 'needs_assets') if hand else \
                ('name', 'family', 'look', 'signature', 'fits', 'implementation', 'tags', 'template', 'reference', 'needs_assets', 'components')
            for field in fields:
                if current.get(field) != fresh[field]:
                    current[field] = fresh[field]
                    changed = True
            # 标志动作从目录拆出来，也跟着目录走；想自己写就加 spec.signature_moves_custom=true
            if not hand and current.get('spec', {}).get('signature_moves') != fresh['spec']['signature_moves']:
                current.setdefault('spec', {})['signature_moves'] = fresh['spec']['signature_moves']
                changed = True
            if changed:
                dump(file, current)
                updated.append(row['key'])
            else:
                kept.append(row['key'])
        else:
            dump(file, fresh)
            created.append(row['key'])
    print(f'{len(rows)} 条：新建 {len(created)}，更新描述 {len(updated)}，不变 {len(kept)}；目录 {out}')
    if created:
        print('新建：' + ' '.join(created))


def all_specs(root=None):
    root = Path(root) if root else STYLES
    return {p.parent.name: load(p) for p in sorted(root.glob('*/style.json'))}


def cmd_list(args):
    specs = all_specs(args.root)
    for key, s in specs.items():
        marks = []
        if s.get('template'):
            marks.append('模板')
        if s.get('reference'):
            marks.append('参考片')
        if s['spec'].get('palette'):
            marks.append('色板')
        if s.get('gallery', {}).get('frame'):
            marks.append('代表帧')
        print(f'{key:<22} {s["family"][:1]} {s["name"]:<14} {"、".join(marks)}')
    print(f'{len(specs)} 条')


def cmd_show(args):
    s = all_specs(args.root).get(args.key)
    if not s:
        raise SystemExit(f'没有这条规范：{args.key}')
    print(json.dumps(s, ensure_ascii=False, indent=2))


# 学风格第 3 步第 13 项：做出来像不像参考片，多半差在这七项（见 references/style-learn.md）
LEARN_DIMS = (
    ('字幕与大字强调', ('spec', 'captions')),
    ('画中画与 B-roll 的框', ('spec', 'broll')),
    ('出镜人物', ('spec', 'presenter')),
    ('声音', ('spec', 'sound')),
    ('开头与结尾', ('content', 'warmup'), ('content', 'ending')),
    ('图标、贴纸与图表', ('spec', 'graphics')),
    ('重复与变化', ('spec', 'variation')),
)


def learn_dims(spec):
    """七项各填没填：[(名称, 字段, 状态)]，状态 已填 / 空 / 有不确定。
    spec.presenter 写 null 表示没人出镜，也算填了；字段里有非空的 uncertain 记"有不确定"。"""
    out = []
    for name, *paths in LEARN_DIMS:
        values, present = [], True
        for a, b in paths:
            block = spec.get(a) or {}
            if b not in block:
                present = False
                continue
            values.append(block[b])
        fields = ' + '.join(f'{a}.{b}' for a, b in paths)
        if not present or any(v in ('', [], {}) for v in values):
            status = '空'
        elif any(isinstance(v, dict) and v.get('uncertain') for v in values):
            status = '有不确定'
        else:
            status = '已填'
        out.append((name, fields, status))
    return out


def cmd_dims(args):
    s = all_specs(args.root).get(args.key)
    if not s:
        raise SystemExit(f'没有这条规范：{args.key}')
    rows = learn_dims(s)
    for name, fields, status in rows:
        print(f'{status:<4}  {name}（{fields}）')
    empty = [r[0] for r in rows if r[2] == '空']
    print(f'七项：已填 {sum(r[2] != "空" for r in rows)}，空 {len(empty)}' + (f'（{"、".join(empty)}）' if empty else ''))
    if args.strict and empty:
        raise SystemExit(1)


def parse_value(text):
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text


def cmd_set(args):
    root = Path(args.root) if args.root else STYLES
    file = root / args.key / 'style.json'
    if not file.exists():
        raise SystemExit(f'没有这条规范：{file}')
    s = load(file)
    for item in args.set:
        path, sep, value = item.partition('=')
        if not sep:
            raise SystemExit(f'--set 要写成 字段=值：{item}')
        cur = s
        parts = path.strip().split('.')
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        cur[parts[-1]] = parse_value(value.strip())
    dump(file, s)
    print(f'{args.key} 已改：{", ".join(i.split("=")[0] for i in args.set)}')


# ---------------------------------------------------------------- 检查

def have_numpy():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


def hex_rgb(value):
    v = value.lstrip('#')
    if len(v) == 3:
        v = ''.join(c * 2 for c in v)
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def frame_palette_share(image, palette, tolerance=60.0):
    """静帧里离色板任一色不超过 tolerance（RGB 欧氏距离）的像素比例；近白近黑算中性不计。"""
    import numpy as np
    out = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(image), '-vf', 'scale=64:36', '-f', 'rawvideo',
                          '-pix_fmt', 'rgb24', '-'], capture_output=True, timeout=60)
    raw = np.frombuffer(out.stdout, dtype=np.uint8)
    if raw.size < 3:
        return None
    px = raw[:raw.size // 3 * 3].reshape(-1, 3).astype(np.float32)
    luma = px.mean(axis=1)
    neutral = (luma > 235) | (luma < 20)
    colored = px[~neutral]
    if colored.shape[0] == 0:
        return 1.0
    pal = np.array([hex_rgb(c) for c in palette], dtype=np.float32)
    d = np.sqrt(((colored[:, None, :] - pal[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
    return round(float((d <= tolerance).mean()), 3)


def shot_is_custom(shot, specs):
    """没有模板也没有参考片源码的 mg、3D、外部生成，都算定制。"""
    route = shot.get('route')
    if route == 'external':
        return True
    if route in ('mg', 'illustration', 'three'):
        spec = specs.get(shot.get('style', ''))
        return not (spec and (spec.get('template') or spec.get('reference')))
    return False


def word_list(value):
    """栏目 avoid / 品牌 forbidden 应是列表；被存成一整串文字（如 "[平面浮窗,模板转场]"）时按逗号、顿号拆开，
    不能 list() 成单个汉字，否则镜头说明里任何含这些字的正常中文都会误报禁用项。"""
    if not value:
        return []
    if isinstance(value, str):
        parts = re.split(r'[,，、;；\s]+', value)
        junk = ' []"\''
        return [w.strip(junk) for w in parts if w.strip(junk)]
    return [str(w) for w in value if w]


def style_rules(doc, assist=None, forbidden=()):
    """检查和合成前复核共用。命令行补充的词保留，栏目与品牌每次从当前档案取。"""
    words = list(forbidden)
    if doc.get('channel_path') or doc.get('overrides'):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import director
        brand, series = director.channel_for(doc) if doc.get('channel_path') else ({}, {})
        layers = director.resolve_inherited(brand, series, doc.get('overrides'))
        style = layers['series'].get('style') or {}
        assist = assist or style.get('assist')
        words += word_list(style.get('avoid')) + word_list(layers['brand'].get('forbidden'))
    return assist, [w for w in dict.fromkeys(words) if w]


def check_specs(plan, main_style, assist_style, root=None):
    """只读本次用到的规范，用同一份内容做检查和计算哈希。"""
    keys = {main_style, assist_style}
    keys.update(s.get('style') for s in plan.get('shots', []))
    specs, hashes = {}, {}
    for path in (Path(root) if root else STYLES).glob('*/style.json'):
        key = path.parent.name
        if key in keys:
            raw = path.read_bytes()
            try:
                specs[key] = json.loads(raw)
            except ValueError as exc:
                raise ValueError(f'{path}: {exc}') from exc
            hashes[key] = hashlib.sha256(raw).hexdigest()
    return specs, hashes


def style_fingerprint(plan, freedom, main_style, assist_style=None, forbidden=(), *, root=None, hashes=None, fps=None):
    """只取风格检查的输入。stamp 写入的 asset.render_key 和 asset.timeline_revision 不影响合规结果。"""
    fields = ('id', 'route', 'style', 'engine', 'role', 'purpose', 'quote', 'screen_text', 'duration_frames',
              'props', 'motion')
    shots = [{k: s[k] for k in fields if k in s} for s in plan.get('shots', [])]
    if hashes is None:
        _, hashes = check_specs(plan, main_style, assist_style, root)
    inputs = {'freedom': freedom or 'L1', 'main': main_style or '', 'assist': assist_style or '',
              'forbidden': list(forbidden), 'fps': fps or plan.get('timeline', {}).get('fps', 30),
              'shots': shots, 'style_sha256': hashes}
    blob = json.dumps(inputs, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode('utf-8')).hexdigest()


def check_plan(plan, specs, freedom, main_style, assist_style=None, forbidden=(), fps=None):
    errors, warnings = [], []
    shots = plan.get('shots', [])
    fps = fps or plan.get('timeline', {}).get('fps', 30)
    allowed_styles = {s for s in (main_style, assist_style) if s}
    main_spec = specs.get(main_style or '', {})
    spec = main_spec.get('spec', {})
    if main_style and not main_spec:
        warnings.append(f'主风格 {main_style} 没有规范文件，先 style_tools.py sync-catalog')
    custom = []
    for shot in shots:
        sid = shot.get('id', '?')
        style = shot.get('style')
        route = shot.get('route')
        if style and allowed_styles and style not in allowed_styles and shot.get('role') != 'overlay':
            errors.append(f'{sid}: 风格 {style} 不在主风格 / 辅助风格里（{"、".join(sorted(allowed_styles))}）')
        is_custom = shot_is_custom(shot, specs)
        if is_custom:
            custom.append(sid)
        if freedom == 'L0':
            if route in ('mg', 'illustration') and not (specs.get(style or '', {}).get('template')):
                errors.append(f'{sid}: L0 只能用有模板的风格做 {route}，{style or "(无风格)"} 没有模板')
            elif route in ('three', 'external'):
                errors.append(f'{sid}: L0 不允许 {route}')
        elif freedom == 'L1' and is_custom:
            errors.append(f'{sid}: L1 不允许从零定制（{route}，{style or "(无风格)"} 既无模板也无参考片源码）')
        text = ' '.join(str(shot.get(k, '')) for k in ('purpose', 'screen_text', 'quote')) + ' ' + json.dumps(shot.get('props', {}), ensure_ascii=False)
        for word in forbidden:
            if word and word in text:
                errors.append(f'{sid}: 出现禁用项"{word}"')
        screen = str(shot.get('screen_text') or '')
        chars = len(re.sub(r'\s', '', screen))
        seconds = (shot.get('duration_frames') or 0) / fps
        if chars and seconds > 0:
            rate = chars / seconds
            if rate > spec.get('max_chars_per_s', 4.0):
                warnings.append(f'{sid}: 屏幕文字 {chars} 字在 {seconds:.1f} 秒内，{rate:.1f} 字/秒 超过 {spec.get("max_chars_per_s", 4.0)}')
            if seconds < spec.get('min_dwell_s', 1.2):
                warnings.append(f'{sid}: 带文字的镜头只有 {seconds:.1f} 秒，短于最短停留 {spec.get("min_dwell_s", 1.2)}')
        strength = (shot.get('props') or {}).get('strength') or shot.get('motion')
        if strength in STRENGTH and STRENGTH[strength] > STRENGTH.get(spec.get('strength_max', '强'), 2):
            warnings.append(f'{sid}: 动作档位 {strength} 超过 {main_style} 的上限 {spec.get("strength_max")}')
    if freedom == 'L2' and shots:
        limit = math.ceil(len(shots) * CUSTOM_SHARE_L2)
        if len(custom) > limit:
            errors.append(f'L2 定制镜头 {len(custom)} 个超过两成（{len(shots)} 个镜头最多 {limit}）：{", ".join(custom)}')
    return errors, warnings, custom


def cmd_check(args):
    edit = Path(args.edit) if args.edit else None
    doc = {}
    if edit and (edit / 'director.json').exists():
        doc = load(edit / 'director.json')
    grids = doc.get('grids') or {}
    freedom = args.freedom or (grids.get('9') or {}).get('freedom') or 'L1'
    main_style = args.style or (grids.get('6') or {}).get('style_choice')
    if freedom not in FREEDOM:
        raise SystemExit(f'自由度必须是 {FREEDOM}')
    plan_path = Path(args.plan) if args.plan else (edit / 'visual-plan.json' if edit else None)
    if not plan_path or not plan_path.exists():
        raise SystemExit('给 --plan，或 --edit 下要有 visual-plan.json')
    plan = load(plan_path)
    assist, forbidden = style_rules(doc, args.assist, args.forbid or [])
    specs, hashes = check_specs(plan, main_style, assist, args.root)
    errors, warnings, custom = check_plan(plan, specs, freedom, main_style, assist, forbidden)
    frames = []
    palette = specs.get(main_style or '', {}).get('spec', {}).get('palette') or []
    if args.frames:
        if not palette:
            warnings.append(f'{main_style} 的规范还没填色板，跳过静帧比对')
        elif not shutil.which('ffmpeg'):
            warnings.append('没有 ffmpeg，跳过静帧比对')
        elif not have_numpy():
            warnings.append('没有 numpy，跳过静帧比对（setup_env.py 会装）')
        else:
            for img in sorted(Path(args.frames).rglob('*')):
                if img.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp'):
                    continue
                share = frame_palette_share(img, palette)
                frames.append({'frame': str(img), 'palette_share': share})
                if share is not None and share < args.palette_min:
                    warnings.append(f'{img.name}: 只有 {share:.0%} 的有色像素在色板附近（下限 {args.palette_min:.0%}）')
    report = {'freedom': freedom, 'main_style': main_style, 'assist_style': assist, 'forbidden': forbidden,
              'cli_assist': args.assist, 'cli_forbidden': args.forbid or [],
              'styles_root': str(Path(args.root).resolve()) if args.root else None,
              'shots': len(plan.get('shots', [])), 'custom_shots': custom,
              'errors': errors, 'warnings': warnings, 'frames': frames, 'ok': not errors and not (args.strict and warnings),
              'fingerprint': style_fingerprint(plan, freedom, main_style, assist, forbidden, hashes=hashes)}
    waiver = (args.waive or '').strip()
    if waiver:
        report['waiver'] = waiver
    if edit:
        verify = edit / 'verify'
        verify.mkdir(exist_ok=True)
        dump(verify / 'style-check.json', report)
        lines = [f'# 风格合规检查', '', f'自由度 {freedom} · 主风格 {main_style or "(未定)"}' + (f' · 辅助 {assist}' if assist else ''),
                 f'镜头 {report["shots"]} 个，定制 {len(custom)} 个' + (f'：{", ".join(custom)}' if custom else ''), '']
        lines += ['## 不通过', ''] + ([f'- {e}' for e in errors] or ['- 无']) + ['', '## 提醒', ''] + ([f'- {w}' for w in warnings] or ['- 无']) + ['']
        if frames:
            lines += ['## 静帧色板', ''] + [f'- {Path(f["frame"]).name}: {f["palette_share"]}' for f in frames] + ['']
        (verify / 'style-check.md').write_text('\n'.join(lines), encoding='utf-8')
    for e in errors:
        print('✗ ' + e)
    for w in warnings:
        print('! ' + w)
    print(f'自由度 {freedom}，主风格 {main_style or "(未定)"}，{report["shots"]} 个镜头，定制 {len(custom)} 个' + ('，通过' if report['ok'] else '，不通过'))
    if not report['ok'] and waiver:
        print(f'不通过的项已记下理由，preflight 会放行：{waiver}')
    elif not report['ok']:
        raise SystemExit(1)


# ---------------------------------------------------------------- 参考片库：媒体目录

def media_root(explicit=None):
    """代表帧、样片、参考片媒体的根目录：--media > XUMU_LIBRARY_MEDIA > backends.local.json learning.media_root。"""
    if explicit:
        return Path(explicit)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import library_tools
    root = library_tools.media_root()
    if root is None:
        raise SystemExit('没有媒体目录：给 --media，或设 XUMU_LIBRARY_MEDIA / backends.local.json 的 learning.media_root')
    return root


def tokens(text):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import director
    return director.tokens(text)


def frame_path(spec, media=None):
    """gallery.frame 的绝对路径：assets/ 开头的随 Skill 发布（示意帧小图），其余在媒体目录（真帧、参考片）。"""
    frame = (spec.get('gallery') or {}).get('frame') or ''
    if not frame:
        return ''
    if frame.startswith('assets/'):
        return str(SKILL / frame)
    return str(Path(media) / frame) if media else frame


def sample_path(spec, media=None):
    """样片的本机路径：媒体目录里的原片优先，没有就用随包的 720p 样片（gallery.sample_pack，assets/ 开头）；都没有返回空。"""
    g = spec.get('gallery') or {}
    if g.get('sample') and media and (Path(media) / g['sample']).is_file():
        return str(Path(media) / g['sample'])
    if (g.get('sample_pack') or '').startswith('assets/') and (SKILL / g['sample_pack']).is_file():
        return str(SKILL / g['sample_pack'])
    return ''


# ---------------------------------------------------------------- 推荐

def recently_replaced(changelog):
    """频道日志里最近被换掉的风格（style.main：A → B 的 A），推荐时往后排。"""
    path = Path(changelog) if changelog else None
    if not path or not path.exists():
        return set()
    out = set()
    for line in path.read_text(encoding='utf-8').splitlines()[-30:]:
        m = re.search(r'style\.main：([\w-]+) → ([\w-]+)', line)
        if m:
            out.add(m.group(1))
    return out


def recommend(specs, query, tone=None, n=3, avoid=(), replaced=(), media=None):
    """按内容描述与语气给出 n 个拉开差别的风格：不同大类、有图优先。返回带分数与理由的列表。"""
    words = tokens(query)
    tone_level = STRENGTH.get(tone) if tone else None
    ranked = []
    for key, s in specs.items():
        if s.get('kind') == 'combo' or key in avoid:
            continue
        hits = words & tokens(' '.join((s.get('name', ''), s.get('fits', ''), s.get('look', ''))))
        score, why = min(len(hits), 6), []
        if hits:
            why.append('匹配 ' + '、'.join(sorted(hits)[:5]))
        if tone_level is not None:
            smax = STRENGTH.get(s.get('spec', {}).get('strength_max', '中'), 1)
            if smax <= tone_level:
                score += 1
            else:
                score -= 2
                why.append(f'动作上限 {s["spec"].get("strength_max")} 比要的 {tone} 强')
        if s.get('template'):
            score += 2; why.append('有模板')
        elif s.get('reference'):
            score += 1; why.append('有参考片')
        if s.get('gallery', {}).get('frame'):
            score += 1
        if key in replaced:
            score -= 3; why.append('最近刚换掉')
        ranked.append({'key': key, 'name': s.get('name', key), 'family': s.get('family', ''), 'score': score, 'why': why,
                       'frame': frame_path(s, media),
                       'frame_kind': s.get('gallery', {}).get('frame_kind', ''),
                       'sample': sample_path(s, media) or s.get('gallery', {}).get('sample') or s.get('gallery', {}).get('sample_url', '')})
    ranked.sort(key=lambda r: (-r['score'], r['key']))
    picks, families = [], set()
    for r in ranked:
        if r['family'] in families:
            continue
        picks.append(r)
        families.add(r['family'])
        if len(picks) >= n:
            break
    return picks, ranked


def cmd_recommend(args):
    specs = all_specs(args.root)
    query = ' '.join(filter(None, [args.query, args.content, args.platform]))
    avoid, replaced, media = set(args.avoid or []), set(), None
    doc = None
    if args.edit and (Path(args.edit) / 'director.json').exists():
        doc = load(Path(args.edit) / 'director.json')
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import director
            brand, series_item = director.channel_for(doc)
            if series_item:
                query += ' ' + ' '.join((series_item.get('title', ''), series_item.get('description', ''), series_item.get('content_hint', '')))
                avoid |= set(word_list(series_item.get('style', {}).get('avoid')))
            replaced = recently_replaced(Path(doc['channel_path']) / 'changelog.md')
            query += ' ' + (doc['grids']['3'].get('promise') or '')
        except (SystemExit, OSError, KeyError):
            pass
    try:
        media = media_root(args.media)
    except SystemExit:
        media = None
    picks, ranked = recommend(specs, query, args.tone, args.n, avoid, replaced, media)
    if not picks:
        raise SystemExit('没有可推荐的风格；先 sync-catalog')
    for r in picks:
        print(f'{r["score"]:>2}  {r["key"]:<20} {r["name"]}（{r["family"]}）  ' + ('；'.join(r['why']) or '—')
              + (f'\n    代表帧 {r["frame"]}' + (f'（{r["frame_kind"]}）' if r['frame_kind'] else '') if r['frame'] else '\n    代表帧：无，首次使用现场渲染一张效果草稿'))
    if args.json:
        print(json.dumps(picks, ensure_ascii=False, indent=2))
    if args.apply and doc is not None:
        options = [{'key': r['key'], 'frame': r['frame'], 'sample': r['sample'], 'diff': f'{r["name"]}：{r["why"][0] if r["why"] else ""}'} for r in picks]
        doc['grids']['6'].update({'style_options': options, 'status': 'proposed'})
        if not doc['grids']['6'].get('style_choice'):
            doc['grids']['6']['style_choice'] = ''
        doc.setdefault('reasons', []).append('风格方向：按内容与语气推荐 ' + '、'.join(r['key'] for r in picks))
        dump(Path(args.edit) / 'director.json', doc)
        import director
        brand, series_item = director.channel_for(doc)
        director.write_md(doc, args.edit, brand, series_item)
        print('已写入决策书第 6 格（三个方向，待用户点一个）')


# ---------------------------------------------------------------- 学习：参考片 → 特征、关键帧、样片

def dominant_colors(path, n=6, step=32):
    """每秒一帧缩到 64×36（静帧直接缩），按 step 量化后数最多的颜色；返回十六进制列表（含白黑，白底风格要靠它）。"""
    import numpy as np
    still = Path(path).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp')
    out = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-an', '-vf', 'scale=64:36' if still else 'fps=1,scale=64:36',
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, timeout=600)
    raw = np.frombuffer(out.stdout, dtype=np.uint8)
    if raw.size < 3:
        return []
    px = raw[:raw.size // 3 * 3].reshape(-1, 3)
    q = (px // step) * step + step // 2
    keys, counts = np.unique(q, axis=0, return_counts=True)
    order = np.argsort(-counts)
    total = counts.sum()
    colors = []
    for i in order[:n]:
        if counts[i] / total < 0.02:
            break
        r, g, b = (int(v) for v in keys[i])
        colors.append('#%02x%02x%02x' % (min(r, 255), min(g, 255), min(b, 255)))
    return colors


def cmd_learn(args):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import footage
    footage.need('ffmpeg'); footage.need('ffprobe')
    src = Path(args.ref)
    if not src.is_file():
        raise SystemExit(f'参考片不存在：{src}')
    root = Path(args.root) if args.root else STYLES
    key = args.key
    deep = getattr(args, 'deep', False)
    if args.scene is None:
        args.scene = DEEP_SCENE if deep else 0.3
    spec_file = root / key / 'style.json'
    if deep:
        spec = None     # 深度模式只测量：key 可以是暂定名，规范到第 5 步（入库草稿）才写，见 references/style-learn.md
    elif not spec_file.exists():
        if not args.title:
            raise SystemExit(f'{key} 不是目录里的风格；新风格要给 --title，并先在 style-catalog.md 加条目')
        spec = {'schema_version': 1, 'key': key, 'name': args.title, 'family': 'X. 用户新增', 'kind': 'style',
                'look': '', 'signature': '', 'fits': '', 'implementation': '', 'tags': ['用户新增'], 'template': None,
                'reference': None, 'needs_assets': False, 'components': [],
                'spec': {'palette': [], 'fonts': {'title': '', 'body': '', 'handwriting': ''}, 'strength_max': '中',
                         'max_chars_per_s': 4.0, 'min_dwell_s': 1.2, 'signature_moves': [], 'forbidden': [], 'notes': ''},
                'gallery': {'frame': '', 'sample': '', 'frame_kind': ''}, 'verified_in': []}
    else:
        spec = load(spec_file)
    media = media_root(args.media)
    refs_dir = media / 'styles' / key / 'refs'
    refs_dir.mkdir(parents=True, exist_ok=True)
    index_file = media / 'styles' / key / 'refs.json'
    index = load(index_file) if index_file.exists() else {'key': key, 'refs': []}
    n = len(index['refs']) + 1
    out_dir = refs_dir / f'{n:02d}'
    out_dir.mkdir(exist_ok=True)
    info = footage.probe(src) or {}
    duration = info.get('duration') or 0
    cuts = footage.scene_cuts(src, args.scene)
    metrics = footage.frame_metrics(footage.gray_frames(src))
    import numpy as np
    motion = float(np.mean(metrics['motion'][1:])) if len(metrics['motion']) > 1 else 0.0
    luma = float(np.mean(metrics['luma'])) if metrics['luma'] else 0.0
    cuts_per_min = round(len(cuts) / duration * 60, 1) if duration else 0.0
    strength = '强' if cuts_per_min >= 30 or motion >= 8 else '克制' if cuts_per_min <= 8 and motion < 3 else '中'
    palette = dominant_colors(src)
    keyframes = []
    for k in range(args.keyframes):
        t = duration * (k + 0.5) / args.keyframes
        kf = out_dir / f'kf_{k + 1:02d}.jpg'
        footage.run(['ffmpeg', '-hide_banner', '-nostats', '-y', '-ss', f'{t:.3f}', '-i', str(src), '-frames:v', '1', '-vf', 'scale=640:-2', str(kf)], timeout=120)
        if kf.exists():
            keyframes.append(str(kf.relative_to(media)).replace('\\', '/'))
    sample = out_dir / 'sample.mp4'
    start = max(0.0, duration / 2 - 5)
    footage.run(['ffmpeg', '-hide_banner', '-nostats', '-y', '-ss', f'{start:.3f}', '-t', '10', '-i', str(src), '-vf', 'scale=-2:540',
                 '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '26', '-an', str(sample)], timeout=600)
    entry = {'n': n, 'source': args.source or str(src), 'note': args.note or '', 'duration_s': round(duration, 1),
             'cuts_per_min': cuts_per_min, 'motion_mean': round(motion, 2), 'luma_mean': round(luma, 1),
             'strength_hint': strength, 'palette': palette, 'keyframes': keyframes,
             'sample': str(sample.relative_to(media)).replace('\\', '/') if sample.exists() else '',
             'license': '学画面语言、结构、节奏与素材用法；不用参考片本身的画面、字体与音乐，素材按它的类型和配比为本片另找同类公开来源', 'added': __import__('datetime').date.today().isoformat()}
    if deep:
        entry['file'] = str(src.resolve())
        entry['width'], entry['height'] = info.get('width'), info.get('height')
        entry['deep'] = deep_kit(src, out_dir, duration, cuts, info, args)
    dump(out_dir / 'meta.json', entry)
    index['refs'].append(entry)
    dump(index_file, index)
    if deep:
        d = entry['deep']
        print(f'{key} 第 {n} 份参考（深度）：{duration:.0f}s，{d["shots"]} 个镜头（scene>{args.scene}，{cuts_per_min}/分钟），'
              f'长图 {d["sheets"]} 张，转写{"有" if d["transcript"] else "无"}' + (f'，分 {d["chunks"]} 段（每段 {CHUNK_S // 60} 分钟）' if d['chunks'] else ''))
        print(f'测量包：{out_dir}（cuts/ cuts.txt sheets/ stats.md key/' + (' transcript.srt words.json' if d['transcript'] else '') + (' chunks.json' if d['chunks'] else '') + '）')
        print('规范没动：拆解、查重后在第 5 步写入草稿（references/style-learn.md）；逐帧量动画用 strip --dir <测量包> --at <秒>')
        return
    changed = []
    if not spec['spec'].get('palette') and palette:
        spec['spec']['palette'] = palette
        spec['spec']['palette_status'] = 'draft'
        changed.append('色板（draft）')
    if not spec.get('gallery', {}).get('frame') and keyframes:
        mid = keyframes[len(keyframes) // 2]
        spec['gallery'] = {'frame': mid, 'sample': entry['sample'], 'frame_kind': 'reference'}
        changed.append('代表帧（reference，仅本机）')
    spec['learned'] = {**(spec.get('learned') or {}), 'refs': n, 'cuts_per_min': cuts_per_min, 'motion_mean': round(motion, 2),
                       'strength_hint': strength}     # 保留 breakdown 等已有字段
    dump(spec_file, spec)
    print(f'{key} 第 {n} 份参考：{duration:.0f}s，{len(cuts)} 个切点（{cuts_per_min}/分钟），运动 {motion:.1f}，亮度 {luma:.0f} → 动作档位提示 {strength}')
    print(f'色板 {" ".join(palette) or "无"}；关键帧 {len(keyframes)} 张，样片 {"有" if sample.exists() else "无"}；存 {out_dir}')
    print('规范更新：' + ('、'.join(changed) if changed else '无（已有色板与代表帧）') + '；特征存 refs.json，不进仓库')


# ---------------------------------------------------------------- 深度学习：测量包（7 步流程第 2 步，见 references/style-learn.md）

DEEP_SCENE = 0.25          # 深度模式的场景切点阈值（gt(scene,0.25)）
SHEET_FPS = 4              # 长图每秒 4 帧
SHEET_COLS, SHEET_ROWS = 6, 10
CHUNK_S = 180              # 超过 3 分钟的片子按 3 分钟一段分给子 agent
KEY_CANDIDATES = 5


def fmt_tc(t):
    """秒 → m:ss.ss（长图、帧条、cuts.txt 共用的时间码）。"""
    t = max(0.0, float(t))
    m = int(t // 60)
    return f'{m}:{t - m * 60:05.2f}'


def tc_name(t):
    """秒 → 文件名里的时间：0083.467（按名字排序就是按时间）。"""
    return f'{float(t):08.3f}'


def srt_time(t):
    ms = int(round(float(t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'


def write_srt(segments, path):
    lines = []
    for i, seg in enumerate(segments, 1):
        lines += [str(i), f'{srt_time(seg["start"])} --> {srt_time(seg["end"])}', seg['text'], '']
    Path(path).write_text('\n'.join(lines), encoding='utf-8')


def whisper_segments(path, model='medium', language='zh', loader=None, decode=None):
    """本地 faster-whisper 逐句 + 词级时间戳，不上传。loader / decode 同 transcribe_cloud.call_local（测试里换成替身）。"""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import transcribe_cloud as tc
    engine = (loader or tc.load_local_model)(model)
    kw = {'initial_prompt': '以下是普通话的句子。'} if language in ('zh', 'zh-CN', 'yue') else {}
    segments, _info = engine.transcribe((decode or tc.audio_samples)(path), language=language, word_timestamps=True,
                                        beam_size=5, vad_filter=False, **kw)
    out = []
    for seg in segments:
        words = [{'text': w.word.strip(), 'start': round(float(w.start), 3), 'end': round(float(w.end), 3)}
                 for w in (seg.words or []) if w.word.strip()]
        text = seg.text.strip()
        if text:
            out.append({'start': round(float(seg.start), 3), 'end': round(float(seg.end), 3), 'text': text, 'words': words})
    return out


def count_chars(text):
    """口播字数：汉字（含假名）每个算 1，连续的字母数字算 1 个词。"""
    return len(re.findall(r"[぀-ヿ㐀-鿿]|[A-Za-z0-9]+(?:[.'%-][A-Za-z0-9]+)*", text))


def shot_lengths(duration, cuts):
    bounds = [0.0] + sorted(c for c in cuts if 0 < c < duration) + [duration]
    return [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1) if bounds[i + 1] > bounds[i]]


def pauses(segments, min_gap=0.25):
    """词与词之间 ≥ min_gap 的空隙：[(开始, 长度)]。"""
    words = [w for seg in segments for w in seg['words']]
    out = []
    for a, b in zip(words, words[1:]):
        gap = b['start'] - a['end']
        if gap >= min_gap:
            out.append((round(a['end'], 2), round(gap, 2)))
    return out


def chunk_plan(duration, segments, chunk_s=CHUNK_S):
    """超过一段长度时按 chunk_s 切段：每段的起止、对应长图编号、字幕行号（1 起）。尾巴不到 30 秒并进最后一段。"""
    if duration <= chunk_s:
        return []
    per_sheet = SHEET_COLS * SHEET_ROWS / SHEET_FPS
    out, start, n = [], 0.0, 1
    while start < duration - 0.5:
        end = min(duration, start + chunk_s)
        if duration - end < 30:
            end = duration
        lines = [i for i, seg in enumerate(segments, 1) if start <= seg['start'] < end]
        out.append({'n': n, 'start': round(start, 2), 'end': round(end, 2), 'tc': f'{fmt_tc(start)}–{fmt_tc(end)}',
                    'sheets': [int(start // per_sheet) + 1, int((end - 0.001) // per_sheet) + 1],
                    'srt_lines': [lines[0], lines[-1]] if lines else []})
        start, n = end, n + 1
    return out


def _dist(values, buckets):
    return ', '.join(f'{lo}-{hi if hi else "+"}s:{sum(1 for x in values if x >= lo and (hi is None or x < hi))}' for lo, hi in buckets)


def stats_md(src, duration, cuts, scene, segments, chunks):
    import statistics
    shots = shot_lengths(duration, cuts)
    lens = [b - a for a, b in shots] or [duration]
    per_min = [sum(1 for c in cuts if m * 60 <= c < (m + 1) * 60) for m in range(max(1, int(math.ceil(duration / 60))))]
    longest = sorted(shots, key=lambda s: s[0] - s[1])[:5]
    lines = ['# 测量统计', '', f'- 源：`{src}`', f'- 时长：{duration:.2f} s（{fmt_tc(duration)}）',
             f'- 切点：ffmpeg `select=gt(scene,{scene})`，{len(cuts)} 个；逐个见 cuts.txt 和 cuts/', '',
             '## 镜头', '', '| 项 | 值 |', '|---|---|',
             f'| 镜头总数 | {len(lens)} |',
             f'| 平均 / 中位镜头 | {statistics.mean(lens):.2f} s / {statistics.median(lens):.2f} s |',
             f'| 最短 / 最长 | {min(lens):.2f} s / {max(lens):.2f} s |',
             f'| 每分钟切 | {len(cuts) / duration * 60:.1f} 次 |' if duration else '| 每分钟切 | - |',
             f'| 镜头长度分布 | {_dist(lens, [(0, 1), (1, 2), (2, 4), (4, 8), (8, 15), (15, None)])} |',
             f'| 逐分钟切点数 | {" / ".join(map(str, per_min))} |',
             '| 最长 5 个镜头 | ' + '；'.join(f'{fmt_tc(a)}–{fmt_tc(b)}（{b - a:.1f} s）' for a, b in longest) + ' |', '',
             '注意：scene 阈值只抓"整幅换画面"。模糊沉底、叠化、同底换层、素材自带的快切都会让这里的数和"作者的剪法"不一样，'
             '拆解时逐张看长图再定，写清哪些切点不算作者的剪法。', '', '## 口播', '']
    if segments:
        text = ''.join(seg['text'] for seg in segments)
        chars = count_chars(text)
        speak = sum(seg['end'] - seg['start'] for seg in segments)
        gaps = pauses(segments)
        g = [x[1] for x in gaps]
        top = sorted(gaps, key=lambda x: -x[1])[:5]
        lines += ['| 项 | 值 |', '|---|---|',
                  f'| 句数（whisper 分句） | {len(segments)} |',
                  f'| 字数（汉字 + 英文词） | {chars} |',
                  f'| 有声时长 | {speak:.1f} s（占全片 {speak / duration:.0%}） |' if duration else f'| 有声时长 | {speak:.1f} s |',
                  f'| 每秒字数（按有声时长 / 按全片） | {chars / speak:.2f} / {chars / duration:.2f} |' if speak and duration else '| 每秒字数 | - |',
                  f'| 停顿（词间 ≥0.25 s） | {len(g)} 个；{_dist(g, [(0.25, 0.5), (0.5, 1.0), (1.0, 2.0), (2.0, None)])} |',
                  f'| 停顿中位 / 最长 | {statistics.median(g):.2f} s / {max(g):.2f} s |' if g else '| 停顿中位 / 最长 | - |',
                  '| 最长 5 个停顿 | ' + '；'.join(f'{fmt_tc(t)}（{d:.2f} s）' for t, d in top) + ' |', '']
    else:
        lines += ['没有转写（没装 faster-whisper、加了 --no-transcribe，或片子没有人声）。字数、停顿要另外量。', '']
    if chunks:
        lines += ['## 分段（超过 3 分钟，给并行子 agent）', '', '| 段 | 时间 | 长图 | 字幕行 |', '|---|---|---|---|']
        lines += [f'| {c["n"]} | {c["tc"]} | sheet_{c["sheets"][0]:02d}–{c["sheets"][1]:02d} | '
                  f'{"–".join(map(str, c["srt_lines"])) or "无"} |' for c in chunks]
        lines.append('')
    return '\n'.join(lines)


def frame_font(size):
    from PIL import ImageFont
    for name in ('arial.ttf', 'DejaVuSans.ttf', 'Arial.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def label(img, text, size):
    """左上角黑底黄字时间码 / 帧号。"""
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    font = frame_font(size)
    box = d.textbbox((0, 0), text, font=font)
    d.rectangle((0, 0, box[2] - box[0] + 8, box[3] - box[1] + 8), fill=(0, 0, 0))
    d.text((4 - box[0], 4 - box[1]), text, fill=(255, 230, 0), font=font)


def cell_size(width, height, long_side=320):
    """一格的尺寸：横片宽 long_side，竖片高 long_side；保持比例、取偶数。"""
    width, height = width or 16, height or 9
    if width >= height:
        cw, ch = long_side, long_side * height / width
    else:
        cw, ch = long_side * width / height, long_side
    return int(round(cw / 2) * 2), int(round(ch / 2) * 2)


def iter_frames(src, fps, cw, ch, start=None, length=None):
    """ffmpeg 解出 fps 帧/秒、cw×ch 的 RGB 帧，逐帧给 PIL 图（流式，长片不爆内存）。"""
    from PIL import Image
    cmd = ['ffmpeg', '-hide_banner', '-nostats', '-v', 'error']
    if start is not None:
        cmd += ['-ss', f'{start:.3f}']
    cmd += ['-i', str(src)]
    if length is not None:
        cmd += ['-t', f'{length:.3f}']
    cmd += ['-an', '-vf', f'fps={fps},scale={cw}:{ch}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = cw * ch * 3
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield Image.frombytes('RGB', (cw, ch), buf)
    finally:
        proc.stdout.close()
        proc.wait()


def tile(cells, cols, cw, ch):
    from PIL import Image
    rows = max(1, math.ceil(len(cells) / cols))
    sheet = Image.new('RGB', (cw * cols, ch * rows), (24, 24, 24))
    for i, cell in enumerate(cells):
        sheet.paste(cell, ((i % cols) * cw, (i // cols) * ch))
    return sheet


def write_sheets(src, out, width, height):
    """全片 4 fps 长图，每格左上角印时间码（第 i 帧 = i/4 秒，按序号算、不累加浮点），6 列 × 10 行一张。"""
    out.mkdir(parents=True, exist_ok=True)
    cw, ch = cell_size(width, height)
    per = SHEET_COLS * SHEET_ROWS
    cells, n, i = [], 0, 0
    for img in iter_frames(src, SHEET_FPS, cw, ch):
        label(img, fmt_tc(i / SHEET_FPS), max(12, max(cw, ch) // 16))
        cells.append(img)
        i += 1
        if len(cells) == per:
            n += 1
            tile(cells, SHEET_COLS, cw, ch).save(out / f'sheet_{n:02d}.jpg', quality=82)
            cells = []
    if cells:
        n += 1
        tile(cells, SHEET_COLS, cw, ch).save(out / f'sheet_{n:02d}.jpg', quality=82)
    return n


def grab(src, t, path, width=None):
    vf = ['-vf', f'scale={width}:-2'] if width else []
    subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-v', 'error', '-y', '-ss', f'{t:.3f}', '-i', str(src), '-frames:v', '1',
                    *vf, '-q:v', '3', str(path)], capture_output=True, timeout=120)
    return Path(path).exists()


def has_audio(src):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import footage
    return bool((footage.probe(src) or {}).get('has_audio'))


def deep_kit(src, out_dir, duration, cuts, info, args):
    """深度测量包：transcript.srt / words.json、cuts/ + cuts.txt、4 fps 长图、stats.md、key/ 候选、chunks.json。"""
    segments = []
    model = getattr(args, 'whisper_model', None) or 'medium'
    language = getattr(args, 'language', None) or 'zh'
    if not getattr(args, 'no_transcribe', False):
        import importlib.util
        if getattr(args, 'loader', None) is None and importlib.util.find_spec('faster_whisper') is None:
            print('没装 faster-whisper，跳过转写（setup_env.py 会装）；字数和停顿要另外量')
        elif not has_audio(src):
            print('参考片没有音轨，跳过转写')
        else:
            print(f'本地转写：faster-whisper {model}（CPU，medium 约音频长度的 0.8 倍）…')
            segments = whisper_segments(src, model, language, loader=getattr(args, 'loader', None),
                                        decode=getattr(args, 'decode', None))
            write_srt(segments, out_dir / 'transcript.srt')
            dump(out_dir / 'words.json', {'engine': f'faster-whisper:{model}', 'language': language, 'segments': segments})
    cut_dir = out_dir / 'cuts'
    cut_dir.mkdir(exist_ok=True)
    shots = shot_lengths(duration, cuts)
    rows = ['# 镜头表：序号  起点  终点  时长（秒）  起点时间码；起点帧图在 cuts/<起点>.jpg', f'# scene>{args.scene}，{len(shots)} 个镜头']
    for i, (a, b) in enumerate(shots, 1):
        grab(src, a + (0.04 if a == 0 else 0.0), cut_dir / f'{tc_name(a)}.jpg', 480)
        rows.append(f'{i:4d}  {a:9.3f}  {b:9.3f}  {b - a:7.3f}   {fmt_tc(a)}')
    (out_dir / 'cuts.txt').write_text('\n'.join(rows) + '\n', encoding='utf-8')
    sheets = write_sheets(src, out_dir / 'sheets', info.get('width'), info.get('height'))
    chunks = chunk_plan(duration, segments)
    if chunks:
        dump(out_dir / 'chunks.json', {'chunk_s': CHUNK_S, 'chunks': chunks})
    (out_dir / 'stats.md').write_text(stats_md(src, duration, cuts, args.scene, segments, chunks), encoding='utf-8')
    key_dir = out_dir / 'key'
    key_dir.mkdir(exist_ok=True)
    for k in range(KEY_CANDIDATES):
        t = duration * (k + 0.5) / KEY_CANDIDATES
        grab(src, t, key_dir / f'cand_{k + 1:02d}_{tc_name(t)}.jpg')
    (key_dir / 'README.md').write_text('cand_* 是按时间均匀取的候选。拆解定下 top-5 招牌手法后，用\n'
                                       '`style_tools.py strip --dir <测量包> --key --at <秒> …` 存成 key_NN_<秒>.jpg（原尺寸）。\n',
                                       encoding='utf-8')
    return {'scene': args.scene, 'shots': len(shots), 'sheets': sheets, 'sheet_fps': SHEET_FPS, 'sheet_grid': f'{SHEET_COLS}x{SHEET_ROWS}',
            'transcript': bool(segments), 'whisper_model': model if segments else '', 'sentences': len(segments),
            'chunks': len(chunks)}


BREAKDOWN_FILES = ('拆解.md', '区分说明.md')


def cmd_archive(args):
    """学风格第 5 步：把拆解、区分说明（和长片的 chunks/*.md）收进测量包，style.json 写 learned.breakdown 指过去。
    测量包在媒体目录，只在本机；做片时有这份拆解就查帧级数字，没有就只用 style.json。"""
    work = Path(args.work)
    if not (work / '拆解.md').is_file():
        raise SystemExit(f'{work} 里没有 拆解.md')
    media = media_root(args.media)
    refs = media / 'styles' / args.key / 'refs'
    if args.ref:
        kit = refs / f'{int(args.ref):02d}'
    else:
        kits = sorted(d for d in refs.glob('[0-9][0-9]') if d.is_dir()) if refs.is_dir() else []
        if not kits:
            raise SystemExit(f'{refs} 里没有测量包：先 learn --deep，或给 --ref')
        kit = kits[-1]
    kit.mkdir(parents=True, exist_ok=True)
    copied = []
    for name in BREAKDOWN_FILES:
        if (work / name).is_file():
            shutil.copy2(work / name, kit / name)
            copied.append(name)
    chunk_md = sorted((work / 'chunks').glob('*.md')) if (work / 'chunks').is_dir() else []
    if chunk_md:
        (kit / 'chunks').mkdir(exist_ok=True)
        for f in chunk_md:
            shutil.copy2(f, kit / 'chunks' / f.name)
        copied.append(f'chunks/ {len(chunk_md)} 份')
    rel = (kit / '拆解.md').relative_to(media).as_posix()
    root = Path(args.root) if args.root else STYLES
    spec_file = root / args.key / 'style.json'
    if spec_file.exists():
        spec = load(spec_file)
        spec['learned'] = {**(spec.get('learned') or {}), 'breakdown': rel}
        dump(spec_file, spec)
        note = f'style.json 写了 learned.breakdown = {rel}'
    else:
        note = f'还没有 {spec_file}：写规范时加 "learned": {{"breakdown": "{rel}"}}'
    print(f'收进测量包 {kit}：' + '、'.join(copied))
    print(note + '（只在本机，不进仓库）')


def cmd_strip(args):
    """关键时刻前后按 30 fps 导出帧条：逐帧量落定帧数、曲线、过冲、错帧；--key 另存原尺寸帧到 key/。"""
    if args.dir:
        ref_dir = Path(args.dir)
        meta = load(ref_dir / 'meta.json')
        src = Path(meta.get('file') or '')
        out = Path(args.out) if args.out else ref_dir / 'strips'
        info = {'width': meta.get('width'), 'height': meta.get('height')}
    else:
        if not args.ref or not args.out:
            raise SystemExit('给 --dir <测量包>，或 --ref <视频> --out <目录>')
        ref_dir, src, out = None, Path(args.ref), Path(args.out)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import footage
        info = footage.probe(src) or {}
    if not src.is_file():
        raise SystemExit(f'找不到参考片：{src}（测量包 meta.json 的 file 字段）')
    out.mkdir(parents=True, exist_ok=True)
    cw, ch = cell_size(info.get('width'), info.get('height'), args.width)
    for t in args.at:
        start = max(0.0, t - args.before)
        cells = []
        for i, img in enumerate(iter_frames(src, args.fps, cw, ch, start=start, length=args.before + args.after)):
            label(img, f'f{i + 1:02d} {fmt_tc(start + i / args.fps)}', max(11, max(cw, ch) // 18))
            cells.append(img)
        if not cells:
            print(f'{fmt_tc(t)}：没取到帧（超出片长？）')
            continue
        path = out / f'strip_{tc_name(t)}.jpg'
        tile(cells, args.cols, cw, ch).save(path, quality=85)
        print(f'{fmt_tc(t)}：{len(cells)} 帧（{args.fps:g} fps，f01 = {start:.3f} s）→ {path}')
    if args.key:
        key_dir = (ref_dir / 'key') if ref_dir else out / 'key'
        key_dir.mkdir(parents=True, exist_ok=True)
        n = len(list(key_dir.glob('key_*.jpg')))
        for t in args.at:
            n += 1
            path = key_dir / f'key_{n:02d}_{tc_name(t)}.jpg'
            if grab(src, t, path):
                print(f'关键帧 → {path}')


# ---------------------------------------------------------------- 画廊：示意帧、索引页

def concept_prompt(spec, aspect):
    orient = '竖屏 9:16' if aspect == '9:16' else '横屏 16:9'
    written = spec.get('spec', {}).get('concept_prompt')
    if written:
        return f'{written}。{orient}，像真实的视频成片截图，构图完整，无水印、无 logo、不出现真实品牌、不画人脸特写。'
    return (f'一支{spec["name"]}风格解说视频的一帧截图，{orient}。画面观感：{spec.get("look") or spec["name"]}。'
            f'正在发生的动作：{spec.get("signature") or "画面元素按节奏登场"}。内容示意：{spec.get("fits") or "知识讲解"}。'
            '像真实的视频成片截图，有少量中文标题文字"示例"，构图完整，无水印、无 logo、不出现真实品牌、不画人脸特写。')


def cmd_gallery(args):
    specs_root = Path(args.root) if args.root else STYLES
    specs = all_specs(specs_root)
    media = media_root(args.media)
    if args.gallery_cmd == 'html':
        write_gallery_html(specs, media, Path(args.out) if args.out else media / 'styles' / 'index.html')
        return
    if args.gallery_cmd == 'pack':
        cmd_gallery_pack(specs_root, specs, media)
        return
    if args.gallery_cmd == 'sample':
        cmd_gallery_sample(specs_root, specs, media, args.keys, args.yes)
        return
    if args.gallery_cmd == 'set':
        s = specs.get(args.key)
        if not s:
            raise SystemExit(f'没有这条规范：{args.key}')
        s['gallery'] = {'frame': args.frame, 'sample': args.sample or s.get('gallery', {}).get('sample', ''), 'frame_kind': args.kind}
        dump(specs_root / args.key / 'style.json', s)
        print(f'{args.key} 代表帧 → {args.frame}（{args.kind}）')
        return
    keys = [k for k in (args.keys or specs) if specs.get(k, {}).get('kind') != 'combo']
    if not args.force:
        keys = [k for k in keys if not specs[k].get('gallery', {}).get('frame')]
    if not keys:
        print('没有要生成的：都已有代表帧（--force 重做）')
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import audio_cloud as ac
    import image_cloud
    cfg = ac.load_config()
    icfg = dict(ac.load_config(section='image'))
    over = {'resolution': args.resolution, 'quality': args.quality}
    gen_dir = media / 'styles' / '_generated'
    gen_dir.mkdir(parents=True, exist_ok=True)
    if args.gallery_cmd == 'estimate':
        try:
            prov, model = image_cloud.provider(cfg, icfg)
            b = ac.budget(cfg)
            params = image_cloud.image_params(icfg, concept_prompt(specs[keys[0]], args.aspect), args.aspect, 1, [], over)
            q = image_cloud.quote(prov, model, params, b, b['confirm_over'], 1)
        except ac.Refused as e:
            raise SystemExit(str(e))
        print(ac.quote_text(q), end='')
        print(f'共 {len(keys)} 张：' + ' '.join(keys))
        return
    done, failed, total_cost = [], [], 0.0
    workers = max(1, int(args.jobs or ac.budget(cfg)['concurrency']))

    def one(key):
        # 每个风格自己的 edit 目录：计费日志互不打架，重跑时各自复用
        spec = specs[key]
        quiet = []
        try:
            res = image_cloud.generate(cfg, icfg, str(gen_dir / key), key, concept_prompt(spec, args.aspect), args.aspect, 1, [], over,
                                       False, args.confirmed, args.max_cost, out=quiet.append)
        except ac.Refused as e:
            return key, None, str(e)
        files = res.get('files') or []
        if not files:
            return key, None, '\n'.join(quiet)
        src = gen_dir / key / 'images' / files[0]
        dst_dir = media / 'styles' / key
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / f'concept{src.suffix}'
        shutil.copyfile(src, dst)
        packed = pack_frame(src, key)
        spec['gallery'] = {'frame': packed or str(dst.relative_to(media)).replace('\\', '/'),
                           'sample': spec.get('gallery', {}).get('sample', ''), 'frame_kind': 'concept',
                           'original': str(dst.relative_to(media)).replace('\\', '/')}
        dump(specs_root / key / 'style.json', spec)
        return key, res, '\n'.join(quiet)

    from concurrent.futures import ThreadPoolExecutor, as_completed
    print(f'{len(keys)} 张，{workers} 路并发')
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(one, key): key for key in keys}
        for fut in as_completed(futures):
            key, res, text = fut.result()
            if res is None:
                failed.append(key)
                print(f'✗ {key}：{text.strip().splitlines()[0] if text.strip() else "没出图"}')
                continue
            try:
                total_cost += float(res.get('cost') or 0)
            except (TypeError, ValueError):
                pass
            done.append(key)
            print(f'✓ {key}（{len(done)}/{len(keys)}）花费 {res.get("cost")}')
    write_gallery_html(all_specs(specs_root), media, media / 'styles' / 'index.html')
    print(f'生成 {len(done)} 张，失败 {len(failed)} 张' + (f'：{" ".join(failed)}' if failed else '') + f'，本次花费约 {total_cost:.2f}；索引 {media / "styles" / "index.html"}')


GALLERY_ASSETS = SKILL / 'assets' / 'gallery'


def pack_frame(src, key, width=640):
    """示意帧缩成 640 宽的 JPEG 放进 assets/gallery/，随 Skill 发布（约 60KB 一张）；原图留在媒体目录。"""
    if not shutil.which('ffmpeg'):
        return ''
    GALLERY_ASSETS.mkdir(parents=True, exist_ok=True)
    dst = GALLERY_ASSETS / f'{key}.jpg'
    res = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-y', '-i', str(src), '-vf', f'scale={width}:-2', '-q:v', '4', str(dst)],
                         capture_output=True, timeout=120)
    return f'assets/gallery/{key}.jpg' if res.returncode == 0 and dst.exists() else ''


def cmd_gallery_pack(specs_root, specs, media):
    """把媒体目录里已有的示意帧补打包进 assets/gallery/（给生成时没打包的、或换过机器的）。"""
    n = 0
    for key, s in specs.items():
        g = s.get('gallery') or {}
        if g.get('frame_kind') != 'concept' or (g.get('frame') or '').startswith('assets/'):
            continue
        src = media / (g.get('original') or g.get('frame') or '')
        if not src.is_file():
            continue
        packed = pack_frame(src, key)
        if packed:
            g.update({'original': str(src.relative_to(media)).replace('\\', '/'), 'frame': packed})
            s['gallery'] = g
            dump(specs_root / key / 'style.json', s)
            n += 1
    print(f'打包 {n} 张到 {GALLERY_ASSETS}')


def cmd_gallery_sample(specs_root, specs, media, keys, yes):
    """有 gallery.sample_url 的风格（开源风格包）：把样片下到媒体目录并核对哈希。不加 --yes 只报大小。"""
    import hashlib
    import urllib.request
    todo = [k for k in keys if (specs.get(k, {}).get('gallery') or {}).get('sample_url')]
    missing = [k for k in keys if k not in todo]
    if missing:
        print('没有在线样片：' + ' '.join(missing))
    todo = [k for k in todo if not (media / 'styles' / k / 'sample.mp4').is_file()]
    if not todo:
        print('没有要下载的样片')
        return
    total = sum(specs[k]['gallery'].get('sample_bytes') or 0 for k in todo)
    for k in todo:
        g = specs[k]['gallery']
        print(f'{k:<32} {(g.get("sample_bytes") or 0) / 2 ** 20:5.1f} MB  {g["sample_url"]}')
    print(f'共 {len(todo)} 条，约 {total / 2 ** 20:.0f} MB，存 {media / "styles"}/<key>/sample.mp4')
    if not yes:
        print('确认后加 --yes 下载')
        return
    for k in todo:
        g = specs[k]['gallery']
        dst = media / 'styles' / k / 'sample.mp4'
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix('.part')
        with urllib.request.urlopen(g['sample_url'], timeout=120) as r, tmp.open('wb') as f:
            shutil.copyfileobj(r, f)
        digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
        if g.get('sample_sha256') and digest != g['sample_sha256']:
            tmp.unlink()
            print(f'✗ {k}：哈希不符，已丢弃')
            continue
        tmp.replace(dst)
        g['sample'] = str(dst.relative_to(media)).replace('\\', '/')
        dump(specs_root / k / 'style.json', specs[k])
        print(f'✓ {k}')


def write_gallery_html(specs, media, out):
    import html as h
    cards, families = [], {}
    for key, s in specs.items():
        if s.get('kind') == 'combo':
            continue
        families.setdefault(s.get('family', ''), []).append((key, s))
    for fam in sorted(families):
        cards.append(f'<h2>{h.escape(fam)}</h2><div class="grid">')
        for key, s in families[fam]:
            g = s.get('gallery', {})
            frame = frame_path(s, media)
            if frame:
                try:
                    frame = Path(frame).resolve().relative_to(Path(out).resolve().parent).as_posix()
                except ValueError:
                    frame = Path(frame).resolve().as_uri()
            img = f'<img src="{h.escape(frame)}" alt="{key}">' if frame else '<div class="none">暂无代表帧<br><small>首次使用时现场渲染</small></div>'
            kind = {'render': '真帧', 'concept': '示意', 'reference': '参考片'}.get(g.get('frame_kind', ''), '')
            pal = ''.join(f'<i style="background:{h.escape(c)}"></i>' for c in s.get('spec', {}).get('palette') or [])
            marks = '、'.join(m for m, ok in (('模板', s.get('template')), ('参考片', s.get('reference'))) if ok)
            video = sample_path(s, media)
            if video:
                try:
                    video = Path(video).resolve().relative_to(Path(out).resolve().parent).as_posix()
                except ValueError:
                    video = Path(video).resolve().as_uri()
            video = video or g.get('sample_url', '')
            link = f' · <a href="{h.escape(video)}" target="_blank" rel="noopener">看样片</a>' if video else ''
            cards.append(f'<figure data-key="{key}">{img}<figcaption><b>{key}</b> {h.escape(s.get("name", ""))}'
                         f'{" · " + kind if kind else ""}{" · " + marks if marks else ""}{link}<br><small>{h.escape(s.get("fits", ""))}</small>'
                         f'<div class="pal">{pal}</div></figcaption></figure>')
        cards.append('</div>')
    page = ('<!doctype html><meta charset="utf-8"><title>风格画廊</title><style>'
            'body{font-family:system-ui,sans-serif;margin:16px;background:#111;color:#eee}'
            '.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}'
            'figure{margin:0;background:#1c1c1c;padding:8px;border-radius:6px}img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;border-radius:4px}'
            '.none{aspect-ratio:16/9;display:flex;align-items:center;justify-content:center;text-align:center;background:#2a2a2a;border-radius:4px;color:#888}'
            'figcaption{font-size:13px;line-height:1.5;margin-top:6px}a{color:#9cf}.pal i{display:inline-block;width:18px;height:12px;margin:4px 2px 0 0;border-radius:2px;border:1px solid #333}</style>'
            '<h1>风格画廊</h1><p>示意 = 生图示意板，真帧 = 实际成片，参考片 = 用户给的参考（仅本机）。推荐时从不同大类各出一个。</p>' + '\n'.join(cards))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(page, encoding='utf-8')
    print(f'画廊：{out}')


# ---------------------------------------------------------------- CLI

def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('sync-catalog', help='从风格目录生成 / 补齐规范')
    p.add_argument('--catalog')
    p.add_argument('--out')
    p.add_argument('--force', action='store_true', help='连 spec / gallery 一起重置')
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser('list')
    p.add_argument('--root')
    p.set_defaults(func=cmd_list)

    p = sub.add_parser('show')
    p.add_argument('key')
    p.add_argument('--root')
    p.set_defaults(func=cmd_show)

    p = sub.add_parser('dims', help='学风格的七项（字幕、画中画、出镜人、声音、开头结尾、图表、重复与变化）填了哪些')
    p.add_argument('key')
    p.add_argument('--strict', action='store_true', help='有空项就返回非零')
    p.add_argument('--root')
    p.set_defaults(func=cmd_dims)

    p = sub.add_parser('set', help='改规范字段')
    p.add_argument('key')
    p.add_argument('--set', action='append', required=True, help="字段=值，如 spec.palette='[\"#fff\",\"#2b2b2b\"]'")
    p.add_argument('--root')
    p.set_defaults(func=cmd_set)

    p = sub.add_parser('check', help='自由度与风格合规检查')
    p.add_argument('--edit', help='读 director.json 的自由度与主风格，报告写 verify/')
    p.add_argument('--plan', help='默认 <edit>/visual-plan.json')
    p.add_argument('--freedom', choices=FREEDOM)
    p.add_argument('--style', help='主风格 key（默认从决策书第 6 格读）')
    p.add_argument('--assist')
    p.add_argument('--forbid', action='append', help='额外禁用词')
    p.add_argument('--frames', help='渲染静帧目录，按主风格色板比对')
    p.add_argument('--palette-min', type=float, default=0.6)
    p.add_argument('--strict', action='store_true', help='提醒也算不通过')
    p.add_argument('--waive', help='不通过但有正当理由时写一句理由（如"一镜到底的 3D 风格，暂无模板"），记进报告，preflight 才放行')
    p.add_argument('--root')
    p.set_defaults(func=cmd_check)

    p = sub.add_parser('recommend', help='按内容、语气推荐 3 个拉开差别的风格方向')
    p.add_argument('--query', help='自由描述')
    p.add_argument('--content', help='内容类型，如 教程 / 记录 / 测评')
    p.add_argument('--platform')
    p.add_argument('--tone', choices=tuple(STRENGTH), help='动作语气：克制 / 中 / 强')
    p.add_argument('--n', type=int, default=3)
    p.add_argument('--avoid', action='append')
    p.add_argument('--edit', help='读决策书与频道档案：栏目描述、避开清单、最近换掉的风格')
    p.add_argument('--apply', action='store_true', help='写进决策书第 6 格')
    p.add_argument('--json', action='store_true')
    p.add_argument('--media')
    p.add_argument('--root')
    p.set_defaults(func=cmd_recommend)

    p = sub.add_parser('learn', help='参考片 → 特征、关键帧、样片（仅本机），补规范的色板与代表帧')
    p.add_argument('--ref', required=True, help='本地视频文件')
    p.add_argument('--key', required=True, help='风格 key（目录里的，或新建）')
    p.add_argument('--title', help='新风格的显示名')
    p.add_argument('--source', help='来源链接或说明')
    p.add_argument('--note')
    p.add_argument('--keyframes', type=int, default=8)
    p.add_argument('--scene', type=float, help='场景切点阈值，默认 0.3；--deep 时 0.25')
    p.add_argument('--deep', action='store_true', help='深度测量包（7 步流程第 2 步）：转写、切点图、4 fps 长图、stats.md、key/；不改规范')
    p.add_argument('--whisper-model', help='--deep 转写用的 faster-whisper 模型，默认 medium')
    p.add_argument('--language', default='zh')
    p.add_argument('--no-transcribe', action='store_true', help='--deep 时不转写')
    p.add_argument('--media')
    p.add_argument('--root')
    p.set_defaults(func=cmd_learn)

    p = sub.add_parser('archive', help='把拆解、区分说明收进测量包，style.json 写 learned.breakdown（只在本机）')
    p.add_argument('--key', required=True, help='最终的风格 key（测量包在 <media>/styles/<key>/refs/）')
    p.add_argument('--work', required=True, help='这次学习的工作夹（有 拆解.md、区分说明.md、chunks/）')
    p.add_argument('--ref', type=int, help='测量包编号，默认最新一份')
    p.add_argument('--media')
    p.add_argument('--root')
    p.set_defaults(func=cmd_archive)

    p = sub.add_parser('strip', help='关键时刻前后按 30 fps 导出带帧号的帧条，逐帧量动画；--key 存 top-5 关键帧')
    p.add_argument('--dir', help='learn --deep 的测量包目录（refs/<n>/），从 meta.json 找原片')
    p.add_argument('--ref', help='或直接给视频文件（要配 --out）')
    p.add_argument('--out', help='默认 <测量包>/strips/')
    p.add_argument('--at', type=float, nargs='+', required=True, help='时刻（秒），可给多个')
    p.add_argument('--before', type=float, default=0.3)
    p.add_argument('--after', type=float, default=1.7)
    p.add_argument('--fps', type=float, default=30)
    p.add_argument('--cols', type=int, default=10)
    p.add_argument('--width', type=int, default=320, help='每格长边像素')
    p.add_argument('--key', action='store_true', help='同时把这些时刻的原尺寸帧存进 key/key_NN_<秒>.jpg')
    p.set_defaults(func=cmd_strip)

    p = sub.add_parser('gallery', help='代表帧：生图示意、登记真帧、索引页')
    g = p.add_subparsers(dest='gallery_cmd', required=True)
    for name in ('estimate', 'concept'):
        gp = g.add_parser(name, help='报价 / 生成示意帧')
        gp.add_argument('--keys', nargs='*', help='默认所有还没代表帧的')
        gp.add_argument('--aspect', default='16:9')
        gp.add_argument('--resolution'); gp.add_argument('--quality')
        gp.add_argument('--confirmed', action='store_true')
        gp.add_argument('--max-cost', type=float)
        gp.add_argument('--force', action='store_true')
        gp.add_argument('--jobs', type=int, help='并发数，默认用 budget.concurrency')
        gp.add_argument('--media'); gp.add_argument('--root')
    gs = g.add_parser('set', help='登记真帧 / 样片')
    gs.add_argument('key')
    gs.add_argument('--frame', required=True, help='相对媒体目录的路径')
    gs.add_argument('--sample')
    gs.add_argument('--kind', choices=('render', 'concept', 'reference'), default='render')
    gs.add_argument('--media'); gs.add_argument('--root')
    gh = g.add_parser('html', help='生成画廊索引页')
    gh.add_argument('--out')
    gh.add_argument('--media'); gh.add_argument('--root')
    gk = g.add_parser('pack', help='把媒体目录里的示意帧缩成小图打包进 assets/gallery/')
    gk.add_argument('--media'); gk.add_argument('--root')
    gm = g.add_parser('sample', help='下载开源风格包的样片到媒体目录（先报大小，--yes 才下载）')
    gm.add_argument('keys', nargs='+')
    gm.add_argument('--yes', action='store_true')
    gm.add_argument('--media'); gm.add_argument('--root')
    p.set_defaults(func=cmd_gallery)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
