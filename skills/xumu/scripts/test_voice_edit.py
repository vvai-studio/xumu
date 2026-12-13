"""voice_edit: the checking rounds must not need a full picture export or a full re-transcription.

Text-only parts run everywhere; the cut/listen round trip runs only where ffmpeg is on PATH (synthetic tone, not QA).
"""
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import voice_edit as ve


def transcript(words, start=0.2, step=0.5):
    out = []
    for k, w in enumerate(words):
        out.append({'text': w, 'start': round(start + k * step, 3), 'end': round(start + k * step + 0.4, 3), 'type': 'word'})
    return {'language_code': 'zh', 'words': out}


class CompareTests(unittest.TestCase):
    def test_missing_negation_overrides_a_high_ratio(self):
        v = ve.compare_window('今天我们不删除原始文件', '今天我们删除原始文件')
        self.assertEqual(v['ratio'], 0.952)
        self.assertFalse(v['ok'])
        self.assertEqual(v['critical'], [{'expected': '不', 'heard': ''}])

    def test_extra_or_replaced_negation(self):
        for word in '不没别未非无勿莫':
            with self.subTest(word=word):
                v = ve.compare_window('今天我们删除原始文件', f'今天我们{word}删除原始文件')
                self.assertFalse(v['ok'])
                self.assertEqual(v['critical'], [{'expected': '', 'heard': word}])
        self.assertFalse(ve.compare_window('今天我们没删除原始文件', '今天我们不删除原始文件')['ok'])
        self.assertFalse(ve.compare_window('', '不')['ok'])
        self.assertFalse(ve.compare_window('明天不删除原件保留备份', '明天删除原件不保留备份')['ok'])

    def test_changed_numbers_scales_and_units(self):
        for before, after in [('三千元', '三万元'), ('三万', '三亿'), ('28', '29'), ('5秒', '5分钟'),
                              ('3倍', '3元'), ('50%', '50'), ('2.5', '25'), ('2', '2次'), ('1、2', '12'),
                              ('1.5万元', '1.5万美元'), ('3.5千元', '3.5千秒'), ('壹万元', '贰万元')]:
            with self.subTest(before=before, after=after):
                v = ve.compare_window('今天说好的数是' + before, '今天说好的数是' + after)
                self.assertFalse(v['ok'], v)
                self.assertTrue(v['critical'])
                self.assertNotEqual(v['critical'][0]['expected'], v['critical'][0]['heard'])

    def test_equivalent_asr_numbers_are_normalized_before_comparing(self):
        for written, heard in [('二', '两'), ('2', '二'), ('百分之五十', '50%'), ('百分之二点五', '２.５％'),
                               ('三千元', '3000元'), ('两万零三十秒', '20030秒'), ('二〇二六年', '2026年'),
                               ('三点五万元', '35000元'), ('负五度', '-5度')]:
            with self.subTest(written=written):
                self.assertEqual(ve.normalize_numbers(written), ve.normalize_numbers(heard))
                v = ve.compare_window(written, heard)
                self.assertTrue(v['ok'], v)
                self.assertEqual(v['critical'], [])
                self.assertEqual(v['ratio'], 1)

    def test_matching_text_passes(self):
        v = ve.compare_window('今天讲剪辑先看口播', '今天讲剪辑，先看口播。')
        self.assertTrue(v['ok'], v)
        self.assertEqual(v['missing'], [])

    def test_missing_run_is_flagged(self):
        v = ve.compare_window('今天讲剪辑先看口播', '今天讲先看口播')
        self.assertFalse(v['ok'])
        self.assertEqual(v['missing'], ['剪辑'])

    def test_single_homophone_is_tolerated(self):
        v = ve.compare_window('今天讲剪辑先看口播', '今天讲剪集先看口播')
        self.assertTrue(v['ok'], v)

    def test_empty_expectation_is_fine(self):
        self.assertTrue(ve.compare_window('', '呃')['ok'])

    def test_expected_text_takes_kept_chars_in_window(self):
        chars = [{'c': c, 't': t} for c, t in (('今', 0.1), ('天', 0.3), ('，', 0.5), ('好', 2.0))]
        self.assertEqual(ve.expected_text(chars, 0.0, 1.0), '今天')
        self.assertEqual(ve.expected_text(chars, 1.5, 3.0), '好')


class CheckWindowsTests(unittest.TestCase):
    def test_critical_windows_come_first_in_both_checklists_with_original_clip_numbers(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            words = transcript(['今天先讲口播', '今天我们不删除原始文件', '成功率50%'], step=1)
            (root / 'a.json').write_text(json.dumps(words), encoding='utf-8')
            edl = {'fps': 30, 'sources': {'a': 'a.wav'},
                   'segments': [{'source': 'a', 'start': 0, 'end': 3, 'section': 'B01'}]}
            path = root / 'edl.json'
            path.write_text(json.dumps(edl), encoding='utf-8')
            windows = [{'start': i, 'end': i + 0.9, 'reasons': ['剪点']} for i in range(3)]
            heard = ['今天先讲', '今天我们删除原始文件', '成功率50']
            with mock.patch.object(ve, 'listen_windows', return_value=windows), \
                    mock.patch.object(ve, 'render_listen', return_value=('# 试听清单\n\n| 1 | 合集起点 |\n', 3)), \
                    mock.patch.object(ve, 'whisper_transcriber'), mock.patch.object(ve, 'heard_text', side_effect=heard), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ve.main(['listen', str(path), '--audio', 'cut.wav', '--out-dir', d,
                                          '--transcripts', d, '--check']), 0)
            for name in ('剪点核对.md', '试听清单.md'):
                text = (root / name).read_text(encoding='utf-8')
                self.assertIn('必须回听原声', text)
                self.assertIn('不能只看相似度', text)
                self.assertIn('50%', text)
                self.assertLess(text.index('| 2 |'), text.index('| 1 |'))
                self.assertLess(text.index('| 3 |'), text.index('| 1 |'))

    def test_report_lists_each_window_with_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'transcripts').mkdir()
            (root / 'transcripts' / 'a.json').write_text(json.dumps(transcript(list('今天讲剪辑先看口播'))), encoding='utf-8')
            edl = {'fps': 30, 'sources': {'a': 'a.wav'},
                   'segments': [{'source': 'a', 'start': 0.0, 'end': 2.0, 'section': 'B01'},
                                {'source': 'a', 'start': 2.5, 'end': 4.7, 'section': 'B01', 'join': 'keep'}]}
            windows = ve.listen_windows(edl, pad=0.5)
            self.assertEqual(len(windows), 1)
            heard = {0: '今天讲剪辑先看'}
            report, rows, flagged = ve.check_windows(edl, root / 'transcripts', windows, lambda w: heard[0])
            self.assertEqual(len(rows), 1)
            self.assertIn('剪点核对', report)
            self.assertIn(rows[0]['expected'][:2], '今天讲剪辑先看口播')
            # A transcriber that drops two kept characters is a flagged window, not a pass.
            report, rows, flagged = ve.check_windows(edl, root / 'transcripts', windows, lambda w: '今天讲看口播')
            self.assertEqual(flagged, 1)
            self.assertIn('**疑点**', report)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg not on PATH')
class AudioOnlyRoundTrip(unittest.TestCase):
    def test_audio_only_cut_feeds_listen_without_a_picture_export(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src = root / 'talk.wav'
            subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=6',
                            '-ac', '2', '-ar', '48000', str(src)], check=True)
            edl = {'fps': 30, 'sources': {'a': str(src)}, 'total_seconds': 3.5,
                   'segments': [{'source': 'a', 'start': 0.5, 'end': 2.0, 'section': 'B01'},
                                {'source': 'a', 'start': 3.0, 'end': 5.0, 'section': 'B01', 'join': 'keep'}],
                   'suspects': []}
            edl_file = root / 'edl_voice.json'
            edl_file.write_text(json.dumps(edl), encoding='utf-8')
            cut = root / 'build' / 'voice_cut.wav'
            cut.parent.mkdir()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ve.main(['render', str(edl_file), '--out', str(cut), '--audio-only'])
            result = json.loads(out.getvalue())
            self.assertEqual(code, 0, result)
            self.assertTrue(result['audio_only'])
            self.assertEqual(result['frames'], 45 + 60)
            probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,duration',
                                    '-of', 'json', str(cut)], capture_output=True, text=True, check=True)
            streams = json.loads(probe.stdout)['streams']
            self.assertEqual([s['codec_type'] for s in streams], ['audio'])
            self.assertAlmostEqual(float(streams[0]['duration']), 3.5, places=2)
            # No .mkv picture segments were cut for the audio-only round.
            self.assertFalse(list((cut.parent / 'voice_segs').glob('*.mkv')))
            # --audio-only refuses a video container name.
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ve.main(['render', str(edl_file), '--out', str(root / 'x.mp4'), '--audio-only']), 1)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ve.main(['listen', str(edl_file), '--video', str(cut), '--out-dir', str(root / 'listen')])
            result = json.loads(out.getvalue())
            self.assertEqual(code, 0, result)
            self.assertEqual(result['clips'], 1)
            self.assertTrue((root / 'listen' / '试听合集.m4a').is_file())
            self.assertIn('试听合集.m4a', (root / 'listen' / '试听清单.md').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
