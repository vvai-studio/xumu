"""Offline listening-channel tests. All audio is synthetic, no transcriber or network."""
import base64
import contextlib
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import shlex
import struct
import subprocess
import sys
import tempfile
import unittest
import wave

import hear


def make_wav(path, seconds, value=2000):
    # 48 kHz stereo. Silence for the first quarter second, then a square wave.
    with wave.open(str(path), 'wb') as w:
        w.setparams((2, 2, 48000, 0, 'NONE', ''))
        cycle = b''.join(struct.pack('<hh', v, v) * 60 for v in (value, -value))
        w.writeframes(bytes(12000 * 4) + cycle * (int(seconds * 400) - 100))


class HearTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.edit = Path(tmp.name) / 'edit with spaces'
        self.edit.mkdir()
        self.audio = self.edit / 'build' / 'voice_cut.wav'
        self.save = self.edit / 'verify' / 'batches'
        self.log = self.edit / 'verify' / 'listen_review.json'

    def project(self):
        self.audio.parent.mkdir()
        make_wav(self.audio, 3)
        make_wav(self.edit / 'a.wav', 3, 1000)
        make_wav(self.edit / 'b.wav', 5, 3000)
        edl = {'fps': 30, 'sources': {'a': 'a.wav', 'b': 'b.wav'}, 'segments': [
            {'source': 'a', 'start': 0.5, 'end': 0.991},
            {'source': 'b', 'start': 0, 'end': 1.008, 'join': 'section'},
            {'source': 'b', 'start': 3, 'end': 4, 'join': 'pause'},
            {'source': 'b', 'start': 4.5, 'end': 5, 'join': 'drop'}]}
        (self.edit / 'edl_voice.json').write_text(json.dumps(edl), encoding='utf-8')

    def run_cli(self, *args, error=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = hear.main(list(map(str, args)))
        if error is None:
            self.assertEqual(code, 0, err.getvalue())
        else:
            self.assertEqual(code, 1)
            self.assertIn(error, err.getvalue())
        return out.getvalue()

    def blocks(self, output):
        lines = output.splitlines()
        blocks = []
        while lines and lines[0].startswith('BEGIN '):
            tag = lines[0][6:]
            self.assertEqual(lines[2], 'END ' + tag)
            header, payload = lines[1].split(',', 1)
            self.assertEqual(header, 'data:audio/wav;base64')
            raw = base64.b64decode(payload, validate=True)
            self.assertEqual(raw[:4], b'RIFF')
            self.assertEqual(int.from_bytes(raw[4:8], 'little'), len(raw) - 8)
            self.assertEqual(raw[36:40], b'data')
            self.assertEqual(int.from_bytes(raw[40:44], 'little'), len(raw) - 44)
            label = json.loads(tag)
            with wave.open(io.BytesIO(raw)) as w:
                self.assertEqual((w.getframerate(), w.getnchannels(), w.getsampwidth()), (24000, 1, 2))
                self.assertAlmostEqual(w.getnframes() / 24000, label['end'] - label['start'], places=5)
                blocks.append((label, w.readframes(w.getnframes())))
            lines = lines[3:]
        self.assertTrue(all(s.startswith(('BATCH ', 'NEXT ')) for s in lines))
        return blocks

    def test_probe_separate_answer_repeatable_and_exclusive(self):
        answer = self.edit / 'answer.json'
        cmd = ['probe', '--answer', answer, '--seed']
        first = self.run_cli(*cmd, 3)
        self.assertEqual(len(self.blocks(first)), 1)
        expected = {'knocks': 4, 'pitches': ['中', '低', '高']}
        self.assertEqual(json.loads(answer.read_text(encoding='utf-8')), expected)
        for key in ('knocks', 'pitches', '高', '低', '中', 'seed', 'answer.json'):
            self.assertNotIn(key, first)
        self.assertEqual(self.run_cli(*cmd, 73, error='answer.json'), '')
        self.assertEqual(json.loads(answer.read_text(encoding='utf-8')), expected)
        self.assertEqual(first, self.run_cli(*cmd, 3, '--force'))
        self.assertNotEqual(first, self.run_cli(*cmd, 73, '--force'))
        self.assertNotEqual(json.loads(answer.read_text(encoding='utf-8')), expected)

    def test_window_range_rate_and_lengths(self):
        path = self.edit / 'voice.wav'
        make_wav(path, 2)
        out = self.run_cli('window', path, '--start', 0.5, '--end', 1.25)
        (label, pcm), = self.blocks(out)
        self.assertEqual((label['start'], label['end'], label['source']), (0.5, 1.25, str(path)))
        self.assertEqual(len(pcm), 36000)
        self.assertTrue(any(pcm[:2400]))
        short = self.run_cli('window', path, '--start', 1.75, '--end', 4)
        self.assertEqual(self.blocks(short)[0][0]['end'], 2)
        self.run_cli('window', path, '--start', 1, '--end', 1, error='start')
        self.run_cli('window', path, '--start', 0, '--end', 'nan', error='end')

    def test_all_cuts_frame_offsets_pause_and_edge_clamping(self):
        self.project()
        out = self.run_cli('cuts', self.edit, '--pad', 0.75)
        labels = [w for w, _ in self.blocks(out)]
        self.assertEqual([(w['id'], w['at'], w['start'], w['end']) for w in labels],
                         [(1, 0.5, 0, 1.25), (2, 1.5, 0.75, 2.25), (3, 2.5, 1.75, 3)])
        self.assertNotIn('NEXT ', out)
        self.assertFalse(self.log.exists())

    def test_subset_budget_and_runnable_next_command(self):
        self.project()
        out = self.run_cli('cuts', self.edit, '--ids', '1,3', '--pad', 0.5,
                           '--max-seconds', 1, '--save-dir', self.save)
        self.assertEqual([w['id'] for w, _ in self.blocks(out)], [1])
        cmd = shlex.split(out.split('NEXT ')[1])
        self.assertEqual(cmd[2], 'cuts')
        last = subprocess.run([sys.executable, '-B', *cmd[1:]], capture_output=True,
                              encoding='utf-8', check=True).stdout
        self.assertEqual([w['id'] for w, _ in self.blocks(last)], [3])
        self.assertNotIn('NEXT ', last)
        self.assertEqual(len(list(self.save.glob('*.json'))), 2)
        self.run_cli('cuts', self.edit, '--ids', 0, error='--ids')
        self.run_cli('cuts', self.edit, '--ids', '2,2', error='--ids')
        self.run_cli('cuts', self.edit, '--pad', -1, error='--pad')
        self.run_cli('cuts', self.edit, '--max-seconds', 0.1, error='--max-seconds')

    def test_source_comparisons_count_toward_budget_and_keep_both_sides(self):
        self.project()
        args = ['cuts', self.edit, '--with-source', '--pad', 0.25, '--save-dir', self.save]
        self.run_cli(*args, '--max-seconds', 1, error='--max-seconds')
        out = self.run_cli(*args, '--max-seconds', 1.25)
        labels = [w for w, _ in self.blocks(out)]
        self.assertEqual([w['kind'] for w in labels], ['cut', 'left', 'right'])
        self.assertEqual([w['source'] for w in labels], ['build/voice_cut.wav', 'a.wav', 'b.wav'])
        self.assertEqual([w['at'] for w in labels], [0.5, 1, 0])
        self.assertEqual((labels[2]['start'], labels[2]['end']), (0, 0.25))
        self.assertEqual(sum(w['end'] - w['start'] for w in labels), 1.25)
        for w in labels:
            self.assertEqual(w['sha256'], hashlib.sha256((self.edit / w['source']).read_bytes()).hexdigest())
        self.assertIn('--with-source', out.split('NEXT ')[1])
        batch = self.save / 'cuts-1-1.json'
        self.assertEqual(json.loads(batch.read_text(encoding='utf-8')), labels)
        self.run_cli(*args, '--max-seconds', 1.25, error='--force')
        make_wav(self.edit / 'a.wav', 3, 4000)
        self.run_cli('record', self.edit, '--batch', batch, '--channel', 'audio', '--verdict', 'ok',
                     error='sha256')
        self.assertFalse(self.log.exists())

    def save_batch(self, ids='1,2,3'):
        out = self.run_cli('cuts', self.edit, '--ids', ids, '--pad', 0.25, '--save-dir', self.save)
        return Path(out.split('BATCH ')[1].splitlines()[0])

    def record(self, verdict, *args, **kwargs):
        return self.run_cli('record', self.edit, '--verdict', verdict, '--channel', 'audio', *args, **kwargs)

    def status(self):
        return json.loads(self.run_cli('status', self.edit, '--json'))

    def test_status_compresses_consecutive_ids_only_for_people(self):
        self.project()
        path = self.edit / 'edl_voice.json'
        edl = {'fps': 30, 'segments': [{'start': 0, 'end': 0.3}] * 10}
        path.write_text(json.dumps(edl), encoding='utf-8')
        self.record('ok', '--batch', self.save_batch('1,2,4,5,6'))
        self.assertIn('缺 3, 7–9，', self.run_cli('status', self.edit))
        self.assertEqual(self.status()['missing'], [3, 7, 8, 9])
        self.assertEqual(hear.format_missing([1, 2, 5, 6, 8]), '1–2, 5–6, 8')
        self.assertEqual(hear.format_missing([]), '无')

    def test_status_long_range_when_track_missing(self):
        edl = {'fps': 30, 'segments': [{'start': 0, 'end': 1}] * 133}
        (self.edit / 'edl_voice.json').write_text(json.dumps(edl), encoding='utf-8')
        self.assertTrue(self.run_cli('status', self.edit).strip().endswith('缺 1–132'))
        self.assertEqual(self.status()['missing'], list(range(1, 133)))

    def test_record_append_only_and_no_silent_union_of_partial_reviews(self):
        self.project()
        first, rest = self.save_batch('1'), self.save_batch('2,3')
        self.assertEqual(self.status()['missing'], [1, 2, 3])
        self.record('unheard')
        self.assertFalse(self.status()['covered'])
        self.record('ok', '--batch', first, '--host', 'test', '--runner', 'local')
        before = json.loads(self.log.read_text(encoding='utf-8'))
        prefix = self.log.read_bytes().rstrip()[:-1].rstrip()
        self.assertEqual(before[0]['windows'], [])
        self.assertEqual(before[1]['heard_by'], {'host': 'test', 'runner': 'local', 'model': 'unknown'})
        self.assertEqual(before[1]['channel'], 'audio')
        self.assertIsNotNone(datetime.fromisoformat(before[1]['time']).tzinfo)
        self.assertEqual(self.status()['missing'], [2, 3])
        self.record('ok', '--batch', rest)
        self.assertEqual(self.status()['missing'], [1])
        self.record('ok', '--batch', first, rest)
        rows = json.loads(self.log.read_text(encoding='utf-8'))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[:2], before)
        self.assertTrue(self.log.read_bytes().startswith(prefix))
        self.assertEqual(rows[-1]['audio_sha256'], hashlib.sha256(self.audio.read_bytes()).hexdigest())
        self.assertTrue(self.status()['covered'])
        self.assertEqual(self.status()['missing'], [])
        self.assertEqual(len(self.run_cli('status', self.edit).splitlines()), 1)

    def test_findings_and_unheard_do_not_claim_clean_review(self):
        self.project()
        batch = self.save_batch()
        self.record('unheard', '--batch', batch)
        self.assertEqual(self.status()['missing'], [1, 2, 3])
        self.record('ok', error='--batch')
        self.record('issues', '--batch', batch, error='--finding')
        self.record('issues', '--batch', batch, '--finding', '4:断字', error='--finding')
        self.record('issues', '--batch', batch, '--finding', '1:断字', '--finding', '3:重复')
        result = self.status()
        self.assertTrue(result['covered'])
        self.assertEqual(result['verdict'], 'issues')
        self.assertEqual([f['id'] for f in result['findings']], [1, 3])
        self.assertIn('有问题', self.run_cli('status', self.edit))
        self.assertEqual(len(json.loads(self.log.read_text(encoding='utf-8'))), 2)

    def test_modified_track_invalidates_both_review_and_pending_batch(self):
        self.project()
        batch = self.save_batch()
        self.record('ok', '--batch', batch)
        self.assertTrue(self.status()['covered'])
        make_wav(self.audio, 3, 5000)
        self.assertFalse(self.status()['covered'])
        self.assertEqual(self.status()['missing'], [1, 2, 3])
        self.record('ok', '--batch', batch, error='sha256')

    def test_missing_track_reports_all_gaps_and_alternate_track_is_relative_to_edit(self):
        self.project()
        self.audio.rename(self.edit / 'alternate.wav')
        missing = self.status()
        self.assertFalse(missing['covered'])
        self.assertIn('voice_cut.wav', missing['error'])
        self.assertEqual(missing['missing'], [1, 2, 3])
        opts = ['--audio', 'alternate.wav']
        self.run_cli('cuts', self.edit, *opts, '--save-dir', self.save)
        self.record('ok', *opts, '--batch', self.save / 'cuts-1-3.json')
        result = json.loads(self.run_cli('status', self.edit, *opts, '--json'))
        self.assertTrue(result['covered'])

    def test_later_spot_check_cannot_hide_a_problem_behind_an_old_ok(self):
        self.project()
        full = self.save_batch()
        self.record('ok', '--batch', full)
        self.record('issues', '--batch', self.save_batch('2'), '--finding', '2:音量突变')
        result = self.status()
        self.assertTrue(result['covered'])
        self.assertEqual(result['verdict'], 'issues')
        self.assertEqual(result['findings'], [{'id': 2, 'description': '音量突变'}])
        self.record('ok', '--batch', full)
        self.assertEqual(self.status()['verdict'], 'ok')

    def test_edl_retimed_without_changing_audio_leaves_a_gap(self):
        self.project()
        batch = self.save_batch()
        self.record('ok', '--batch', batch)
        path = self.edit / 'edl_voice.json'
        edl = json.loads(path.read_text(encoding='utf-8'))
        edl['segments'][1]['end'] = 1.2
        edl['segments'][2]['start'] = 3.2
        path.write_text(json.dumps(edl), encoding='utf-8')
        self.assertEqual(self.status()['missing'], [2])
        self.record('ok', '--batch', batch, error='cut 2')
        edl['segments'] = edl['segments'][:1]
        path.write_text(json.dumps(edl), encoding='utf-8')
        self.assertIn('无内部剪点', self.run_cli('cuts', self.edit))
        self.assertEqual(self.status()['total'], 0)

    def test_range_must_straddle_join_and_bad_log_is_preserved(self):
        self.project()
        batch = self.save_batch()
        labels = json.loads(batch.read_text(encoding='utf-8'))
        labels[1]['start'] = labels[1]['at']
        batch.write_text(json.dumps(labels), encoding='utf-8')
        self.record('ok', '--batch', batch, error='cut 2')
        self.log.write_text('[bad', encoding='utf-8')
        self.record('unheard', error='listen_review.json')
        self.assertEqual(self.log.read_text(encoding='utf-8'), '[bad')


if __name__ == '__main__':
    unittest.main()
