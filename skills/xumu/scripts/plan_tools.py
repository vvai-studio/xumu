#!/usr/bin/env python3
"""Offline timeline checks, render-cache keys, change impact and non-destructive handoff export. No media rendering."""
import argparse
from decimal import Decimal
import hashlib
import json
import math
import os
from pathlib import Path
import sys


ROUTES = ('real', 'shotcraft', 'mg', 'illustration', 'external', 'three')
ENGINES = ('remotion', 'hyperframes', 'html', 'manim', 'ffmpeg', 'external', 'three')
STATES = ('planned', 'awaiting_approval', 'waiting_external', 'rendered', 'verified')
# Moving shots whose shortlisted samples must have been looked at (motion_index.py frames) before render.
VIEWED_ROUTES = ('shotcraft', 'mg')
# From these states on a moving shot must carry its picture-plan record (sentence role, search, Shotcraft
# choice): the plan is being shown or the shot is already made. short_test is due once the shot is rendered.
PLANNED_STATES = ('awaiting_approval', 'rendered', 'verified')
VIDEO_EXT = ('.mp4', '.mov', '.webm', '.mkv', '.m4v', '.gif')
# Shot fields that change the rendered picture. from_frame is left out on purpose: shots render
# from local frame 0, so moving one only changes where the composite places it.
RENDER_FIELDS = ('role', 'route', 'engine', 'style', 'screen_text', 'card', 'style_key',
                 'props', 'inner_frames', 'duration_frames')
# Tool and output folders skipped when an input is a directory.
SKIP_DIRS = {'node_modules', '__pycache__', 'dist', 'build', 'out'}
# Stills looked at before a composition render: the record preflight reads, and how far either side of a join.
SNAPSHOT_RECORD = Path('verify') / 'snapshot_times.json'
IMAGE_EXT = ('.png', '.jpg', '.jpeg', '.webp')
EDGE_PAD_S = 0.1
# Built shots longer than this get a still every STILL_EVERY_S inside them: a one-take keeps moving (actors hop,
# cards rise), and its start / middle / end stills miss most of what can go wrong (2026-11-29 test: 19 stills,
# five frame problems found only after the full render).
LONG_SHOT_S = 4
STILL_EVERY_S = 1
BUILT_ROUTES = ('shotcraft', 'mg', 'illustration', 'three')


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def local_path(root, value):
    if not nonempty(value) or '://' in value or '\x00' in value:
        raise ValueError('expected a local file path, not a URL or empty value')
    path = Path(value)
    return (path if path.is_absolute() else root / path).resolve()


def rect(value):
    """{x, y, w, h} as fractions of the canvas, or None when the shape is wrong."""
    if not isinstance(value, dict):
        return None
    try:
        x, y, w, h = (float(value[k]) for k in ('x', 'y', 'w', 'h'))
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x, y, w, h)):
        return None
    if not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1 and x + w <= 1 + 1e-9 and y + h <= 1 + 1e-9):
        return None
    return x, y, w, h


def rects_overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return min(ax + aw, bx + bw) - max(ax, bx) > 1e-9 and min(ay + ah, by + bh) - max(ay, by) > 1e-9


# ---------------------------------------------------------------- render cache keys

def file_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def input_digest(root, value, exclude=frozenset()):
    """Digest of one source file, or of every source file under a directory (paths included)."""
    path = local_path(root, value)
    if path.is_file():
        return file_digest(path)
    if not path.is_dir():
        raise ValueError(f'input does not exist: {value}')
    digest = hashlib.sha256()
    for folder, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in SKIP_DIRS)
        for name in sorted(files):
            item = Path(folder) / name
            if name.startswith('.') or item.resolve() in exclude:
                continue
            rel = item.relative_to(path).as_posix()
            digest.update(f'{rel}\0{file_digest(item)}\n'.encode('utf-8'))
    return digest.hexdigest()


def asset_files(plan, root):
    """Rendered outputs never count as inputs, even when they sit inside an input folder."""
    out = set()
    for shot in plan.get('shots', []) if isinstance(plan, dict) else []:
        asset = shot.get('asset') if isinstance(shot, dict) else None
        if isinstance(asset, dict):
            try:
                out.add(local_path(root, asset.get('file')))
            except (ValueError, OSError):
                pass
    return frozenset(out)


def render_parts(plan, shot, root, exclude=frozenset()):
    timeline = plan.get('timeline') or {}
    return {
        'canvas': {key: timeline.get(key) for key in ('fps', 'width', 'height')},
        # Copied, so a stamp never aliases the live props it describes.
        'fields': json.loads(json.dumps({key: shot[key] for key in RENDER_FIELDS if key in shot})),
        'inputs': {value: input_digest(root, value, exclude) for value in shot.get('inputs', [])},
    }


def render_key(parts):
    blob = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(blob.encode('utf-8')).hexdigest()


def plan_content_sha(plan):
    """Hash of what the plan says, leaving out the render bookkeeping `stamp` writes (asset.render_key and
    asset.timeline_revision). Stamping after a render then no longer invalidates the stills record, preflight or
    deliver-check, which all accept either this hash or the raw file hash."""
    copy = json.loads(json.dumps(plan))
    for shot in copy.get('shots', []) if isinstance(copy, dict) else []:
        asset = shot.get('asset') if isinstance(shot, dict) else None
        if isinstance(asset, dict):
            asset.pop('render_key', None)
            asset.pop('timeline_revision', None)
    blob = json.dumps(copy, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(blob.encode('utf-8')).hexdigest()


def part_changes(old, new):
    """Readable reasons why two render_parts differ."""
    reasons = []
    for key in ('fps', 'width', 'height'):
        if old.get('canvas', {}).get(key) != new['canvas'].get(key):
            reasons.append(f'canvas {key}: {old.get("canvas", {}).get(key)} -> {new["canvas"].get(key)}')
    old_fields = old.get('fields', {})
    for key in RENDER_FIELDS:
        before, after = old_fields.get(key), new['fields'].get(key)
        if before != after:
            reasons.append(f'{key}: {before} -> {after}' if key == 'duration_frames' else f'{key} changed')
    old_inputs = old.get('inputs', {})
    for value in sorted(set(old_inputs) | set(new['inputs'])):
        if value not in old_inputs:
            reasons.append(f'input added: {value}')
        elif value not in new['inputs']:
            reasons.append(f'input removed: {value}')
        elif old_inputs[value] != new['inputs'][value]:
            reasons.append(f'input changed: {value}')
    return reasons


def shot_state(plan, shot, root, exclude=frozenset()):
    """needs_render | unstamped | fresh | stale, plus reasons and the current parts."""
    asset = shot.get('asset')
    current = render_parts(plan, shot, root, exclude)
    if not isinstance(asset, dict):
        return 'needs_render', ['no rendered asset'], current
    stamp = asset.get('render_key')
    if not isinstance(stamp, dict):
        return 'unstamped', [], current
    if stamp.get('sha256') == render_key(current):
        return 'fresh', [], current
    parts = stamp.get('parts')
    return 'stale', (part_changes(parts, current) if isinstance(parts, dict) else []) or ['render inputs changed'], current


def plan_record_check(shot, label, fail):
    """The picture-plan record of one moving shot: what the sentence does, what was searched, which Shotcraft card."""
    if not nonempty(shot.get('sentence_role')):
        fail(f'{label}.sentence_role is required: what the sentence does (explainer-grammar §2: 定义、对比、步骤、介绍主体…)')
    search = shot.get('search')
    if not (isinstance(search, list) and search):
        fail(f'{label}.search is required: [{{"cmd": "motion_index.py search …", "hits": [ids]}}]')
    else:
        for k, row in enumerate(search):
            if not (isinstance(row, dict) and nonempty(row.get('cmd')) and isinstance(row.get('hits'), list)
                    and all(nonempty(h) for h in row['hits'])):
                fail(f'{label}.search[{k}] needs cmd and a hits list')
            elif not row['hits'] and not nonempty(row.get('note')):
                fail(f'{label}.search[{k}] found nothing: add a note saying so')
    choice = shot.get('shotcraft')
    if isinstance(choice, dict) and set(choice) == {'none'}:
        if not nonempty(choice['none']):
            fail(f'{label}.shotcraft.none needs the reason no Shotcraft card fits')
        elif shot.get('route') == 'shotcraft':
            fail(f'{label}: a shotcraft shot cannot record shotcraft.none')
    elif isinstance(choice, dict) and nonempty(choice.get('primary')) and nonempty(choice.get('reason')):
        if 'alt' in choice and not nonempty(choice['alt']):
            fail(f'{label}.shotcraft.alt must be nonempty when present')
        card = shot.get('card')
        if shot.get('route') == 'shotcraft' and nonempty(card) and choice['primary'] not in (
                card, card.split('/')[-1], shot.get('style_key')):
            fail(f'{label}.shotcraft.primary ({choice["primary"]}) is not the card used ({card})')
    else:
        fail(f'{label}.shotcraft is required: {{"primary": card, "alt": card, "reason": why}} '
             'or {"none": "<why no card fits>"}')


def validate(plan, root, ready=False):
    errors = []

    def fail(message):
        errors.append(message)

    def file_check(value, label):
        try:
            if not local_path(root, value).is_file():
                fail(f'{label}: file does not exist')
        except (ValueError, OSError) as exc:
            fail(f'{label}: {exc}')

    if not isinstance(plan, dict):
        return ['plan must be an object']
    if type(plan.get('schema_version')) is not int or plan['schema_version'] != 1:
        fail('schema_version must be integer 1')
    mode = plan.get('input_mode')
    if mode not in ('video', 'audio', 'text'):
        fail('input_mode must be video, audio or text')
    timeline = plan.get('timeline')
    if not isinstance(timeline, dict):
        return errors + ['timeline must be an object']
    revision = timeline.get('revision')
    if not nonempty(revision):
        fail('timeline.revision must be nonempty')
    total = timeline.get('total_frames')
    if not integer(total, 1):
        fail('timeline.total_frames must be a positive integer')
    fps = timeline.get('fps')
    if not integer(fps, 1) or fps > 120:
        fail('timeline.fps must be integer 1..120; rational fps needs a different contract')
    for dimension in ('width', 'height'):
        value = timeline.get(dimension)
        if not integer(value, 2) or value % 2:
            fail(f'timeline.{dimension} must be a positive even integer')
    if type(timeline.get('locked')) is not bool:
        fail('timeline.locked must be boolean')
    elif ready and not timeline['locked']:
        fail('timeline is not locked')
    # Optional layout limits, checked on the plan so a caption that cannot fit or covers a reserved element is
    # caught before anything is rendered (the 2026-11-07 case: a 3-minute reference clip rendered twice).
    limits = timeline.get('text_limits')
    if limits is not None and not (isinstance(limits, dict) and integer(limits.get('max_chars_per_line'), 1)
                                   and (limits.get('max_lines') is None or integer(limits['max_lines'], 1))):
        fail('timeline.text_limits needs a positive integer max_chars_per_line (max_lines optional)')
        limits = None
    caption_area = None
    if timeline.get('caption_area') is not None:
        caption_area = rect(timeline['caption_area'])
        if caption_area is None:
            fail('timeline.caption_area must be {x, y, w, h} as fractions of the canvas (0..1)')

    narration = plan.get('narration')
    if not isinstance(narration, dict):
        fail('narration must be an object')
    elif narration.get('kind') not in ('original', 'tts', 'none'):
        fail('narration.kind must be original, tts or none')
    elif narration['kind'] == 'none':
        if narration.get('file'):
            fail('narration.kind=none cannot carry a narration file')
    else:
        if narration.get('timeline_revision') != revision:
            fail('narration has stale timeline_revision')
        if type(narration.get('locked')) is not bool:
            fail('narration.locked must be boolean')
        if ready:
            if narration.get('locked') is not True:
                fail('narration is not locked')
            file_check(narration.get('file'), 'narration.file')

    base = plan.get('base_video')
    has_base = base is not None
    if has_base:
        if mode != 'video':
            fail('base_video is allowed only in video mode; otherwise plan full backgrounds')
        if not isinstance(base, dict):
            fail('base_video must be an object')
        else:
            if base.get('timeline_revision') != revision:
                fail('base_video has stale timeline_revision')
            if not nonempty(base.get('file')):
                fail('base_video.file is required')
            if ready:
                if base.get('verified') is not True:
                    fail('base_video is not verified')
                file_check(base.get('file'), 'base_video.file')

    shots = plan.get('shots')
    if not isinstance(shots, list):
        return errors + ['shots must be an array']
    ids = {}
    backgrounds = []
    exclude = asset_files(plan, root)
    for i, shot in enumerate(shots):
        label = f'shots[{i}]'
        if not isinstance(shot, dict):
            fail(f'{label} must be an object')
            continue
        sid = shot.get('id')
        if not nonempty(sid):
            fail(f'{label}.id must be nonempty')
        elif sid in ids:
            fail(f'duplicate shot id: {sid}')
        else:
            ids[sid] = shot
        if shot.get('timeline_revision') != revision:
            fail(f'{label}: stale timeline_revision')
        if shot.get('role') not in ('background', 'overlay'):
            fail(f'{label}.role must be background or overlay')
        if shot.get('route') not in ROUTES:
            fail(f'{label}.route is unsupported')
        if shot.get('status') not in STATES:
            fail(f'{label}.status is unsupported')
        if not nonempty(shot.get('purpose')):
            fail(f'{label}.purpose is required')
        if shot.get('audio_policy') not in ('silent', 'separate'):
            fail(f'{label}.audio_policy must be silent or separate')
        if 'engine' in shot and shot['engine'] not in ENGINES:
            fail(f'{label}.engine is unsupported')
        if 'style' in shot and not nonempty(shot['style']):
            fail(f'{label}.style must be nonempty when present')
        anchor = shot.get('anchor')
        if anchor is not None and not (isinstance(anchor, dict) and isinstance(anchor.get('start'), dict)
                                       and (isinstance(anchor.get('end'), dict) or integer(anchor.get('frames'), 1))):
            fail(f'{label}.anchor needs a start reference and an end reference or positive frames')
        if shot.get('route') == 'shotcraft':
            for field in ('card', 'style_key'):
                if not nonempty(shot.get(field)):
                    fail(f'{label}.{field} is required for Shotcraft')
        if shot.get('route') in VIEWED_ROUTES and (ready or shot.get('status') in ('rendered', 'verified')):
            viewed = shot.get('refs_viewed')
            if isinstance(viewed, dict) and set(viewed) == {'none'}:
                if not nonempty(viewed['none']):
                    fail(f'{label}.refs_viewed.none needs the reason no sample was looked at')
            elif isinstance(viewed, list) and viewed:
                seen = set()
                for k, ref in enumerate(viewed):
                    if not (isinstance(ref, dict) and nonempty(ref.get('id')) and nonempty(ref.get('sheet'))):
                        fail(f'{label}.refs_viewed[{k}] needs id and sheet')
                        continue
                    seen.add(ref['id'])
                    file_check(ref['sheet'], f'{label}.refs_viewed[{k}].sheet')
                if shot.get('route') == 'shotcraft' and nonempty(shot.get('style_key')) and f'sc:{shot["style_key"]}' not in seen:
                    fail(f'{label}: the chosen Shotcraft style sc:{shot["style_key"]} is not in refs_viewed')
            else:
                fail(f'{label}.refs_viewed is required for a {shot.get("route")} shot before rendering: '
                     'motion_index.py frames <shortlist> --out verify/refs, then list {id, sheet}; or {"none": "<reason>"}')
        if shot.get('route') in VIEWED_ROUTES and (ready or shot.get('status') in PLANNED_STATES):
            plan_record_check(shot, label, fail)
        if shot.get('route') in VIEWED_ROUTES and (ready or shot.get('status') in ('rendered', 'verified')):
            test = shot.get('short_test')
            if not (isinstance(test, dict) and nonempty(test.get('file'))):
                fail(f'{label}.short_test is required before a {shot.get("route")} shot enters the film: '
                     'render 2-4 s of the moving part, watch it, then record {"file": "shots/<id>/短测.mp4"}')
            elif not test['file'].lower().endswith(VIDEO_EXT):
                fail(f'{label}.short_test.file must be a video ({", ".join(VIDEO_EXT)}), not a still')
            else:
                file_check(test['file'], f'{label}.short_test.file')
        text = shot.get('screen_text')
        if limits and isinstance(text, str) and text.strip():
            lines = text.replace('\r', '').split('\n')
            if limits.get('max_lines') and len(lines) > limits['max_lines']:
                fail(f'{label}.screen_text has {len(lines)} lines, over text_limits.max_lines {limits["max_lines"]}')
            for line in lines:
                if len(line) > limits['max_chars_per_line']:
                    fail(f'{label}.screen_text line "{line}" is {len(line)} chars, over text_limits.max_chars_per_line '
                         f'{limits["max_chars_per_line"]}: break or shorten it in the plan, not in the render')
        reserved = shot.get('reserved', [])
        if not isinstance(reserved, list) or any(rect(r) is None for r in reserved):
            fail(f'{label}.reserved must be an array of {{x, y, w, h}} canvas fractions (name optional)')
        elif caption_area:
            for r in reserved:
                if rects_overlap(rect(r), caption_area):
                    fail(f'{label}.reserved "{r.get("name", "?")}" overlaps timeline.caption_area: move the captions '
                         'or the element before rendering')
        if 'props' in shot and not isinstance(shot['props'], dict):
            fail(f'{label}.props must be an object')
        inputs = shot.get('inputs', [])
        if not (isinstance(inputs, list) and all(nonempty(v) for v in inputs)):
            fail(f'{label}.inputs must be an array of local paths')
        inner_cues = shot.get('inner_cues', {})
        if not (isinstance(inner_cues, dict) and all(isinstance(r, dict) for r in inner_cues.values())):
            fail(f'{label}.inner_cues must map names to time references')
        inner_frames = shot.get('inner_frames', {})
        if not (isinstance(inner_frames, dict) and all(integer(f) for f in inner_frames.values())):
            fail(f'{label}.inner_frames must map names to nonnegative local frames')
        start, duration = shot.get('from_frame'), shot.get('duration_frames')
        if not integer(start) or not integer(duration, 1):
            fail(f'{label}: from_frame/duration_frames must be nonnegative/positive integers')
        else:
            end = start + duration
            if integer(total, 1) and end > total:
                fail(f'{label}: shot extends beyond timeline')
            if shot.get('role') == 'background':
                backgrounds.append((start, end))
        asset = shot.get('asset')
        if asset is not None:
            if not isinstance(asset, dict):
                fail(f'{label}.asset must be an object')
            else:
                # A matching render_key proves the file still fits this shot, so it carries
                # across timeline revisions; without one the file binds to its revision.
                if 'render_key' not in asset:
                    if asset.get('timeline_revision') != revision:
                        fail(f'{label}.asset: stale timeline_revision')
                elif not (isinstance(asset['render_key'], dict) and nonempty(asset['render_key'].get('sha256'))
                          and isinstance(asset['render_key'].get('parts'), dict)):
                    fail(f'{label}.asset.render_key needs sha256 and parts (use plan_tools.py stamp)')
                elif isinstance(inputs, list) and all(nonempty(v) for v in inputs):
                    try:
                        state, reasons, _ = shot_state(plan, shot, root, exclude)
                    except (ValueError, OSError) as exc:
                        fail(f'{label}.inputs: {exc}')
                    else:
                        if state == 'stale':
                            fail(f'{label}.asset is stale, re-render: ' + '; '.join(reasons))
                if type(asset.get('alpha')) is not bool:
                    fail(f'{label}.asset.alpha must be boolean')
                if shot.get('role') == 'background' and asset.get('alpha') is True:
                    fail(f'{label}: background cannot be transparent')
        if ready:
            if shot.get('status') != 'verified':
                fail(f'{label}: shot is not verified')
            if not isinstance(asset, dict):
                fail(f'{label}: verified asset is required')
            else:
                file_check(asset.get('file'), f'{label}.asset.file')

    cursor = 0
    for start, end in sorted(backgrounds):
        if start < cursor:
            fail('background overlap: v1 supports hard cuts only')
        if not has_base and start > cursor:
            fail(f'background coverage gap: frames {cursor}..{start}')
        cursor = max(cursor, end)
    if not has_base and integer(total, 1) and cursor < total:
        fail(f'background coverage gap: frames {cursor}..{total}')

    sfx = plan.get('sfx', [])
    if not isinstance(sfx, list):
        return errors + ['sfx must be an array']
    sfx_ids, audible_shots = set(), set()
    for i, sound in enumerate(sfx):
        label = f'sfx[{i}]'
        if not isinstance(sound, dict):
            fail(f'{label} must be an object')
            continue
        sid = sound.get('id')
        if not nonempty(sid):
            fail(f'{label}.id must be nonempty')
        elif sid in sfx_ids:
            fail(f'duplicate sfx id: {sid}')
        else:
            sfx_ids.add(sid)
        shot_id = sound.get('shot_id')
        shot = ids.get(shot_id) if isinstance(shot_id, str) else None
        if shot is None:
            fail(f'{label}: unknown shot_id')
        else:
            audible_shots.add(shot_id)
            if shot.get('audio_policy') != 'separate':
                fail(f'{label}: sound attached to silent shot')
        if sound.get('timeline_revision') != revision:
            fail(f'{label}: stale timeline_revision')
        offset, duration = sound.get('offset_frames'), sound.get('duration_frames')
        if not integer(offset) or not integer(duration, 1):
            fail(f'{label}: invalid offset/duration')
        elif shot and integer(shot.get('duration_frames'), 1):
            if offset + duration > shot['duration_frames']:
                fail(f'{label}: sound extends beyond shot')
        gain = sound.get('gain')
        if type(gain) not in (int, float) or not 0 <= gain <= 4 or not math.isfinite(gain):
            fail(f'{label}.gain must be finite and in 0..4')
        if ready:
            file_check(sound.get('file'), f'{label}.file')
    for sid, shot in ids.items():
        if shot.get('audio_policy') == 'separate' and sid not in audible_shots:
            fail(f'{sid}: separate audio requested but no SFX provided')
    return errors


def export_manifest(plan, root, source_hash):
    manifest = json.loads(json.dumps(plan, ensure_ascii=False))
    manifest['source_plan_sha256'] = source_hash
    manifest['manifest_kind'] = 'vv-render-handoff-v1'
    fps = manifest['timeline']['fps']
    for key in ('narration', 'base_video'):
        item = manifest.get(key)
        if item and item.get('file'):
            item['file'] = str(local_path(root, item['file']))
    by_id = {s['id']: s for s in manifest['shots']}
    for shot in manifest['shots']:
        shot['start_seconds'] = shot['from_frame'] / fps
        shot['duration_seconds'] = shot['duration_frames'] / fps
        shot['asset']['file'] = str(local_path(root, shot['asset']['file']))
    for sound in manifest.get('sfx', []):
        sound['from_frame'] = by_id[sound['shot_id']]['from_frame'] + sound['offset_frames']
        sound['start_seconds'] = sound['from_frame'] / fps
        sound['duration_seconds'] = sound['duration_frames'] / fps
        sound['file'] = str(local_path(root, sound['file']))
    return manifest


def shots_by_id(plan):
    return {s['id']: s for s in plan.get('shots', []) if isinstance(s, dict) and nonempty(s.get('id'))}


def without_revision(item):
    if not isinstance(item, dict):
        return item
    return {k: v for k, v in item.items() if k != 'timeline_revision'}


def stale_report(plan, root):
    """Which shot files can be reused as they are and which need rendering."""
    exclude = asset_files(plan, root)
    rows = {'fresh': [], 'stale': [], 'needs_render': [], 'unstamped': []}
    for sid, shot in shots_by_id(plan).items():
        state, reasons, _ = shot_state(plan, shot, root, exclude)
        rows[state].append({'id': sid, 'reasons': reasons} if state == 'stale' else sid)
    return rows


def plan_diff(old, new, old_root, new_root):
    """Impact of going from one plan to the next: what to re-render, reuse, or only recomposite."""
    old_shots, new_shots = shots_by_id(old), shots_by_id(new)
    old_exclude, new_exclude = asset_files(old, old_root), asset_files(new, new_root)
    report = {'rerender': [], 'reuse_moved': [], 'unchanged': [], 'unverified': [],
              'added': [], 'removed': sorted(set(old_shots) - set(new_shots)), 'composite': []}
    for sid, shot in new_shots.items():
        prev = old_shots.get(sid)
        state, reasons, current = shot_state(new, shot, new_root, new_exclude)
        if prev is None:
            report['added'].append(sid)
            continue
        if state == 'unstamped':
            # No key from render time: compare plan fields only (file contents are today's on both sides).
            reasons = part_changes(render_parts(old, prev, old_root, old_exclude), current)
            state = 'stale' if reasons else 'unverified'
        if state in ('stale', 'needs_render'):
            report['rerender'].append({'id': sid, 'reasons': reasons})
            continue
        window = [prev.get('from_frame'), prev.get('duration_frames')]
        moved = window != [shot.get('from_frame'), shot.get('duration_frames')]
        if state == 'unverified':
            report['unverified'].append({'id': sid, 'moved': moved,
                                         'note': 'no render_key: source edits are invisible; confirm, or re-render and stamp'})
        elif moved:
            report['reuse_moved'].append({'id': sid, 'from': window,
                                          'to': [shot.get('from_frame'), shot.get('duration_frames')]})
        else:
            report['unchanged'].append(sid)
    for key in ('narration', 'base_video'):
        if without_revision(old.get(key)) != without_revision(new.get(key)):
            report['composite'].append(f'{key} changed')
    if (old.get('timeline') or {}).get('total_frames') != (new.get('timeline') or {}).get('total_frames'):
        report['composite'].append('total_frames changed')
    old_sfx = {s.get('id'): without_revision(s) for s in old.get('sfx', []) if isinstance(s, dict)}
    new_sfx = {s.get('id'): without_revision(s) for s in new.get('sfx', []) if isinstance(s, dict)}
    changed_sfx = sorted(str(k) for k in set(old_sfx) | set(new_sfx) if old_sfx.get(k) != new_sfx.get(k))
    if changed_sfx:
        report['composite'].append('sfx changed: ' + ', '.join(changed_sfx))
    report['recomposite'] = bool(report['rerender'] or report['reuse_moved'] or report['added']
                                 or report['removed'] or report['composite'] or report['unverified'])
    report['summary'] = (f"{len(report['rerender'])} re-render, {len(report['added'])} new, "
                         f"{len(report['reuse_moved'])} reuse (moved), {len(report['unchanged'])} unchanged, "
                         f"{len(report['unverified'])} unverified, {len(report['removed'])} removed")
    return report


def stamp_shots(plan, root, shot_ids):
    """Record the render key of freshly rendered shots; their files then carry across revisions."""
    shots, exclude = shots_by_id(plan), asset_files(plan, root)
    revision = (plan.get('timeline') or {}).get('revision')
    if not nonempty(revision):
        raise ValueError('timeline.revision must be nonempty')
    stamped = []
    for sid in shot_ids:
        shot = shots.get(sid)
        if shot is None:
            raise ValueError(f'unknown shot id: {sid}')
        if not isinstance(shot.get('asset'), dict):
            raise ValueError(f'{sid}: no asset to stamp; render the shot first')
        parts = render_parts(plan, shot, root, exclude)
        shot['asset']['render_key'] = {'sha256': render_key(parts), 'parts': parts}
        shot['asset']['timeline_revision'] = revision
        stamped.append({'id': sid, 'sha256': shot['asset']['render_key']['sha256'],
                        'inputs': len(parts['inputs'])})
    return stamped


def reject_constant(value):
    raise ValueError(f'non-finite JSON constant: {value}')


def read_object(path):
    """Keep the exact bytes for plan hashes and name the input on JSON errors."""
    raw = path.read_bytes()
    try:
        value = json.loads(raw.decode('utf-8-sig'), parse_constant=reject_constant)
    except ValueError as exc:
        raise ValueError(f'{path.name}: {exc}') from exc
    if not isinstance(value, dict):
        raise ValueError(f'{path.name} must be a JSON object')
    return raw, value


# ---------------------------------------------------------------- stills before a composition render

def snapshot_limit(timeline, until):
    """Exclusive end frame of the requested prefix, capped at the end of the film."""
    fps, total = timeline.get('fps'), timeline.get('total_frames')
    if not integer(fps, 1) or not integer(total, 1):
        raise ValueError('timeline.fps and timeline.total_frames are required for snapshot times')
    if until is None:
        return total
    if type(until) not in (int, float) or not math.isfinite(until) or until <= 0:
        raise ValueError('--until must be a positive, finite number of seconds')
    # 0.28 * 25 is just over 7 in binary floats. A preview must not gain the next frame.
    return min(total, math.ceil(Decimal(str(until)) * fps))


def snapshot_times(plan, until=None):
    """Where to take stills before rendering a composition: first and last frame, every shot's start and end with
    0.1 s either side of each join, each shot's middle and each inner cue, and one still a second inside built
    shots longer than LONG_SHOT_S. Built from the plan so that no join is left to memory; `until` (seconds) limits
    the list to a preview's length."""
    timeline = plan.get('timeline') or {}
    limit = snapshot_limit(timeline, until)
    fps = timeline['fps']
    pad = max(1, round(EDGE_PAD_S * fps))
    reasons = {}

    def mark(frame, reason, low=0):
        if low <= frame < limit:
            reasons.setdefault(frame, []).append(reason)

    mark(0, 'first frame')
    mark(limit - 1, 'last frame')
    for shot in plan.get('shots', []):
        if not isinstance(shot, dict):
            continue
        sid, start, duration = shot.get('id'), shot.get('from_frame'), shot.get('duration_frames')
        if not integer(start) or not integer(duration, 1):
            continue
        end = start + duration
        mark(start, f'{sid} start')
        mark(start - pad, f'{sid} start -{EDGE_PAD_S}s')
        mark(start + pad, f'{sid} start +{EDGE_PAD_S}s', start)
        mark(end - 1, f'{sid} end', start)
        mark(end - 1 - pad, f'{sid} end -{EDGE_PAD_S}s', start)
        mark(start + duration // 2, f'{sid} middle', start)
        inner = shot.get('inner_frames') or {}
        if isinstance(inner, dict):
            for name, local in inner.items():
                if integer(local):
                    mark(start + local, f'{sid} {name}', start)
        step = max(1, round(STILL_EVERY_S * fps))
        if shot.get('route') in BUILT_ROUTES and duration > LONG_SHOT_S * fps:
            for local in range(step, duration - 1, step):
                if not any(abs(start + local - f) < pad for f in reasons):
                    mark(start + local, f'{sid} every {STILL_EVERY_S}s', start)
    return [{'frame': f, 't': round(f / fps, 3), 'why': reasons[f]} for f in sorted(reasons)]


def snapshot_record(plan_path, raw, plan, frames_dir=None, until=None):
    """The record preflight reads: the times, the plan they came from and, with frames_dir, whether that folder
    holds at least as many stills taken after the plan was last changed."""
    plan_path = Path(plan_path).resolve()
    times = snapshot_times(plan, until)
    record = {'plan_sha256': hashlib.sha256(raw).hexdigest(), 'plan_content_sha256': plan_content_sha(plan),
              'fps': plan['timeline']['fps'], 'until': until, 'until_frame': times[-1]['frame'] + 1,
              'count': len(times), 'at': ','.join(str(t['t']) for t in times), 'times': times,
              'covered': False, 'frames_dir': None, 'images': 0, 'stale_images': 0}
    if frames_dir is not None:
        folder = Path(frames_dir)
        if not folder.is_absolute():
            # Relative to the plan's folder; a path given relative to the working directory also works.
            folder = plan_path.parent / folder if (plan_path.parent / folder).is_dir() or not folder.is_dir() else folder
        folder = folder.resolve()
        plan_mtime = plan_path.stat().st_mtime
        fresh = stale = 0
        if folder.is_dir():
            for item in folder.rglob('*'):
                if item.is_file() and item.suffix.lower() in IMAGE_EXT:
                    if item.stat().st_mtime >= plan_mtime:
                        fresh += 1
                    else:
                        stale += 1
        record.update(frames_dir=str(folder), images=fresh, stale_images=stale, covered=fresh >= len(times))
    return record


def recorded_limit(record, timeline):
    """Use the shortest evidenced range. Older schedules include the last frame even for a preview."""
    fps = timeline['fps']
    if record.get('fps', fps) != fps:
        return 0
    limits = []
    if 'until_frame' in record:
        if not integer(record['until_frame'], 1):
            return 0
        limits.append(record['until_frame'])
    if record.get('until') is not None:
        limits.append(snapshot_limit(timeline, record['until']))
    if 'times' in record:
        times = record['times']
        if not isinstance(times, list) or not times or not all(
                isinstance(t, dict) and integer(t.get('frame')) for t in times):
            return 0
        frames = [t['frame'] for t in times]
        if min(frames) != 0:
            return 0
        limits.append(max(frames) + 1)
    if record.get('at'):
        # The old comma-separated seconds were rounded to milliseconds.
        frames = [round(float(t) * fps) for t in record['at'].split(',')]
        if min(frames) != 0:
            return 0
        limits.append(max(frames) + 1)
    limit = min(limits, default=0)
    return limit if limit <= timeline['total_frames'] else 0


def snapshot_problem(edit, plan_sha, content_sha=None, *, timeline=None, until=None, report=None):
    """Check the requested prefix, or the entire current timeline by default. Stamping keeps the content hash."""
    record_file = Path(edit) / SNAPSHOT_RECORD
    option = '' if until is None else f' --until {until:g}'
    how = (f'run plan_tools.py snapshots <edit>/visual-plan.json{option}, take a still at every listed time '
           '(hyperframes snapshot --at <record.at>, or your engine\'s still render) into verify/snapshots, look at '
           f'them, then plan_tools.py snapshots <plan>{option} --frames-dir verify/snapshots')
    if not record_file.is_file():
        return f'{SNAPSHOT_RECORD.as_posix()} missing: joins and ends must be looked at as stills before a render; {how}'
    try:
        _, record = read_object(record_file)
    except (OSError, ValueError):
        return f'{SNAPSHOT_RECORD.as_posix()} is unreadable; {how}'
    if record.get('plan_sha256') != plan_sha and not (content_sha and record.get('plan_content_sha256') == content_sha):
        return f'{SNAPSHOT_RECORD.as_posix()} belongs to an older plan: retake the stills, then {how}'
    if record.get('covered') is not True:
        return (f'{SNAPSHOT_RECORD.as_posix()}: {record.get("images", 0)} stills newer than the plan cover '
                f'{record.get("count", "?")} times; {how}')
    if timeline is None:
        try:
            _, plan = read_object(Path(edit) / 'visual-plan.json')
            timeline = plan['timeline']
        except (OSError, ValueError, KeyError):
            return 'visual-plan.json: 无法确定全片范围，请核对计划后重跑 snapshots'
    required = snapshot_limit(timeline, until)
    try:
        covered = recorded_limit(record, timeline)
    except (ValueError, TypeError, OverflowError, AttributeError):
        covered = 0
    if not covered:
        return f'{SNAPSHOT_RECORD.as_posix()} 无法确定截帧范围，请重跑 snapshots'
    if covered < required:
        retry = '去掉 --until，按全片重跑 snapshots' if until is None else f'重跑 snapshots{option}'
        return (f'{SNAPSHOT_RECORD.as_posix()} 这份记录只覆盖到第 {covered / timeline["fps"]:g} 秒，'
                f'请{retry}')
    if report is not None:
        report['snapshots'] = {k: record.get(k) for k in ('count', 'images', 'until', 'frames_dir')}
        report['snapshots'].update(until_frame=covered, required_frames=required)
    return None


def style_check_problems(edit, doc, plan, report):
    """When grid 6 names a main style, the composition renders only after style_tools.py check passed on the current
    plan, or failed with a written waiver (style_tools.py check --waive "<reason>")."""
    grids = doc.get('grids') or {}
    main_style = (grids.get('6') or {}).get('style_choice')
    if not main_style:
        return []
    freedom = (grids.get('9') or {}).get('freedom') or 'L1'
    record = edit / 'verify' / 'style-check.json'
    if not record.is_file():
        return [f'main style {main_style} is set but verify/style-check.json is missing: run '
                'style_tools.py check --edit <edit> --frames <stills> first']
    try:
        _, check = read_object(record)
    except ValueError as exc:
        return [f'verify/style-check.json cannot be read ({exc}): run style_tools.py check --edit <edit> again']
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from style_tools import style_fingerprint, style_rules
    report['style_check'] = {'ok': check.get('ok'), 'freedom': check.get('freedom'), 'waiver': check.get('waiver')}
    try:
        assist, forbidden = style_rules(doc, check.get('cli_assist'), check.get('cli_forbidden', []))
        current = style_fingerprint(plan, freedom, main_style, assist, forbidden, root=check.get('styles_root'))
    except (OSError, ValueError, SystemExit) as exc:
        return [f'verify/style-check.json: cannot verify the current style rules ({exc})']
    if check.get('fingerprint') != current:
        return ['verify/style-check.json: shots, fps, styles, freedom or forbidden words changed after the style check; '
                'run style_tools.py check --edit <edit> again']
    if not check.get('ok') and not (check.get('waiver') or '').strip():
        return ['style check did not pass (see verify/style-check.md): fix the plan, or if the failure is justified run '
                'style_tools.py check --edit <edit> --waive "<reason>" so the reason is on record']
    return []


def add_listen_review(edit, report):
    """Report hear.py status on the current cut. A human listen can satisfy the gate independently."""
    edit = Path(edit).resolve()
    if not (edit / 'edl_voice.json').is_file() or not Path(__file__).with_name('hear.py').is_file():
        return
    try:
        import hear  # optional, and hear itself imports plan_tools
    except ImportError:
        return
    warnings = report.setdefault('warnings', [])
    reminder = '剪点还没有模型听审记录，按试听门交人听'
    try:
        _, offsets, duration = hear.timeline(edit)
        status = hear.status(edit, offsets, duration, edit / 'build' / 'voice_cut.wav')
        missing = len(status['missing'])
        covered = status['total'] - missing
        verdict = status['verdict']
        if verdict == 'issues':
            conclusion = f'有问题 {len(status["findings"])} 条'
            warnings.extend(f'剪点 {item["id"]}，{item["description"]}' for item in status['findings'])
        elif verdict == 'ok':
            conclusion = '已听部分没问题' if missing else '没问题'
        else:
            conclusion = '没听到' if verdict == 'unheard' else '暂无结论'
            warnings.append(reminder)
        match = '有匹配记录' if verdict is not None else '无匹配记录'
        summary = f'当前剪后音轨{match}，覆盖 {covered}/{status["total"]} 个剪点，缺 {missing} 个，{conclusion}'
        report['listen_review'] = {**status, 'matched': verdict is not None, 'covered_count': covered,
                                   'missing_count': missing, 'summary': summary}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        report['listen_review'] = {'summary': '无法核对剪点听审记录', 'error': str(exc)}
        warnings.append(f'无法核对剪点听审记录，请按试听门交人听（{exc}）')


def preflight(edit, data_files=(), until=None):
    """An unsuccessful retry must revoke the previous permission to deliver, even on a parse error."""
    edit = Path(edit).resolve()
    record = edit / 'verify' / 'preflight.json'
    try:
        report = preflight_report(edit, data_files, until)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        report = {'edit': str(edit), 'ok': False, 'errors': [str(exc)]}
    add_listen_review(edit, report)
    if report['ok'] or record.is_file():
        record.parent.mkdir(exist_ok=True)
        record.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def preflight_report(edit, data_files, until=None):
    """Gate before rendering a composition (Remotion / HyperFrames / HTML): the decision record exists,
    visual-plan.json exists and checks, and every composition data file says which plan it was generated from.
    A cut rendered with voice_edit / ffmpeg alone does not need this."""
    errors, report = [], {'edit': str(edit)}
    director_file = edit / 'director.json'
    if not director_file.is_file():
        errors.append('no director.json: run director.py propose (for an existing cut, fill grids 1, 2 and 5 from '
                      'what was cut) and record the mode before rendering a composition')
    else:
        _, doc = read_object(director_file)
        report['mode'] = doc.get('mode')
        tier = ((doc.get('grids') or {}).get('7') or {}).get('visual_tier')
        report['visual_tier'] = tier
        if doc.get('mode') not in ('full-auto', 'semi', 'pro'):
            errors.append('director.json mode must be full-auto, semi or pro')
        if tier in ('plain', 'light'):
            errors.append(f'director.json grid 7 visual_tier is {tier}: the plain and light tiers were removed, '
                          'every film is full now; set it to full (director.py check names the grid)')
        elif tier not in (None, '', 'full'):
            errors.append('director.json grid 7 visual_tier must be full')
    plan_file = edit / 'visual-plan.json'
    if not plan_file.is_file():
        errors.append('no visual-plan.json: the composition must be generated from the picture plan, '
                      'not from a separate shot table')
    else:
        raw, plan = read_object(plan_file)
        report['plan_sha256'] = sha = hashlib.sha256(raw).hexdigest()
        report['plan_content_sha256'] = content_sha = plan_content_sha(plan)
        errors += [f'visual-plan.json: {e}' for e in validate(plan, plan_file.parent)]
        timeline = plan.get('timeline')
        if isinstance(timeline, dict) and integer(timeline.get('fps'), 1) and integer(timeline.get('total_frames'), 1):
            # A preview can use full-film stills. Only the requested range was checked for this render.
            report.update(scope='preview' if until is not None else 'full', until=until,
                          until_frame=snapshot_limit(timeline, until))
            if plan.get('shots'):
                problem = snapshot_problem(edit, sha, content_sha, timeline=timeline, until=until, report=report)
                if problem:
                    errors.append(problem)
        report['data'] = []
        for value in data_files:
            path = Path(value).resolve()
            try:
                recorded = json.loads(path.read_text(encoding='utf-8-sig')).get('source_plan_sha256')
            except (OSError, ValueError, AttributeError) as exc:
                errors.append(f'{value}: cannot read as a JSON object ({exc})')
                continue
            report['data'].append({'file': str(path), 'source_plan_sha256': recorded})
            if recorded not in (sha, content_sha):
                errors.append(f'{value}: source_plan_sha256 {"is missing" if recorded is None else "is stale"}; '
                              'regenerate it from the current visual-plan.json and write the plan hash into it')
        if plan.get('shots') and director_file.is_file():
            errors += style_check_problems(edit, doc, plan, report)
    report.update(ok=not errors, errors=errors)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    check = sub.add_parser('check')
    check.add_argument('plan', type=Path)
    scope = check.add_mutually_exclusive_group()
    scope.add_argument('--ready', action='store_true', help='require verified assets and stills for the full film')
    scope.add_argument('--until', type=float, help='check stills for a preview ending at this second')
    export = sub.add_parser('export')
    export.add_argument('plan', type=Path)
    export.add_argument('--out', type=Path, required=True)
    diff = sub.add_parser('diff', help='impact of a plan revision: which shots to re-render or reuse')
    diff.add_argument('old', type=Path)
    diff.add_argument('plan', type=Path)
    stale = sub.add_parser('stale', help='which shot files still match their render inputs')
    stale.add_argument('plan', type=Path)
    stamp = sub.add_parser('stamp', help='record render keys after rendering shots')
    stamp.add_argument('plan', type=Path)
    stamp.add_argument('--shot', action='append', required=True)
    target = stamp.add_mutually_exclusive_group(required=True)
    target.add_argument('--out', type=Path)
    target.add_argument('--force', action='store_true', help='update the plan in place')
    gate = sub.add_parser('preflight', help='before rendering a composition: decision record, plan, data provenance')
    gate.add_argument('edit', type=Path)
    gate.add_argument('--until', type=float, help='check stills through this second for a preview only, not delivery')
    gate.add_argument('--data', action='append', default=[], type=Path,
                      help='composition data file generated from the plan; must carry source_plan_sha256')
    snaps = sub.add_parser('snapshots', help='still times to look at before a composition render (every join, '
                                             'end and middle); with --frames-dir, record that the stills exist')
    snaps.add_argument('plan', type=Path)
    snaps.add_argument('--until', type=float, help='seconds: only the times inside a preview of this length')
    snaps.add_argument('--frames-dir', type=Path, help='folder holding the stills taken at those times')
    snaps.add_argument('--out', type=Path, help=f'record file (default <plan dir>/{SNAPSHOT_RECORD.as_posix()})')
    args = parser.parse_args(argv)
    if args.command == 'snapshots':
        try:
            plan_path = args.plan.resolve()
            raw, plan = read_object(plan_path)
            record = snapshot_record(plan_path, raw, plan, args.frames_dir, args.until)
            out = args.out or plan_path.parent / SNAPSHOT_RECORD
            out.parent.mkdir(parents=True, exist_ok=True)
            # A derived record: rewritten each run so preflight always sees the latest plan hash.
            out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            ok = record['covered'] or args.frames_dir is None
            summary = {k: record[k] for k in ('count', 'at', 'covered', 'images', 'stale_images', 'frames_dir',
                                               'until', 'until_frame')}
            print(json.dumps({'ok': ok, 'record': str(out), **summary,
                              'times': [f'{t["t"]} {"; ".join(t["why"])}' for t in record['times']]},
                             ensure_ascii=False, indent=2))
            return 0 if ok else 1
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(json.dumps({'ok': False, 'errors': [str(exc)]}, ensure_ascii=False))
            return 1
    if args.command == 'preflight':
        try:
            report = preflight(args.edit, args.data, args.until)
        except (OSError, ValueError, TypeError) as exc:
            report = {'ok': False, 'errors': [str(exc)]}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['ok'] else 1
    try:
        plan_path = args.plan.resolve()
        raw = plan_path.read_bytes()
        plan = json.loads(raw.decode('utf-8-sig'), parse_constant=reject_constant)
        if args.command == 'diff':
            old_path = args.old.resolve()
            old = json.loads(old_path.read_text(encoding='utf-8-sig'), parse_constant=reject_constant)
            result = plan_diff(old, plan, old_path.parent, plan_path.parent)
            print(json.dumps({'ok': True, **result}, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'stale':
            print(json.dumps({'ok': True, **stale_report(plan, plan_path.parent)}, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'stamp':
            stamped = stamp_shots(plan, plan_path.parent, args.shot)
            out = plan_path if args.force else args.out
            times = plan_path.stat()
            # --out creates a new file only; --force is the explicit in-place update.
            with out.open('w' if args.force else 'x', encoding='utf-8') as stream:
                json.dump(plan, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write('\n')
            if args.force:
                # Render keys are bookkeeping, not a plan change: keep the old modified time so stills taken
                # before the stamp still count as newer than the plan.
                os.utime(plan_path, ns=(times.st_atime_ns, times.st_mtime_ns))
            print(json.dumps({'ok': True, 'stamped': stamped, 'out': str(out)}, ensure_ascii=False, indent=2))
            return 0
        ready = args.command == 'export' or args.ready
        errors = validate(plan, plan_path.parent, ready)
        report = {'ok': True, 'stage': 'ready-structure' if ready else 'draft-structure',
                  'media_verified_by_tool': False}
        if (args.command == 'check' and (ready or args.until is not None) and isinstance(plan, dict)
                and plan.get('shots') and isinstance(plan.get('timeline'), dict)):
            problem = snapshot_problem(plan_path.parent, hashlib.sha256(raw).hexdigest(), plan_content_sha(plan),
                                       timeline=plan['timeline'], until=args.until, report=report)
            if problem:
                errors.append(problem)
        if errors:
            print(json.dumps({'ok': False, 'errors': errors}, ensure_ascii=False, indent=2))
            return 1
        if args.command == 'export':
            manifest = export_manifest(plan, plan_path.parent, hashlib.sha256(raw).hexdigest())
            # Exclusive creation: never replace an existing plan, manifest, or media file.
            with args.out.open('x', encoding='utf-8') as stream:
                json.dump(manifest, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write('\n')
        print(json.dumps(report, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({'ok': False, 'errors': [str(exc)]}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    sys.exit(main())
