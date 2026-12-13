#!/usr/bin/env python3
"""Send short local audio windows to a listener and log cut reviews.

For each BEGIN / END pair, forward the single data: line as audio, the labels
as text. A successful decode says nothing about what the listener received.
"""
import argparse
from array import array
import base64
from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import random
import shlex
import subprocess
import sys
import tempfile
import wave

from plan_tools import file_digest, local_path
import voice_edit as ve


RATE = 24000
REVIEW = Path('verify') / 'listen_review.json'
VERDICTS = {'ok': '没问题', 'issues': '有问题', 'unheard': '没听到'}


def wav_bytes(pcm, rate=RATE):
    # A pipe from ffmpeg -f wav may have unknown RIFF and data lengths.
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setparams((1, 2, rate, 0, 'NONE', ''))
        w.writeframes(pcm)
    return out.getvalue()


def emit(pcm, **label):
    tag = json.dumps(label, ensure_ascii=False)
    print('BEGIN', tag)
    print('data:audio/wav;base64,' + base64.b64encode(wav_bytes(pcm)).decode('ascii'))
    print('END', tag)


def probe_sound(seed):
    rng = random.Random(seed)
    knocks = rng.randint(3, 6)
    frequencies = {'低': 260, '中': 620, '高': 1480}
    pitches = list(frequencies)
    rng.shuffle(pitches)
    samples = array('h', [0]) * (6 * RATE)

    def tone(start, seconds, freq, decay):
        offset = round(start * RATE)
        for i in range(round(seconds * RATE)):
            t = i / RATE
            envelope = min(1, t * 300, (seconds - t) * 30) * math.exp(-decay * t)
            phase = math.tau * freq * t
            samples[offset + i] = round(15000 * envelope * (math.sin(phase) + 0.2 * math.sin(2.4 * phase)))

    at = 0.22
    for _ in range(knocks):
        tone(at, 0.16, 420, 32)
        at += rng.uniform(0.37, 0.58)
    for n, pitch in enumerate(pitches):
        tone(3.65 + n * 0.75, 0.54, frequencies[pitch], 0.5)
    if sys.byteorder != 'little':
        samples.byteswap()
    return samples.tobytes(), {'knocks': knocks, 'pitches': pitches}


def decode(path, start, end):
    if not (0 <= start < end and math.isfinite(end)):
        raise ValueError(f'{path}: require 0 <= start < end, got {start}..{end}')
    if not path.is_file():
        raise FileNotFoundError(f'audio file not found: {path}')
    cmd = [ve.ffmpeg(), '-nostdin', '-v', 'error', '-protocol_whitelist', 'file,pipe',
           '-ss', f'{start:.6f}', '-i', str(path.resolve()), '-t', f'{end - start:.6f}',
           '-map', '0:a:0', '-ac', '1', '-ar', str(RATE), '-f', 's16le', '-']
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode or not result.stdout:
        detail = result.stderr.decode('utf-8', 'replace').strip() or 'no audio samples'
        raise ValueError(f'{path} [{start}, {end}]: {detail}')
    return result.stdout


def read_json(path, raw=None):
    try:
        data = path.read_bytes() if raw is None else raw
        return json.loads(data.decode('utf-8-sig'))
    except ValueError as exc:
        raise ValueError(f'{path}: {exc}') from exc


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def timeline(edit):
    path = edit / 'edl_voice.json'
    edl = read_json(path)
    if not isinstance(edl, dict) or not isinstance(edl.get('segments'), list) or not edl['segments']:
        raise ValueError(f'{path}: need a nonempty segments array')
    fps = edl.get('fps', 30)
    if not number(fps) or fps <= 0:
        raise ValueError(f'{path}: invalid fps {fps}')
    for i, seg in enumerate(edl['segments']):
        if not (isinstance(seg, dict) and number(seg.get('start')) and number(seg.get('end'))
                and 0 <= seg['start'] < seg['end']):
            raise ValueError(f'{path}: segments[{i}] requires 0 <= start < end')
    # Same frame rounding as render. Include pause joins and keep adjacent IDs separate.
    offsets, total = ve.segment_offsets(edl)
    return edl, [round(t, 6) for t in offsets], round(total, 6)


def select_ids(value, count):
    if value is None:
        return list(range(1, count + 1))
    try:
        ids = [int(x) for x in value.split(',')]
    except ValueError:
        raise ValueError(f'--ids {value}: expected comma-separated cut numbers') from None
    if len(set(ids)) != len(ids) or any(i < 1 or i > count for i in ids):
        raise ValueError(f'--ids {value}: use distinct internal cuts in 1..{count}')
    return ids


def cut_group(edl, offsets, total, i, pad, audio, with_source):
    def window(kind, source, at, limit):
        return {'id': i, 'kind': kind, 'source': source, 'at': round(at, 6),
                'start': round(max(0, at - pad), 6), 'end': round(min(limit, at + pad), 6)}

    group = [window('cut', audio, offsets[i], total)]
    if with_source:
        # Listen around each original edge, even across a change of source or a long deletion.
        for side, index in (('left', i - 1), ('right', i)):
            seg = edl['segments'][index]
            name = seg.get('source')
            sources = edl.get('sources')
            if not (isinstance(name, str) and isinstance(sources, dict) and isinstance(sources.get(name), str)):
                raise ValueError(f'edl_voice.json: segments[{index}].source {name!r} missing from sources')
            at = seg['start']
            if side == 'left':
                fps = edl.get('fps', 30)
                at += ve.frames_of(seg, fps) / fps
            group.append(window(side, sources[name], at, math.inf))
    return group


def first_batch(args, edl, offsets, total):
    if not math.isfinite(args.pad) or args.pad < 1 / RATE:
        raise ValueError('--pad must be finite and at least one sample')
    if not math.isfinite(args.max_seconds) or args.max_seconds <= 0:
        raise ValueError('--max-seconds must be finite and positive')
    ids = select_ids(args.ids, len(offsets) - 1)
    batch, seconds = [], 0
    for n, i in enumerate(ids):
        group = cut_group(edl, offsets, total, i, args.pad, args.audio, args.with_source)
        cost = sum(w['end'] - w['start'] for w in group)
        if seconds + cost > args.max_seconds + 1e-9:
            if not batch:
                raise ValueError(f'cut {i} needs {cost:g}s including comparisons; '
                                 'raise --max-seconds or reduce --pad')
            return batch, ids[n:]
        batch.extend(group)
        seconds += cost
    return batch, []


def next_command(args, remaining):
    cmd = ['python', __file__, 'cuts', str(args.edit), '--ids', ','.join(map(str, remaining)),
           '--audio', args.audio, '--pad', str(args.pad), '--max-seconds', str(args.max_seconds)]
    if args.with_source:
        cmd.append('--with-source')
    if args.save_dir:
        cmd += ['--save-dir', str(args.save_dir)]
    if os.name == 'nt':  # PowerShell single quotes (including apostrophes in file names).
        return ' '.join("'" + s.replace("'", "''") + "'" if shlex.quote(s) != s else s for s in cmd)
    return shlex.join(cmd)


def send_cuts(args, edl, offsets, total):
    windows, remaining = first_batch(args, edl, offsets, total)
    if not windows:
        print('无内部剪点')
        return
    if args.save_dir:
        path = args.save_dir / f'cuts-{windows[0]["id"]}-{windows[-1]["id"]}.json'
        if path.exists() and not args.force:
            raise FileExistsError(f'{path} exists; choose a new --save-dir or pass --force')
    digests = {}
    for w in windows:
        media = local_path(args.edit, w['source'])
        if args.save_dir:
            if media not in digests:
                digests[media] = file_digest(media)
            w['sha256'] = digests[media]
        pcm = decode(media, w['start'], w['end'])
        actual_end = round(w['start'] + len(pcm) / (2 * RATE), 6)
        if w['kind'] == 'cut' and actual_end < w['end'] - 1 / RATE:
            raise ValueError(f'{media}: cut {w["id"]} ends at {actual_end}s, expected {w["end"]}s')
        w['end'] = actual_end
        emit(pcm, **w)
    if args.save_dir:
        path.parent.mkdir(parents=True, exist_ok=True)
        ve.write_out(path, json.dumps(windows, ensure_ascii=False, indent=2) + '\n', args.force)
        print('BATCH', path)
    if remaining:
        print('NEXT', next_command(args, remaining))


def covers_join(w, offsets, total, sha):
    """Only a cut-track window straddling the corresponding *current* join counts."""
    return (isinstance(w, dict) and w.get('kind') == 'cut' and w.get('sha256') == sha
            and type(w.get('id')) is int and 0 < w['id'] < len(offsets)
            and w.get('at') == offsets[w['id']] and number(w.get('start')) and number(w.get('end'))
            and 0 <= w['start'] < w['at'] < w['end'] <= total + 1 / RATE)


def read_batches(args, offsets, total, sha):
    windows = []
    digests = {local_path(args.edit, args.audio): sha}
    for path in args.batch:
        batch = read_json(path)
        if not isinstance(batch, list) or not batch:
            raise ValueError(f'{path}: expected windows from cuts --save-dir')
        ids = {w['id'] for w in batch if covers_join(w, offsets, total, sha)}
        for i, w in enumerate(batch):
            where = f'{path}: window {i + 1}'
            if not (isinstance(w, dict) and w.get('kind') in ('cut', 'left', 'right')
                    and type(w.get('id')) is int and number(w.get('start')) and number(w.get('end'))
                    and 0 <= w['start'] < w['end'] and isinstance(w.get('source'), str)):
                raise ValueError(f'{where}: invalid kind, id, source or time range')
            source = local_path(args.edit, w['source'])
            if source not in digests:
                digests[source] = file_digest(source)
            if w.get('sha256') != digests[source] or (w['kind'] == 'cut' and w['sha256'] != sha):
                raise ValueError(f'{where}: {source} sha256 changed; rerun cuts')
            if w['id'] not in ids or (w['kind'] == 'cut' and not covers_join(w, offsets, total, sha)):
                raise ValueError(f'{where}: missing or stale cut {w["id"]} in edl_voice.json; rerun cuts')
        windows.extend(batch)
    return windows


def history(path):
    raw = path.read_bytes() if path.exists() else b'[]'
    rows = read_json(path, raw)
    if not isinstance(rows, list):
        raise ValueError(f'{path}: expected an array of review records')
    for i, row in enumerate(rows):
        if not (isinstance(row, dict) and isinstance(row.get('windows'), list)
                and isinstance(row.get('verdict'), str) and row['verdict'] in VERDICTS
                and isinstance(row.get('findings'), list)):
            raise ValueError(f'{path}: record {i + 1} has invalid windows, verdict or findings')
    return rows, raw


def append_review(path, row):
    # Keep a valid JSON array even if writing the new version is interrupted.
    path.parent.mkdir(parents=True, exist_ok=True)
    rows, raw = history(path)
    # Copy earlier entries byte for byte, replacing only the array's closing bracket.
    prefix = raw.rstrip()[:-1].rstrip() + b',' if rows else b'['
    encoded = json.dumps(row, ensure_ascii=False).encode('utf-8')
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(prefix + b'\n' + encoded + b'\n]\n')
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def record(args, offsets, total, sha):
    if (args.verdict == 'issues') != bool(args.finding):
        raise ValueError('use --finding "ID:description" once per issue with --verdict issues only')
    if args.verdict != 'unheard' and not args.batch:
        raise ValueError('a heard verdict needs --batch from cuts --save-dir')
    if not args.channel.strip():
        raise ValueError('--channel cannot be blank')
    windows = read_batches(args, offsets, total, sha)
    ids = {w['id'] for w in windows if w['kind'] == 'cut'}
    findings = []
    for item in args.finding:
        key, _, desc = item.partition(':')
        if not key.isdecimal() or int(key) not in ids or not desc.strip():
            raise ValueError(f'--finding {item!r}: expected a reviewed cut ID and a description, e.g. 2:断字')
        findings.append({'id': int(key), 'description': desc.strip()})
    row = {'time': datetime.now(timezone.utc).isoformat(),
           'heard_by': {k: getattr(args, k).strip() or 'unknown' for k in ('host', 'runner', 'model')},
           'channel': args.channel, 'audio': args.audio, 'audio_sha256': sha,
           'windows': windows, 'verdict': args.verdict, 'findings': findings}
    path = args.edit / REVIEW
    append_review(path, row)
    print(f'{path}  {VERDICTS[args.verdict]}')


def status(edit, offsets, total, audio):
    expected = set(range(1, len(offsets)))
    if not audio.is_file():
        return {'audio_sha256': None, 'total': len(expected), 'covered': False, 'missing': sorted(expected),
                'verdict': None, 'findings': [], 'error': f'未找到剪后音轨 {audio}'}
    sha = file_digest(audio)
    missing, verdict, findings = expected, None, []
    # One review must stand on its own. Prefer the most complete, then the newest.
    rows, _ = history(edit / REVIEW)
    for row in rows:
        if row.get('audio_sha256') != sha:
            continue
        if row['verdict'] == 'unheard':
            if verdict is None:
                verdict = 'unheard'
            continue
        heard = {w['id'] for w in row['windows'] if covers_join(w, offsets, total, sha)}
        if not heard:
            continue
        gaps = expected - heard
        if len(gaps) <= len(missing):
            missing, verdict, findings = gaps, row['verdict'], row['findings']
        elif row['verdict'] == 'issues':
            # A later spot check can flag a problem even after a full clean review.
            verdict = 'issues'
            findings.extend(row['findings'])
    return {'audio_sha256': sha, 'total': len(expected), 'covered': bool(expected) and not missing,
            'missing': sorted(missing), 'verdict': verdict, 'findings': findings}


def format_missing(ids):
    ranges = []
    for i in ids:
        if ranges and i == ranges[-1][1] + 1:
            ranges[-1][1] = i
        else:
            ranges.append([i, i])
    return ', '.join(str(a) if a == b else f'{a}–{b}' for a, b in ranges) or '无'


def report_status(result, as_json):
    if as_json:
        print(json.dumps(result, ensure_ascii=False))
        return
    missing = format_missing(result['missing'])
    if 'error' in result:
        print(f'{result["error"]}，缺 {missing}')
    elif not result['total']:
        print('无内部剪点')
    else:
        coverage = '已覆盖' if result['covered'] else '未覆盖全部'
        verdict = VERDICTS.get(result['verdict'], '无匹配记录')
        print(f'当前音轨{coverage}（共 {result["total"]} 个内部剪点），缺 {missing}，{verdict}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('probe', help='count knocks and identify three pitches before opening the answer')
    p.add_argument('--answer', type=Path, required=True)
    p.add_argument('--seed', type=int)
    p.add_argument('--force', action='store_true', help='replace an existing answer file')
    p = sub.add_parser('window', help='listen to a local media file between two times in seconds')
    p.add_argument('media', type=Path)
    p.add_argument('--start', type=float, required=True)
    p.add_argument('--end', type=float, required=True)
    cuts = sub.add_parser('cuts', help='send one batch of internal joins, including pause joins')
    review = sub.add_parser('record', help='append a listen review for the current cut')
    check = sub.add_parser('status', help='check whether one review covers all current joins')
    for p in (cuts, review, check):
        p.add_argument('edit', type=Path, help='project edit directory containing edl_voice.json')
        p.add_argument('--audio', default='build/voice_cut.wav', help='cut audio, relative to edit or absolute')
    cuts.add_argument('--ids', help='1-based cut numbers, e.g. 1,3,5 (default: all)')
    cuts.add_argument('--pad', type=float, default=2, help='context on each side in seconds (default: 2)')
    cuts.add_argument('--with-source', action='store_true', help='also listen around both source edges')
    cuts.add_argument('--max-seconds', type=float, default=12, help='batch budget including comparisons (default: 12)')
    cuts.add_argument('--save-dir', type=Path, help='save this batch of windows and file hashes here for record')
    cuts.add_argument('--force', action='store_true', help='replace an existing batch file')
    review.add_argument('--batch', nargs='+', type=Path, default=[], help='one or more batch files actually heard')
    for name in ('host', 'runner', 'model'):
        review.add_argument('--' + name, default='unknown')
    review.add_argument('--channel', required=True, help='actual listening channel or attempted channel')
    review.add_argument('--verdict', choices=VERDICTS, required=True)
    review.add_argument('--finding', action='append', default=[], help='ID:description, repeat for each issue')
    check.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.command == 'probe':
            if args.answer.exists() and not args.force:
                raise FileExistsError(f'{args.answer} exists; choose a new --answer or pass --force')
            pcm, answer = probe_sound(args.seed)
            args.answer.parent.mkdir(parents=True, exist_ok=True)
            ve.write_out(args.answer, json.dumps(answer, ensure_ascii=False) + '\n', args.force)
            emit(pcm, kind='probe', id=1, source='synthetic', start=0, end=len(pcm) / (2 * RATE))
        elif args.command == 'window':
            pcm = decode(args.media, args.start, args.end)
            emit(pcm, kind='window', id=1, source=str(args.media), start=args.start,
                 end=round(args.start + len(pcm) / (2 * RATE), 6))
        else:
            edl, offsets, total = timeline(args.edit)
            if args.command == 'cuts':
                send_cuts(args, edl, offsets, total)
            elif args.command == 'record':
                record(args, offsets, total, file_digest(local_path(args.edit, args.audio)))
            else:
                report_status(status(args.edit, offsets, total, local_path(args.edit, args.audio)), args.json)
        return 0
    except (ValueError, OSError) as exc:
        print(f'hear: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
