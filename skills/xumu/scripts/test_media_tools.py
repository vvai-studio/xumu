"""Behavioral tests of media_tools deliver-check with mocked ffprobe output (no media files needed)."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import media_tools
from media_tools import deliver_check, main


def probe_json(width, height, fps='30/1', bitrate=17_000_000, duration=168.0, transfer='bt709', channels=2,
               rotation=None):
    video = {'codec_type': 'video', 'codec_name': 'h264', 'width': width, 'height': height,
             'avg_frame_rate': fps, 'r_frame_rate': fps, 'bit_rate': str(bitrate), 'color_transfer': transfer,
             'pix_fmt': 'yuv420p'}
    if rotation is not None:
        video['side_data_list'] = [{'side_data_type': 'Display Matrix', 'rotation': rotation}]
    streams = [video]
    if channels:
        streams.append({'codec_type': 'audio', 'codec_name': 'aac', 'channels': channels})
    return {'streams': streams, 'format': {'duration': str(duration), 'bit_rate': str(bitrate + 192_000)}}


SOURCE = probe_json(1080, 1920)
GOOD = probe_json(1080, 1920, bitrate=9_000_000, duration=104.0)
INCIDENT = probe_json(720, 1280, bitrate=2_100_000, duration=104.0)


def fake_probe(table):
    return lambda path: table[Path(path).name]


class CompositionGateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='xumu-gate-')
        self.addCleanup(temp.cleanup)
        self.edit = Path(temp.name)

    def test_plain_cut_is_not_gated(self):
        self.assertEqual(media_tools.composition_gate(self.edit), [])

    def test_composition_needs_current_preflight(self):
        (self.edit / 'remotion').mkdir()
        self.assertTrue(any('preflight.json is missing' in e for e in media_tools.composition_gate(self.edit)))
        plan = self.edit / 'visual-plan.json'
        plan.write_text('{"shots": []}', encoding='utf-8')
        (self.edit / 'verify').mkdir()
        record = self.edit / 'verify' / 'preflight.json'
        sha = media_tools.hashlib.sha256(plan.read_bytes()).hexdigest()
        record.write_text(json.dumps({'ok': True, 'plan_sha256': sha}), encoding='utf-8')
        self.assertEqual(media_tools.composition_gate(self.edit), [])
        plan.write_text('{"shots": [1]}', encoding='utf-8')
        self.assertTrue(any('changed after preflight' in e for e in media_tools.composition_gate(self.edit)))


class DeliverCheckTests(unittest.TestCase):
    def test_full_range_pixels_are_flagged(self):
        bad = json.loads(json.dumps(GOOD))
        for s in bad['streams']:
            if s.get('codec_type') == 'video':
                s['pix_fmt'] = 'yuvj420p'
        report = deliver_check('final.mp4', 'source.mov', probe=fake_probe({'final.mp4': bad, 'source.mov': SOURCE}))
        self.assertTrue(any('full range' in w for w in report['warnings']))

    def test_full_size_deliverable_passes(self):
        report = deliver_check('final.mp4', 'source.mov', probe=fake_probe({'final.mp4': GOOD, 'source.mov': SOURCE}))
        self.assertTrue(report['ok'], report)
        self.assertEqual(report['required_size'], '1080x1920')
        self.assertEqual(report['deliverable']['bitrate_mbps'], 9.0)
        self.assertEqual(report['deliverable']['audio_channels'], 2)
        self.assertTrue(any('duration' in w for w in report['warnings']))

    def test_720p_incident_fails(self):
        report = deliver_check('final.mp4', 'source.mov',
                               probe=fake_probe({'final.mp4': INCIDENT, 'source.mov': SOURCE}))
        self.assertFalse(report['ok'])
        self.assertTrue(any('resolution dropped' in e and '720x1280' in e for e in report['errors']))

    def test_spec_overrides_source(self):
        table = {'final.mp4': probe_json(1080, 1920), 'source.mov': probe_json(2160, 3840)}
        self.assertFalse(deliver_check('final.mp4', 'source.mov', probe=fake_probe(table))['ok'])
        self.assertTrue(deliver_check('final.mp4', 'source.mov', spec='1080x1920', probe=fake_probe(table))['ok'])

    def test_spec_without_source(self):
        report = deliver_check('final.mp4', spec='1080×1920', probe=fake_probe({'final.mp4': INCIDENT}))
        self.assertFalse(report['ok'])
        with self.assertRaises(ValueError):
            deliver_check('final.mp4', probe=fake_probe({'final.mp4': GOOD}))

    def test_rotation_metadata_is_applied(self):
        rotated = probe_json(1920, 1080, rotation=-90)
        report = deliver_check('final.mp4', 'source.mov', probe=fake_probe({'final.mp4': GOOD, 'source.mov': rotated}))
        self.assertTrue(report['ok'], report)
        self.assertEqual((report['source']['width'], report['source']['height']), (1080, 1920))

    def test_orientation_change_fails(self):
        report = deliver_check('final.mp4', 'source.mov',
                               probe=fake_probe({'final.mp4': probe_json(1920, 1080), 'source.mov': SOURCE}))
        self.assertTrue(any('orientation' in e for e in report['errors']))

    def test_draft_and_preview_names_fail(self):
        for name in ('成片_草稿.mp4', 'final_preview.mp4', 'cut-DRAFT.mp4', '预览.mp4'):
            report = deliver_check(name, 'source.mov', probe=fake_probe({name: GOOD, 'source.mov': SOURCE}))
            self.assertTrue(any('draft/preview' in e for e in report['errors']), name)

    def test_hdr_source_without_tone_mapping_warns(self):
        hdr = probe_json(1080, 1920, transfer='arib-std-b67')
        kept = deliver_check('final.mp4', 'source.mov',
                             probe=fake_probe({'final.mp4': probe_json(1080, 1920, transfer='arib-std-b67'),
                                               'source.mov': hdr}))
        self.assertTrue(kept['ok'])
        self.assertTrue(any('HDR' in w for w in kept['warnings']))
        mapped = deliver_check('final.mp4', 'source.mov', probe=fake_probe({'final.mp4': GOOD, 'source.mov': hdr}))
        self.assertFalse(any('HDR' in w for w in mapped['warnings']))

    def test_lower_fps_channels_and_starved_bitrate_warn(self):
        out = probe_json(1080, 1920, fps='25/1', bitrate=1_500_000, channels=1)
        report = deliver_check('final.mp4', 'source.mov', probe=fake_probe({'final.mp4': out, 'source.mov': SOURCE}))
        self.assertTrue(report['ok'])
        joined = ' '.join(report['warnings'])
        for needle in ('frame rate dropped', 'audio channels dropped', 'bits/pixel'):
            self.assertIn(needle, joined)

    def test_missing_audio_fails(self):
        report = deliver_check('final.mp4', 'source.mov',
                               probe=fake_probe({'final.mp4': probe_json(1080, 1920, channels=0), 'source.mov': SOURCE}))
        self.assertIn('deliverable has no audio track', report['errors'])


class DeliverCheckCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='xumu-media-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def cli(self, final_probe, *extra):
        table = {'final.mp4': final_probe, 'source.mov': SOURCE}

        def fake_run(cmd, capture=False):
            return mock.Mock(stdout=json.dumps(table[Path(cmd[-1]).name]))

        buffer = io.StringIO()
        with mock.patch.object(media_tools, 'run', side_effect=fake_run), contextlib.redirect_stdout(buffer):
            code = main(['deliver-check', 'final.mp4', '--source', 'source.mov', *extra])
        return code, json.loads(buffer.getvalue())

    def test_exit_code_and_report_file(self):
        report_path = self.root / 'verify' / 'deliver_check.json'
        code, report = self.cli(INCIDENT, '--report', str(report_path))
        self.assertEqual(code, 1)
        self.assertFalse(report['ok'])
        self.assertEqual(json.loads(report_path.read_text(encoding='utf-8'))['errors'], report['errors'])
        code, _ = self.cli(GOOD, '--report', str(self.root / 'verify' / 'ok.json'))
        self.assertEqual(code, 0)

    def test_preview_preflight_cannot_release_a_final_even_with_full_stills(self):
        plan = self.root / 'visual-plan.json'
        plan.write_text('{"timeline": {"fps": 30, "total_frames": 1800}}', encoding='utf-8')
        record = self.root / 'verify' / 'preflight.json'
        record.parent.mkdir()
        report = {'ok': True, 'plan_sha256': hashlib.sha256(plan.read_bytes()).hexdigest(),
                  'snapshots': {'until_frame': 1800}, 'scope': 'preview', 'until': 10, 'until_frame': 300}
        record.write_text(json.dumps(report), encoding='utf-8')
        code, result = self.cli(GOOD, '--edit', str(self.root))
        self.assertEqual(code, 1, result)
        self.assertIn('这份合成前检查只覆盖到第 10 秒的样片，正式交付要先过全片的', ' '.join(result['errors']))
        report.update(scope='full', until=None, until_frame=1800)
        record.write_text(json.dumps(report), encoding='utf-8')
        code, result = self.cli(GOOD, '--edit', str(self.root))
        self.assertEqual(code, 0, result)
        plan.write_text('{"timeline": {"fps": 30, "total_frames": 2100}}', encoding='utf-8')
        code, result = self.cli(GOOD, '--edit', str(self.root))
        self.assertEqual(code, 1, result)
        self.assertIn('changed after preflight', ' '.join(result['errors']))

    def test_legacy_preflight_with_a_short_snapshot_range_is_not_a_full_check(self):
        plan = self.root / 'visual-plan.json'
        plan.write_text('{"timeline": {"fps": 30, "total_frames": 1800}}', encoding='utf-8')
        record = self.root / 'verify' / 'preflight.json'
        record.parent.mkdir()
        sha = hashlib.sha256(plan.read_bytes()).hexdigest()
        for until, expected in [(10, 1), (60, 0), (None, 0)]:
            with self.subTest(until=until):
                old = {'ok': True, 'plan_sha256': sha, 'snapshots': {'until': until}}
                record.write_text(json.dumps(old), encoding='utf-8')
                code, report = self.cli(GOOD, '--edit', str(self.root))
                self.assertEqual(code, expected, report)
                if expected:
                    self.assertIn('第 10 秒的样片', ' '.join(report['errors']))

    def test_preflight_end_frame_alone_can_identify_a_preview(self):
        plan = self.root / 'visual-plan.json'
        plan.write_text('{"timeline": {"fps": 25, "total_frames": 1500}}', encoding='utf-8')
        record = self.root / 'verify' / 'preflight.json'
        record.parent.mkdir()
        sha = hashlib.sha256(plan.read_bytes()).hexdigest()
        for fields in ({'scope': 'preview', 'until_frame': 250}, {'snapshots': {'until_frame': 250}}):
            with self.subTest(fields=fields):
                record.write_text(json.dumps({'ok': True, 'plan_sha256': sha, **fields}), encoding='utf-8')
                code, report = self.cli(GOOD, '--edit', str(self.root))
                self.assertEqual(code, 1, report)
                self.assertIn('第 10 秒的样片', ' '.join(report['errors']))

    def voice_project(self, with_edl=True):
        from test_plan_tools import example
        plan = example()
        plan.update(input_mode='video', shots=[], base_video={'file': 'base.mp4', 'timeline_revision': 'v1'})
        (self.root / 'director.json').write_text('{"mode":"semi"}', encoding='utf-8')
        (self.root / 'visual-plan.json').write_text(json.dumps(plan), encoding='utf-8')
        if with_edl:
            edl = {'fps': 30, 'segments': [{'start': i, 'end': i + 1} for i in range(3)]}
            (self.root / 'edl_voice.json').write_text(json.dumps(edl), encoding='utf-8')
            self.audio = self.root / 'build' / 'voice_cut.wav'
            self.audio.parent.mkdir()
            self.audio.write_bytes(b'cut audio for hash comparison')

    def record_review(self, verdict, ids=(), findings=()):
        import hear
        args = ['record', str(self.root), '--channel', 'test', '--verdict', verdict]
        if ids:
            sha = hashlib.sha256(self.audio.read_bytes()).hexdigest()
            windows = [{'kind': 'cut', 'source': 'build/voice_cut.wav', 'sha256': sha,
                        'id': i, 'at': i, 'start': i - 0.2, 'end': i + 0.2} for i in ids]
            batch = self.root / 'batch.json'
            batch.write_text(json.dumps(windows), encoding='utf-8')
            args += ['--batch', str(batch)]
        for finding in findings:
            args += ['--finding', finding]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(hear.main(args), 0)

    def reports(self):
        from plan_tools import preflight
        before = preflight(self.root)
        self.assertTrue(before['ok'], before)
        self.assertEqual(before, json.loads((self.root / 'verify' / 'preflight.json').read_text(encoding='utf-8')))
        code, delivery = self.cli(GOOD, '--edit', str(self.root))
        self.assertEqual(code, 0, delivery)
        self.assertTrue(any('duration' in w for w in delivery['warnings']))
        self.assertEqual(before.get('listen_review'), delivery.get('listen_review'))
        return before, delivery

    def test_no_listen_row_without_edl_or_hear_module(self):
        self.voice_project(with_edl=False)
        for report in self.reports():
            self.assertNotIn('listen_review', report)
        self.voice_project()
        with mock.patch.dict(sys.modules, {'hear': None}):
            for report in self.reports():
                self.assertNotIn('listen_review', report)
                self.assertNotIn('听审', str(report.get('warnings', [])))

    def test_missing_or_unheard_review_is_a_notice_only(self):
        self.voice_project()
        for verdict in (None, 'unheard'):
            with self.subTest(verdict=verdict):
                if verdict:
                    self.record_review(verdict)
                for report in self.reports():
                    row = report['listen_review']
                    self.assertEqual(row['verdict'], verdict)
                    self.assertEqual(row['matched'], verdict is not None)
                    self.assertEqual((row['covered_count'], row['missing_count']), (0, 2))
                    self.assertIn('没听到' if verdict else '无匹配记录', row['summary'])
                    self.assertIn('剪点还没有模型听审记录，按试听门交人听', report['warnings'])

    def test_partial_review_uses_current_status_without_combining_batches(self):
        self.voice_project()
        self.record_review('ok', [1])
        self.record_review('ok', [2])
        for report in self.reports():
            row = report['listen_review']
            self.assertTrue(row['matched'])
            self.assertEqual(row['verdict'], 'ok')
            self.assertEqual((row['covered_count'], row['missing_count']), (1, 1))
            self.assertEqual(row['missing'], [1])
            self.assertIn('没问题', row['summary'])

    def test_current_findings_warn_and_delivery_rechecks_a_replaced_track(self):
        self.voice_project()
        self.record_review('ok', [1, 2])
        self.record_review('issues', [2], ['2:尾音断了', '2:音量突变'])
        for report in self.reports():
            row = report['listen_review']
            self.assertEqual(row['verdict'], 'issues')
            self.assertEqual((row['covered_count'], row['missing_count']), (2, 0))
            self.assertIn('有问题 2 条', row['summary'])
            for issue in ('尾音断了', '音量突变'):
                self.assertTrue(any('剪点 2' in w and issue in w for w in report['warnings']))
        self.audio.write_bytes(b'new cut')
        code, report = self.cli(GOOD, '--edit', str(self.root))
        self.assertEqual(code, 0, report)
        self.assertFalse(report['listen_review']['matched'])
        self.assertNotIn('尾音断了', str(report))
        self.assertIn('剪点还没有模型听审记录，按试听门交人听', report['warnings'])

    def test_preview_reports_listening_but_cannot_replace_full_approval(self):
        from plan_tools import preflight
        self.voice_project()
        self.record_review('ok', [1, 2])
        self.assertTrue(preflight(self.root)['ok'])
        # Explicit --until stays a preview even if its length happens to equal the whole plan.
        preview = preflight(self.root, until=3)
        self.assertTrue(preview['ok'], preview)
        self.assertTrue(preview['listen_review']['covered'])
        self.assertIn('有匹配记录', preview['listen_review']['summary'])
        code, report = self.cli(GOOD, '--edit', str(self.root))
        self.assertEqual(code, 1, report)
        self.assertIn('第 3 秒的样片', ' '.join(report['errors']))
        self.assertEqual(report['listen_review'], preview['listen_review'])
        self.assertTrue(preflight(self.root)['ok'])
        self.assertEqual(self.cli(GOOD, '--edit', str(self.root))[0], 0)

    def test_missing_audio_or_unreadable_review_never_blocks(self):
        self.voice_project()
        (self.root / 'verify').mkdir()
        (self.root / 'verify' / 'listen_review.json').write_text('[bad', encoding='utf-8')
        for report in self.reports():
            self.assertIn('listen_review.json', report['listen_review']['error'])
        self.audio.unlink()
        for report in self.reports():
            self.assertIn('voice_cut.wav', report['listen_review']['error'])
            self.assertEqual(report['listen_review']['missing_count'], 2)

    def test_existing_report_needs_force(self):
        report_path = self.root / 'deliver_check.json'
        report_path.write_text('{}', encoding='utf-8')
        code, report = self.cli(GOOD, '--report', str(report_path))
        self.assertEqual(code, 1)
        self.assertIn('exists', report['errors'][0])


class CleanTests(unittest.TestCase):
    def test_lists_unreferenced_intermediates_and_deletes_only_with_yes(self):
        with tempfile.TemporaryDirectory() as d:
            edit = Path(d)
            (edit / 'build' / 'voice_segs').mkdir(parents=True)
            (edit / 'verify').mkdir()
            (edit / 'build' / 'voice_cut_v5.mp4').write_bytes(b'x' * 3000)
            (edit / 'build' / 'voice_cut_v3.mp4').write_bytes(b'x' * 2000)
            (edit / 'build' / 'voice_segs' / 'seg_000.mkv').write_bytes(b'x' * 1000)
            (edit / 'verify' / 'strip.png').write_bytes(b'x')
            (edit / 'project.md').write_text('当前剪辑：build/voice_cut_v5.mp4', encoding='utf-8')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main(['clean', '--edit', str(edit)]), 0)
            report = json.loads(out.getvalue())
            self.assertEqual([r['file'] for r in report['candidates']],
                             ['build/voice_cut_v3.mp4', 'build/voice_segs/seg_000.mkv'])
            self.assertEqual(report['deleted'], 0)
            self.assertTrue((edit / 'build' / 'voice_cut_v3.mp4').exists())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['clean', '--edit', str(edit), '--yes']), 0)
            self.assertFalse((edit / 'build' / 'voice_cut_v3.mp4').exists())
            self.assertFalse((edit / 'build' / 'voice_segs' / 'seg_000.mkv').exists())
            self.assertTrue((edit / 'build' / 'voice_cut_v5.mp4').exists())
            self.assertTrue((edit / 'verify' / 'strip.png').exists())

if __name__ == '__main__':
    unittest.main()
