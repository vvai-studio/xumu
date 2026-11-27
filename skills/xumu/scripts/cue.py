#!/usr/bin/env python3
"""Resolve "which sentence / section + offset" time references into programme seconds and frames.

Reads from an edit directory:
  cue_chars.json  per-character times in the cut voice timeline   (voice_edit.py cues)
  sections.json   section spans in the cut voice timeline         (voice_edit.py cues)
  timing.json     optional: fps and material inserted between voice sections (openings, montages)

timing.json:
  {"fps": 30, "inserts": [{"id": "montage", "after_section": "O1", "frames": 588}], "tail_frames": 18}
An insert pushes every later voice moment back by its length, so references never need hand-shifting.

Reference forms (JSON objects; "offset" in seconds is optional everywhere):
  {"cue": "跟地图", "section": "B09"}            first char of the text, searched inside the section
  {"cue": "跟地图", "edge": "end", "occurrence": 2}  end of the last char; 2nd match
  {"section": "B02", "edge": "start" | "end"}
  {"insert": "montage", "edge": "start" | "end"}
  {"clip": "c0103", "edge": "start" | "end"}      a footage clip in the rough cut (edl_footage.json, footage.py render)
  {"beat": 12}  /  {"beat_near": 12.3}            the 12th beat (0-based) / the beat nearest 12.3 s (beats.json)
  {"at": 0.0}                                     absolute programme seconds (titles, programme start)
  {"stress": "B03"} / {"stress": "B03.2"}         the stressed character (loudest moment) of a section / sentence
  {"pause_after": "B03.2", "edge": "start"|"end"} the pause after a sentence: its last char ends / next sentence starts
    (stress and pause_after need rhythm.json, written by `rhythm`)

`rhythm --audio <cut>` measures every sentence of the cut voice (speech rate, loudness, the stressed character,
the pause after it) and suggests the window for the 10-second sample; it writes rhythm.json and 节奏总览.md.

cue_chars.json / sections.json are optional: a footage-driven film with no narration anchors on clips and beats.

Shots in visual-plan.json may carry  "anchor": {"start": <ref>, "end": <ref>}  or  {"start": <ref>, "frames": N};
`sync` recomputes from_frame / duration_frames from anchors after any re-edit.
Events inside a shot that follow words go in  "inner_cues": {"<name>": <ref>};  `sync` writes them as
"inner_frames" relative to the shot start, so the shot's code and its render key see the same numbers.
"""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):   # Windows pipes default to the ANSI code page; the agent reads UTF-8
    if hasattr(_stream, 'reconfigure'):
        try:
            _stream.reconfigure(encoding='utf-8', errors='replace')
        except (ValueError, OSError):
            pass

PUNCT = set('，。？！、：；,.?!:;-—…（）()“”‘’"\' 「」《》')


class Timing:
    def __init__(self, edit_dir):
        edit_dir = Path(edit_dir)
        chars_path, sections_path = edit_dir / 'cue_chars.json', edit_dir / 'sections.json'
        self.chars = json.loads(chars_path.read_text(encoding='utf-8')) if chars_path.exists() else []
        self.sections = ({s['id']: s for s in json.loads(sections_path.read_text(encoding='utf-8'))}
                         if sections_path.exists() else {})
        edl_path, beats_path = edit_dir / 'edl_footage.json', edit_dir / 'beats.json'
        edl = json.loads(edl_path.read_text(encoding='utf-8')) if edl_path.exists() else {}
        self.clips = {c['id']: c for c in edl.get('clips', [])}
        self.beats = json.loads(beats_path.read_text(encoding='utf-8')).get('times', []) if beats_path.exists() else []
        if not self.chars and not self.clips:
            raise ValueError('nothing to anchor on: no cue_chars.json / sections.json and no edl_footage.json')
        config_path = edit_dir / 'timing.json'
        config = json.loads(config_path.read_text(encoding='utf-8')) if config_path.exists() else {}
        self.fps = config.get('fps', 30)
        self.tail = config.get('tail_frames', 0) / self.fps
        self.inserts = []
        for item in config.get('inserts', []):
            if 'after_section' in item:
                position = self.sections[item['after_section']]['end']
            elif 'before_section' in item:
                position = self.sections[item['before_section']]['start']
            else:
                position = float(item['at_voice'])
            self.inserts.append({'id': item['id'], 'voice_at': position, 'seconds': item['frames'] / self.fps})
        self.inserts.sort(key=lambda i: i['voice_at'])
        rhythm_path = edit_dir / 'rhythm.json'
        rhythm = json.loads(rhythm_path.read_text(encoding='utf-8')) if rhythm_path.exists() else {}
        self.rhythm = {u['id']: u for u in rhythm.get('sentences', [])}
        self.index = [k for k, c in enumerate(self.chars) if c['c'] not in PUNCT]
        self.text = ''.join(self.chars[k]['c'] for k in self.index)
        self.warnings = []

    # ---------------------------------------------------------------- voice time -> programme time
    def programme(self, voice_t):
        shift = sum(i['seconds'] for i in self.inserts if voice_t >= i['voice_at'] - 1e-6)
        return voice_t + shift

    def voice_end(self):
        return max((s['end'] for s in self.sections.values()), default=0.0)

    def total(self):
        """Programme length: voice end plus inserts (or the last footage clip's end), plus the tail."""
        clips_end = max((c['end'] for c in self.clips.values()), default=0.0)
        return max(self.programme(self.voice_end()), clips_end) + self.tail

    # ---------------------------------------------------------------- references
    def _section_bounds(self, section):
        if section not in self.sections:
            raise ValueError(f'unknown section: {section}')
        positions = [n for n, k in enumerate(self.index) if self.chars[k]['sec'] == section]
        if not positions:
            raise ValueError(f'section has no characters: {section}')
        return positions[0], positions[-1] + 1

    def _find(self, text, section=None, occurrence=1):
        lo, hi = self._section_bounds(section) if section else (0, len(self.text))
        query = ''.join(c for c in text if c not in PUNCT)
        if not query:
            raise ValueError('empty cue text')
        # Prefix fallback stops at two characters; a one-character cue still matches exactly.
        for length in range(len(query), min(len(query), 2) - 1, -1):
            probe, start, hits = query[:length], lo, 0
            while True:
                i = self.text.find(probe, start, hi + length - 1)
                if i < 0 or i >= hi:
                    break
                hits += 1
                if hits == occurrence:
                    if length < len(query):
                        self.warnings.append(f'cue "{text}" matched only its prefix "{probe}"')
                    return i, i + length - 1
                start = i + 1
        where = f' in {section}' if section else ''
        raise ValueError(f'cue not found{where}: {text}')

    def seconds(self, ref):
        if not isinstance(ref, dict):
            raise ValueError(f'reference must be an object: {ref!r}')
        offset = float(ref.get('offset', 0.0))
        edge = ref.get('edge', 'start')
        if edge not in ('start', 'end'):
            raise ValueError(f'edge must be start or end: {ref!r}')
        if 'cue' in ref:
            first, last = self._find(ref['cue'], ref.get('section'), int(ref.get('occurrence', 1)))
            char = self.chars[self.index[first if edge == 'start' else last]]
            voice_t = char['t'] if edge == 'start' else char.get('e', char['t'])
            base = self.programme(voice_t)
        elif 'section' in ref:
            span = self.sections.get(ref['section'])
            if span is None:
                raise ValueError(f'unknown section: {ref["section"]}')
            base = self.programme(span[edge]) if edge == 'start' else self._end_before_inserts(span['end'])
        elif 'stress' in ref:
            base = self.programme(self._rhythm_unit(ref['stress'], strongest=True)['stress']['t'])
        elif 'pause_after' in ref:
            unit = self._rhythm_unit(ref['pause_after'])
            base = self.programme(unit['end'] if edge == 'start' else unit['end'] + unit['pause_after'])
        elif 'insert' in ref:
            base = self._insert_edge(ref['insert'], edge)
        elif 'clip' in ref:
            clip = self.clips.get(ref['clip'])
            if clip is None:
                raise ValueError(f'unknown clip: {ref["clip"]} (run footage.py render first)')
            base = clip['start'] if edge == 'start' else clip['end']
        elif 'beat' in ref or 'beat_near' in ref:
            if not self.beats:
                raise ValueError('no beats.json (run footage.py beats first)')
            if 'beat' in ref:
                index = int(ref['beat'])
                if not 0 <= index < len(self.beats):
                    raise ValueError(f'beat {index} out of range 0..{len(self.beats) - 1}')
            else:
                target = float(ref['beat_near'])
                index = min(range(len(self.beats)), key=lambda k: abs(self.beats[k] - target))
            base = self.beats[index]
        elif 'at' in ref:
            base = float(ref['at'])
        else:
            raise ValueError(f'reference needs cue, section, stress, pause_after, insert, clip, beat or at: {ref!r}')
        return round(base + offset, 4)

    def _rhythm_unit(self, unit_id, strongest=False):
        """A sentence from rhythm.json by id ("B03.2"); with strongest, a section id ("B03") picks its loudest sentence."""
        if not self.rhythm:
            raise ValueError('no rhythm.json (run cue.py rhythm --audio <cut> first)')
        if unit_id in self.rhythm:
            return self.rhythm[unit_id]
        members = [u for u in self.rhythm.values() if u['section'] == unit_id]
        if not members or not strongest:
            raise ValueError(f'unknown sentence in rhythm.json: {unit_id}')
        return max(members, key=lambda u: u['stress']['peak_db'])

    def _end_before_inserts(self, voice_t):
        """A section end stays before material inserted right after it."""
        shift = sum(i['seconds'] for i in self.inserts if voice_t > i['voice_at'] + 1e-6)
        return voice_t + shift

    def _insert_edge(self, insert_id, edge):
        for item in self.inserts:
            if item['id'] == insert_id:
                start = self._end_before_inserts(item['voice_at'])
                start += sum(i['seconds'] for i in self.inserts
                             if abs(i['voice_at'] - item['voice_at']) < 1e-6 and self.inserts.index(i) < self.inserts.index(item))
                return start if edge == 'start' else start + item['seconds']
        raise ValueError(f'unknown insert: {insert_id}')

    def frame(self, ref):
        return round(self.seconds(ref) * self.fps)


BREAKS = set('。？！?!；;…，,、：:')      # a phrase ends at sentence or clause punctuation
SR = 16000
HOP = SR // 100                 # 10 ms frames
LONG_PAUSE = 0.6                # seconds: a breath the picture can use
GAP_BREAK = 0.35                # an unpunctuated gap this long also ends a phrase
MIN_CHARS = 3                   # shorter phrases join the one before them
LOUD_MARGIN_DB = 1.5            # "响" needs this much above the median, not just the top quarter
SLOW_FACTOR = 0.75              # "慢" needs this far below the median rate
SLOW_MIN_S = 1.0                # shorter phrases have no reliable rate
SAMPLE_MAX_S = 15.0             # the sample window plus one appended phrase never runs longer than this
# Function words carry no stress even when they are the loudest syllable.
WEAK = set('的了个就也一是在这那呢啊吧吗嘛么们和与及或把被给让而又都还很再才着过得地之其然后呃嗯哦哈')


def split_sentences(timing):
    """Phrases of the cut voice: split at sentence and clause punctuation, at unpunctuated gaps of
    GAP_BREAK seconds and at section changes; phrases under MIN_CHARS join the previous one."""
    groups, current, last_end = [], [], None
    for k, char in enumerate(timing.chars):
        spoken = char['c'] not in PUNCT
        if current and (char.get('sec') != timing.chars[current[-1]].get('sec') or
                        (spoken and last_end is not None and char['t'] - last_end >= GAP_BREAK)):
            groups.append(current)
            current = []
        current.append(k)
        if spoken:
            last_end = char.get('e', char['t'])
        if char['c'] in BREAKS:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    merged = []
    for keys in groups:
        spoken = [k for k in keys if timing.chars[k]['c'] not in PUNCT]
        if not spoken:
            if merged:
                merged[-1]['all'] += keys
            continue
        section = timing.chars[spoken[0]].get('sec')
        if merged and len(spoken) < MIN_CHARS and merged[-1]['section'] == section:
            merged[-1]['keys'] += spoken
            merged[-1]['all'] += keys
            continue
        merged.append({'section': section, 'keys': spoken, 'all': list(keys)})
    out, order = [], {}
    for m in merged:
        order[m['section']] = order.get(m['section'], 0) + 1
        out.append({'id': f"{m['section']}.{order[m['section']]}", 'section': m['section'], 'keys': m['keys'],
                    'text': ''.join(timing.chars[k]['c'] for k in m['all']).strip()})
    return out


def is_word_char(ch):
    return ch.isascii() and ch.isalnum()


def _db(value):
    import math
    return 20 * math.log10(max(float(value), 1e-6) / 32768.0)


def analyze_rhythm(timing, samples, sample_seconds=10.0):
    """Per-sentence rate, loudness, stressed character and pause; plus a suggested sample window.

    samples: mono float array at 16 kHz on the cut voice timeline (the same seconds as cue_chars.json).
    """
    import numpy as np
    units = split_sentences(timing)
    if not units:
        raise ValueError('no spoken characters in cue_chars.json')
    n = len(samples) // HOP
    frames = np.sqrt(np.mean(samples[:n * HOP].reshape(n, HOP) ** 2, axis=1)) if n else np.zeros(0)
    smooth = np.convolve(frames, np.ones(5) / 5, mode='same') if len(frames) >= 5 else frames
    rows = []
    for u in units:
        chars = [timing.chars[k] for k in u['keys']]
        start, end = chars[0]['t'], chars[-1].get('e', chars[-1]['t'])
        dur = max(end - start, 0.01)
        i0 = int(start * 100)
        i1 = max(int(end * 100), i0 + 1)
        seg = frames[i0:i1]
        mean = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0

        # A run of ASCII letters or digits ("2000", "AI") is one stress unit, so a date never stresses a lone "2".
        tokens = []
        for c in chars:
            if is_word_char(c['c']) and tokens and is_word_char(tokens[-1][-1]['c']):
                tokens[-1].append(c)
            else:
                tokens.append([c])

        def loudness(tok):
            best = 0.0
            for c in tok:
                a = int(c['t'] * 100)
                part = smooth[a:max(int(c.get('e', c['t']) * 100), a + 1)]
                best = max(best, float(part.max()) if len(part) else 0.0)
            return best
        strong = [tk for tk in tokens if not (len(tk) == 1 and tk[0]['c'] in WEAK)] or tokens
        tok = max(strong, key=loudness)
        stress = dict(tok[0], c=''.join(c['c'] for c in tok))
        peak, peak_t = loudness(tok), stress['t']
        rows.append({'id': u['id'], 'section': u['section'], 'text': u['text'],
                     'start': round(start, 3), 'end': round(end, 3), 'seconds': round(dur, 3),
                     'chars': len(chars), 'chars_per_s': round(len(chars) / dur, 2),
                     'mean_db': round(_db(mean), 1),
                     'stress': {'char': stress['c'], 't': round(stress['t'], 3), 'peak_t': round(peak_t, 3),
                                'peak_db': round(_db(peak), 1), 'ratio': round(peak / mean, 2) if mean else 0.0}})
    for a, b in zip(rows, rows[1:]):
        a['pause_after'] = round(max(b['start'] - a['end'], 0.0), 3)
    rows[-1]['pause_after'] = 0.0
    louds = sorted(r['mean_db'] for r in rows)
    rates = sorted(r['chars_per_s'] for r in rows)
    median_db, median_rate = louds[len(louds) // 2], rates[len(rates) // 2]
    loud_cut = max(louds[int(len(louds) * 0.75)] if len(louds) >= 4 else louds[-1], median_db + LOUD_MARGIN_DB)
    slow_cut = min(rates[int(len(rates) * 0.25)] if len(rates) >= 4 else rates[0], median_rate * SLOW_FACTOR)
    for r in rows:
        tags = []
        if r['mean_db'] >= loud_cut:
            tags.append('响')
        if r['chars_per_s'] <= slow_cut and r['seconds'] >= SLOW_MIN_S:
            tags.append('慢')
        if r['pause_after'] >= LONG_PAUSE:
            tags.append('长停顿')
        r['tags'] = tags
        r['hint'] = ('强动效位' if '响' in tags else
                     '呼吸位：实拍或留白' if ('慢' in tags or '长停顿' in tags) else '')
    return {'sentences': rows, 'sample': suggest_sample(rows, sample_seconds),
            'summary': {'sentences': len(rows), 'median_chars_per_s': median_rate, 'median_db': median_db,
                        'loud_from_db': round(loud_cut, 1), 'slow_below_chars_per_s': round(slow_cut, 2),
                        'long_pause_s': LONG_PAUSE}}


def suggest_sample(rows, target):
    """Sentence-aligned windows of about `target` seconds: the opening, and the loudest stretch."""
    def window(i):
        j = i
        while j + 1 < len(rows) and rows[j + 1]['end'] - rows[i]['start'] <= target + 3:
            j += 1
        part = rows[i:j + 1]
        weight = sum(r['seconds'] for r in part) or 1
        score = sum(r['mean_db'] * r['seconds'] for r in part) / weight
        return {'from': part[0]['id'], 'to': part[-1]['id'], 'start': part[0]['start'], 'end': part[-1]['end'],
                'seconds': round(part[-1]['end'] - part[0]['start'], 2), 'mean_db': round(score, 1),
                'has_loud': any('响' in r.get('tags', []) for r in part)}
    opening = window(0)
    loudest = max((window(i) for i in range(len(rows))), key=lambda w: w['mean_db'])
    pick = 'opening' if opening['has_loud'] or opening['from'] == loudest['from'] else 'loudest'
    chosen = opening if pick == 'opening' else loudest
    # The strongest moment outside the window, appended after it if it still fits under SAMPLE_MAX_S.
    ids = [r['id'] for r in rows]
    inside = set(ids[ids.index(chosen['from']):ids.index(chosen['to']) + 1])
    room = round(SAMPLE_MAX_S - chosen['seconds'], 2)
    outside = [r for r in rows if r['id'] not in inside and '响' in r.get('tags', []) and r['seconds'] <= room]
    extra = None
    if outside:
        r = max(outside, key=lambda r: r['mean_db'])
        extra = {'id': r['id'], 'start': r['start'], 'end': r['end'], 'seconds': r['seconds'], 'text': r.get('text', '')}
    total = round(chosen['seconds'] + (extra['seconds'] if extra else 0), 2)
    return {'target_seconds': target, 'max_seconds': SAMPLE_MAX_S, 'opening': opening, 'loudest': loudest,
            'pick': pick, 'extra': extra, 'total_seconds': total}


def rhythm_markdown(result, timing):
    rows, s = result['sentences'], result['summary']
    lines = ['# 节奏总览', '',
             f'{s["sentences"]} 句（按句读和 {GAP_BREAK} 秒以上的气口切）；语速中位数 {s["median_chars_per_s"]} 字/秒，'
             f'响度中位数 {s["median_db"]} dB。"响" = 不低于 {s["loud_from_db"]} dB（前四分之一且比中位数高 {LOUD_MARGIN_DB} dB）；'
             f'"慢" = 1 秒以上且不高于 {s["slow_below_chars_per_s"]} 字/秒；"长停顿" = 句后停 {s["long_pause_s"]} 秒以上。'
             '重音字跳过"的、了、个、就"这类虚字。时间是成片时间（含插入段）。', '',
             '| 句 | 起止（秒） | 时长 | 语速 字/秒 | 响度 dB | 重音字 @ 秒 | 句后停顿 | 标记 | 建议 | 台词 |',
             '|---|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        a, b = timing.programme(r['start']), timing.programme(r['end'])
        lines.append(f'| {r["id"]} | {a:.2f}–{b:.2f} | {r["seconds"]:.2f} | {r["chars_per_s"]} | {r["mean_db"]} | '
                     f'{r["stress"]["char"]} @ {timing.programme(r["stress"]["t"]):.2f} | {r["pause_after"]:.2f} | '
                     f'{"、".join(r["tags"])} | {r["hint"]} | {r["text"][:24]} |')
    sample = result['sample']
    pick = sample[sample['pick']]
    why = ('开头本身就有响的句子，样片从开头起。' if sample['pick'] == 'opening'
           else '开头偏平，取全片最响的一段，强动效和版式多在这里。')
    lines += ['', '## 10 秒样片取哪一段', '',
              f'建议取 **{pick["from"]} → {pick["to"]}**（成片 {timing.programme(pick["start"]):.2f}–'
              f'{timing.programme(pick["end"]):.2f} 秒，约 {pick["seconds"]} 秒）：{why}',
              f'备选：开头 {sample["opening"]["from"]} → {sample["opening"]["to"]}；'
              f'最响 {sample["loudest"]["from"]} → {sample["loudest"]["to"]}。',
              (f'后面接 **{sample["extra"]["id"]}**「{sample["extra"]["text"][:16]}」（成片 {timing.programme(sample["extra"]["start"]):.2f}–'
               f'{timing.programme(sample["extra"]["end"]):.2f} 秒，{sample["extra"]["seconds"]} 秒）：这段以外最响的一句，'
               f'样片合计 {sample["total_seconds"]} 秒（上限 {sample["max_seconds"]:.0f} 秒）。'
               if sample['extra'] else f'这段以外没有放得下的"响"句，样片就用这一段（{sample["total_seconds"]} 秒）。'),
              f'样片要包含全片主要版式（口播、动效、实拍）；接的镜头按整句起止截，合计不超过 {sample["max_seconds"]:.0f} 秒。', '',
              '引用写法：文字弹出挂在重音上 `{"stress": "B03.2"}`（`{"stress": "B03"}` 取这段最响那句）；'
              '呼吸位挂在句后停顿上 `{"pause_after": "B03.2"}`（加 `"edge": "end"` 是下一句开口）。']
    return '\n'.join(lines) + '\n'


def load_samples(path):
    import numpy as np
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', str(path), '-vn', '-ac', '1', '-ar', str(SR),
                          '-f', 's16le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32)


def sync_plan(plan, timing, revision=None):
    """Recompute frames for anchored shots and in-shot cue frames; changed verified shots drop to rendered.

    inner_cues ({name: ref}) become inner_frames ({name: frame relative to the shot start}), which the
    shot's code reads and the render key covers. With revision, the plan and its shots and sfx move to
    it; asset and narration bindings stay as they are, for plan_tools.py to judge.
    """
    plan = copy.deepcopy(plan)
    changes = []
    for shot in plan.get('shots', []):
        anchor, inner_cues = shot.get('anchor'), shot.get('inner_cues')
        if not anchor and not inner_cues:
            continue
        old = (shot.get('from_frame'), shot.get('duration_frames'))
        start, duration = old
        if anchor:
            start = timing.frame(anchor['start'])
            if 'end' in anchor:
                duration = timing.frame(anchor['end']) - start
            else:
                duration = int(anchor['frames'])
            if duration < 1:
                raise ValueError(f'{shot.get("id")}: anchor end is not after start')
        change = {'id': shot.get('id')}
        if old != (start, duration):
            shot['from_frame'], shot['duration_frames'] = start, duration
            change.update({'from': old, 'to': [start, duration],
                           'kind': 'moved' if old[1] == duration else 'retimed'})
        if inner_cues:
            inner = {name: timing.frame(ref) - start for name, ref in inner_cues.items()}
            for name, frame in inner.items():
                if not 0 <= frame <= duration:
                    timing.warnings.append(f'{shot.get("id")}: inner cue {name} falls outside the shot (local frame {frame})')
            if inner != shot.get('inner_frames'):
                change['inner_frames'] = {'from': shot.get('inner_frames'), 'to': inner}
                shot['inner_frames'] = inner
        if len(change) > 1:
            if shot.get('status') == 'verified':
                shot['status'] = 'rendered'
                change['status'] = 'verified -> rendered (re-check against the new window)'
            changes.append(change)
    if revision:
        timeline = plan.setdefault('timeline', {})
        changes.append({'revision': {'from': timeline.get('revision'), 'to': revision}})
        timeline['revision'] = revision
        for item in plan.get('shots', []) + plan.get('sfx', []):
            item['timeline_revision'] = revision
    return plan, changes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--edit', type=Path, required=True, help='dir with cue_chars.json, sections.json, timing.json')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('resolve')
    p.add_argument('refs', nargs='+', help='JSON reference objects')
    sub.add_parser('sections')
    p = sub.add_parser('sync')
    p.add_argument('plan', type=Path)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--revision', help='new timeline revision for the plan, its shots and sfx')
    p = sub.add_parser('rhythm', help='per-sentence rate, loudness, stress and pauses -> rhythm.json + 节奏总览.md')
    p.add_argument('--audio', type=Path, required=True,
                   help='the cut voice this cue_chars.json describes (rendered cut, or the WAV from render --audio-only)')
    p.add_argument('--sample', type=float, default=10.0, help='target length of the sample clip in seconds')
    p.add_argument('--force', action='store_true', help='overwrite rhythm.json / 节奏总览.md')
    args = parser.parse_args(argv)
    try:
        timing = Timing(args.edit)
        if args.command == 'resolve':
            rows = []
            for raw in args.refs:
                ref = json.loads(raw)
                rows.append({'ref': ref, 'seconds': timing.seconds(ref), 'frame': timing.frame(ref)})
            result = {'results': rows}
        elif args.command == 'rhythm':
            if not timing.chars:
                raise ValueError('rhythm needs cue_chars.json (voice_edit.py cues)')
            outputs = (args.edit / 'rhythm.json', args.edit / '节奏总览.md')
            for path in outputs:
                if path.exists() and not args.force:
                    raise ValueError(f'{path.name} exists (add --force to rewrite)')
            data = analyze_rhythm(timing, load_samples(args.audio), args.sample)
            data['audio'] = str(args.audio)
            outputs[0].write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
            timing.rhythm = {u['id']: u for u in data['sentences']}
            outputs[1].write_text(rhythm_markdown(data, timing), encoding='utf-8')
            pick = data['sample'][data['sample']['pick']]
            result = {'sentences': len(data['sentences']),
                      'sample': {**{k: pick[k] for k in ('from', 'to', 'seconds')},
                                 'then': (data['sample']['extra'] or {}).get('id'), 'total_seconds': data['sample']['total_seconds']},
                      'written': [str(p) for p in outputs]}
        elif args.command == 'sections':
            result = {'fps': timing.fps, 'total_seconds': round(timing.total(), 4),
                      'sections': [{'id': s, 'start': timing.seconds({'section': s}),
                                    'end': timing.seconds({'section': s, 'edge': 'end'})} for s in timing.sections],
                      'inserts': [{'id': i['id'], 'start': timing.seconds({'insert': i['id']}),
                                   'end': timing.seconds({'insert': i['id'], 'edge': 'end'})} for i in timing.inserts],
                      'clips': [{'id': c['id'], 'segment': c.get('segment'), 'start': c['start'], 'end': c['end']}
                                for c in timing.clips.values()],
                      'beats': len(timing.beats)}
        else:
            plan = json.loads(args.plan.read_text(encoding='utf-8-sig'))
            new_plan, changes = sync_plan(plan, timing, args.revision)
            with args.out.open('x', encoding='utf-8') as stream:
                json.dump(new_plan, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
            result = {'changed': changes, 'out': str(args.out)}
        print(json.dumps({'ok': True, **result, 'warnings': timing.warnings}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(json.dumps({'ok': False, 'errors': [str(exc)]}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    sys.exit(main())
