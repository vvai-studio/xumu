"""Behavioral tests of the timeline contract; synthetic files are not media QA."""
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from plan_tools import (export_manifest, main, plan_diff, snapshot_problem, snapshot_times, stale_report,
                        stamp_shots, validate)


def example():
    return {
        'schema_version': 1,
        'input_mode': 'text',
        'timeline': {'revision': 'v1', 'locked': True, 'fps': 30,
                     'total_frames': 90, 'width': 1080, 'height': 1920},
        'narration': {'kind': 'none'},
        'shots': [{'id': 's1', 'timeline_revision': 'v1', 'role': 'background',
                   'route': 'mg', 'from_frame': 0, 'duration_frames': 90,
                   'purpose': 'Explain source aggregation', 'audio_policy': 'silent',
                   'status': 'verified', 'refs_viewed': [{'id': 'gn:piece-assembly', 'sheet': '参考.jpg'}],
                   'sentence_role': '因果、机制',
                   'search': [{'cmd': 'motion_index.py search 汇聚 流程', 'hits': ['gn:piece-assembly']}],
                   'shotcraft': {'none': '没有讲多来源汇聚的卡'},
                   'short_test': {'file': '短测.mp4'},
                   'asset': {'file': '画面.bin', 'timeline_revision': 'v1', 'alpha': False}}],
        'sfx': [],
    }


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='vv-narrative-test-')
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        # These are existence fixtures, deliberately not decodable video/audio.
        (self.root / '画面.bin').write_bytes(b'synthetic fixture')
        (self.root / '声音.bin').write_bytes(b'synthetic fixture')
        (self.root / '参考.jpg').write_bytes(b'synthetic fixture')
        (self.root / '短测.mp4').write_bytes(b'synthetic fixture')
        self.plan = example()

    def errors(self, ready=False):
        return validate(self.plan, self.root, ready)

    def test_complete_silent_text(self):
        self.assertEqual(self.errors(True), [])

    def test_audio_input_with_locked_narration(self):
        self.plan['input_mode'] = 'audio'
        self.plan['narration'] = {'kind': 'original', 'file': '声音.bin',
                                  'locked': True, 'timeline_revision': 'v1'}
        self.assertEqual(self.errors(True), [])

    def test_moving_shot_needs_viewed_samples_before_render(self):
        del self.plan['shots'][0]['refs_viewed']
        self.assertTrue(any('refs_viewed is required' in e for e in self.errors()))
        self.plan['shots'][0]['status'] = 'planned'
        self.assertEqual(self.errors(), [])
        self.assertTrue(any('refs_viewed is required' in e for e in self.errors(True)))

    def test_viewed_sheet_must_exist(self):
        self.plan['shots'][0]['refs_viewed'] = [{'id': 'gn:piece-assembly', 'sheet': '没有.jpg'}]
        self.assertTrue(any('refs_viewed[0].sheet' in e for e in self.errors()))

    def test_none_needs_reason(self):
        self.plan['shots'][0]['refs_viewed'] = {'none': '用户给的参考片已逐帧看过'}
        self.assertEqual(self.errors(True), [])
        self.plan['shots'][0]['refs_viewed'] = {'none': ''}
        self.assertTrue(any('needs the reason' in e for e in self.errors()))

    def test_shotcraft_choice_must_be_viewed(self):
        shot = self.plan['shots'][0]
        shot.update(route='shotcraft', card='effects/piece-pop', style_key='piece-pop',
                    shotcraft={'primary': 'piece-pop', 'reason': '零件逐个弹出'})
        self.assertTrue(any('sc:piece-pop is not in refs_viewed' in e for e in self.errors()))
        shot['refs_viewed'].append({'id': 'sc:piece-pop', 'sheet': '参考.jpg'})
        self.assertEqual(self.errors(True), [])

    def test_moving_shot_needs_plan_record_when_shown(self):
        shot = self.plan['shots'][0]
        for field in ('sentence_role', 'search', 'shotcraft'):
            del shot[field]
        shot['status'] = 'planned'
        self.assertEqual(self.errors(), [])
        shot['status'] = 'awaiting_approval'
        errors = self.errors()
        for field in ('sentence_role', 'search', 'shotcraft'):
            self.assertTrue(any(f'.{field} is required' in e for e in errors), field)

    def test_search_without_hits_needs_note(self):
        self.plan['shots'][0]['search'] = [{'cmd': 'motion_index.py search 汇聚', 'hits': []}]
        self.assertTrue(any('found nothing' in e for e in self.errors()))
        self.plan['shots'][0]['search'][0]['note'] = '检索过，无合适'
        self.assertEqual(self.errors(True), [])

    def test_shotcraft_choice_must_match_card(self):
        shot = self.plan['shots'][0]
        shot.update(route='shotcraft', card='effects/piece-pop', style_key='piece-pop')
        shot['refs_viewed'].append({'id': 'sc:piece-pop', 'sheet': '参考.jpg'})
        self.assertTrue(any('cannot record shotcraft.none' in e for e in self.errors()))
        shot['shotcraft'] = {'primary': 'glass-pill-dictation-typing', 'reason': '输入一句话'}
        self.assertTrue(any('is not the card used' in e for e in self.errors()))
        shot['shotcraft'] = {'primary': 'piece-pop', 'alt': 'slam-entrance-moves', 'reason': '零件逐个弹出'}
        self.assertEqual(self.errors(True), [])

    def test_short_test_due_once_rendered(self):
        shot = self.plan['shots'][0]
        del shot['short_test']
        shot['status'] = 'awaiting_approval'
        self.assertEqual(self.errors(), [])
        shot['status'] = 'rendered'
        self.assertTrue(any('short_test is required' in e for e in self.errors()))
        shot['short_test'] = {'file': '参考.jpg'}
        self.assertTrue(any('must be a video' in e for e in self.errors()))
        shot['short_test'] = {'file': '没有.mp4'}
        self.assertTrue(any('short_test.file: file does not exist' in e for e in self.errors()))

    def preflight_run(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(['preflight', str(self.root), *extra])
        return code, json.loads(out.getvalue())

    def write_director(self, tier='full', mode='semi'):
        doc = {'mode': mode, 'grids': {'7': {'visual_tier': tier}}}
        (self.root / 'director.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')

    def take_stills(self, count=None, until=None):
        """Stills 'taken' after the plan was written, then the record preflight reads."""
        plan_file = self.root / 'visual-plan.json'
        limit = [] if until is None else ['--until', str(until)]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(['snapshots', str(plan_file), *limit])
        need = json.loads(out.getvalue())['count'] if count is None else count
        folder = self.root / 'verify' / 'snapshots'
        folder.mkdir(parents=True, exist_ok=True)
        for k in range(need):
            (folder / f'still_{k}.png').write_bytes(b'png fixture')
        with contextlib.redirect_stdout(io.StringIO()):
            return main(['snapshots', str(plan_file), *limit, '--frames-dir', 'verify/snapshots'])

    def check_run(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(['check', str(self.root / 'visual-plan.json'), *extra])
        return code, json.loads(out.getvalue())

    def minute_plan(self):
        self.write_director()
        self.plan['timeline']['total_frames'] = self.plan['shots'][0]['duration_frames'] = 1800
        path = self.root / 'visual-plan.json'
        path.write_text(json.dumps(self.plan), encoding='utf-8')
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def test_preview_stills_cannot_clear_the_whole_minute(self):
        sha = self.minute_plan()
        self.assertEqual(len(snapshot_times(self.plan)), 63)
        self.assertEqual(self.take_stills(until=10), 0)
        record = json.loads((self.root / 'verify' / 'snapshot_times.json').read_text(encoding='utf-8'))
        self.assertEqual(record['count'], 12)
        self.assertEqual(record['images'], 12)
        self.assertEqual(record['plan_sha256'], sha)
        reason = '这份记录只覆盖到第 10 秒'
        self.assertIn(reason, snapshot_problem(self.root, sha) or '')
        self.assertEqual(record['until_frame'], 300)
        self.assertIsNone(snapshot_problem(self.root, sha, until=10))
        self.assertEqual(self.check_run('--until', '10')[0], 0)
        for code, report in (self.check_run('--until', '10.01'), self.check_run('--ready'), self.preflight_run()):
            self.assertEqual(code, 1, report)
            self.assertIn(reason, ' '.join(report['errors']))

    def test_preview_preflight_records_the_requested_limit_even_with_full_stills(self):
        sha = self.minute_plan()
        data = self.root / 'data.json'
        data.write_text(json.dumps({'source_plan_sha256': sha}), encoding='utf-8')
        for until, frames in [(10, 300), (None, 1800)]:
            with self.subTest(stills=frames):
                self.assertEqual(self.take_stills(until=until), 0)
                code, report = self.preflight_run('--until', '10', '--data', str(data))
                self.assertEqual(code, 0, report)
                saved = json.loads((self.root / 'verify' / 'preflight.json').read_text(encoding='utf-8'))
                self.assertEqual(saved, report)
                self.assertEqual(saved['scope'], 'preview')
                self.assertEqual(saved['until_frame'], 300)
                self.assertEqual(saved['snapshots']['until_frame'], frames)
                self.assertEqual(saved['snapshots']['required_frames'], 300)
                self.assertEqual(saved['data'][0]['source_plan_sha256'], sha)
                if until is not None:
                    code, report = self.preflight_run('--until', '10.01')
                    self.assertEqual(code, 1)
                    self.assertIn('只覆盖到第 10 秒', ' '.join(report['errors']))
        code, report = self.preflight_run('--data', str(data))
        self.assertEqual(code, 0, report)
        self.assertEqual(report['scope'], 'full')
        self.assertEqual(report['until_frame'], 1800)

    def test_preview_preflight_still_requires_mode_data_provenance_and_style(self):
        self.minute_plan()
        self.take_stills(until=10)
        doc = {'mode': 'wrong', 'grids': {'6': {'style_choice': 'board'}}}
        (self.root / 'director.json').write_text(json.dumps(doc), encoding='utf-8')
        data = self.root / 'data.json'
        data.write_text('{"source_plan_sha256": "old"}', encoding='utf-8')
        code, report = self.preflight_run('--data', str(data), '--until', '10')
        self.assertEqual(code, 1)
        errors = ' '.join(report['errors'])
        for reason in ('director.json mode', 'source_plan_sha256 is stale', 'style-check.json is missing'):
            self.assertIn(reason, errors)
        self.assertNotIn('snapshot_times.json', errors)

    def test_preflight_validates_preview_end_even_without_shots(self):
        self.write_director()
        self.plan.update(input_mode='video', shots=[],
                         base_video={'file': '画面.bin', 'timeline_revision': 'v1', 'verified': True})
        (self.root / 'visual-plan.json').write_text(json.dumps(self.plan), encoding='utf-8')
        code, report = self.preflight_run('--until', '1.5')
        self.assertEqual(code, 0, report)
        self.assertEqual(report['scope'], 'preview')
        self.assertEqual(report['until_frame'], 45)
        for bad in ('0', '-1', 'nan', 'inf'):
            with self.subTest(until=bad):
                code, report = self.preflight_run('--until', bad)
                self.assertEqual(code, 1)
                self.assertIn('--until', ' '.join(report['errors']))

    def test_full_stills_clear_preview_and_full_checks(self):
        self.minute_plan()
        self.assertEqual(self.check_run()[0], 0)
        self.assertEqual(self.check_run('--ready')[0], 1)
        self.assertEqual(self.take_stills(), 0)
        for args, frames in [(('--until', '10'), 300), (('--ready',), 1800)]:
            code, report = self.check_run(*args)
            self.assertEqual(code, 0)
            self.assertEqual(report['snapshots']['required_frames'], frames)
            self.assertEqual(report['snapshots']['until_frame'], 1800)
        code, report = self.preflight_run()
        self.assertEqual(code, 0, report)
        self.assertEqual(report['snapshots']['until_frame'], 1800)

    def test_preview_does_not_gain_a_frame_at_a_decimal_boundary(self):
        self.plan['timeline'].update(fps=25, total_frames=8)
        self.plan['shots'][0]['duration_frames'] = 8
        (self.root / 'visual-plan.json').write_text(json.dumps(self.plan), encoding='utf-8')
        self.assertEqual(self.take_stills(until=0.28), 0)
        self.assertEqual(self.check_run('--until', '0.28')[0], 0)
        code, report = self.check_run('--ready')
        self.assertEqual(code, 1, report)
        self.assertIn('第 0.28 秒', ' '.join(report['errors']))

    def test_legacy_stills_use_only_the_range_that_can_be_inferred(self):
        sha = self.minute_plan()
        self.take_stills(until=10)
        path = self.root / 'verify' / 'snapshot_times.json'
        record = json.loads(path.read_text(encoding='utf-8'))
        record.pop('until_frame', None)
        for variant in (record, {**record, 'until': None}, {**record, 'until': 60}, {**record, 'until_frame': 1800}):
            path.write_text(json.dumps(variant), encoding='utf-8')
            self.assertIn('第 10 秒', snapshot_problem(self.root, sha) or '')
            self.assertIsNone(snapshot_problem(self.root, sha, until=10))
        self.take_stills()
        record = json.loads(path.read_text(encoding='utf-8'))
        for key in ('until_frame', 'until'):
            record.pop(key, None)
        path.write_text(json.dumps(record), encoding='utf-8')
        self.assertIsNone(snapshot_problem(self.root, sha))
        # A shorter list of seconds must not be ignored just because a longer frame list survived.
        record['at'] = '0,9.967'
        path.write_text(json.dumps(record), encoding='utf-8')
        self.assertIn('第 10 秒', snapshot_problem(self.root, sha) or '')
        del record['times']
        path.write_text(json.dumps(record), encoding='utf-8')
        self.assertIsNone(snapshot_problem(self.root, sha, until=10))
        self.assertIn('第 10 秒', snapshot_problem(self.root, sha) or '')
        del record['at']
        path.write_text(json.dumps(record), encoding='utf-8')
        for until in (10, None):
            self.assertIn('snapshots', snapshot_problem(self.root, sha, until=until) or '')
        record['times'] = [{'frame': 1799}]
        path.write_text(json.dumps(record), encoding='utf-8')
        self.assertIn('snapshots', snapshot_problem(self.root, sha) or '')

    def test_failed_preflight_revokes_success_even_when_the_plan_is_unchanged(self):
        from media_tools import composition_gate
        sha = self.minute_plan()
        self.take_stills()
        data = self.root / 'data.json'
        record = self.root / 'verify' / 'preflight.json'
        for failure in ('stale data', 'broken director'):
            with self.subTest(failure=failure):
                self.write_director()
                data.write_text(json.dumps({'source_plan_sha256': sha}), encoding='utf-8')
                self.assertEqual(self.preflight_run('--data', str(data))[0], 0)
                self.assertEqual(composition_gate(self.root), [])
                if failure == 'stale data':
                    data.write_text('{"source_plan_sha256": "old"}', encoding='utf-8')
                else:
                    (self.root / 'director.json').write_text('{', encoding='utf-8')
                code, report = self.preflight_run('--data', str(data))
                self.assertEqual(code, 1)
                self.assertTrue(composition_gate(self.root))
                self.assertFalse(json.loads(record.read_text(encoding='utf-8'))['ok'])
                self.assertIn('data.json' if failure == 'stale data' else 'director.json', ' '.join(report['errors']))

    def test_snapshot_times_cover_every_join_end_and_middle(self):
        self.plan['shots'][0]['duration_frames'] = 45
        self.plan['shots'][0]['inner_frames'] = {'pop': 10}
        self.plan['shots'].append({**example()['shots'][0], 'id': 's2', 'from_frame': 45, 'duration_frames': 45,
                                   'asset': {'file': '画面.bin', 'timeline_revision': 'v1', 'alpha': False}})
        times = snapshot_times(self.plan)
        frames = {t['frame']: t['why'] for t in times}
        for frame in (0, 3, 10, 22, 41, 44, 45, 48, 67, 86, 89):
            self.assertIn(frame, frames, frames)
        self.assertIn('s2 start', frames[45])
        self.assertIn('s1 end', frames[44])
        self.assertIn('s1 pop', frames[10])
        self.assertEqual([t['frame'] for t in times], sorted(frames))
        self.assertEqual(snapshot_times(self.plan, until=1.0)[-1]['frame'], 29)

    def test_preflight_needs_fresh_stills_at_the_listed_times(self):
        # The 2026-11-07 case: a reference clip rendered twice because no still was taken at one join.
        self.write_director('full')
        (self.root / 'visual-plan.json').write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        code, report = self.preflight_run()
        self.assertEqual(code, 1)
        self.assertTrue(any('snapshot_times.json missing' in e for e in report['errors']))
        self.assertEqual(self.take_stills(count=1), 1)
        code, report = self.preflight_run()
        self.assertTrue(any('stills newer than the plan cover' in e for e in report['errors']))
        self.assertEqual(self.take_stills(), 0)
        code, report = self.preflight_run()
        self.assertEqual(code, 0, report['errors'])
        self.assertEqual(report['snapshots']['count'], report['snapshots']['images'])
        # Changing the plan afterwards invalidates the record.
        self.plan['shots'][0]['screen_text'] = '改了'
        (self.root / 'visual-plan.json').write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        code, report = self.preflight_run()
        self.assertTrue(any('older plan' in e for e in report['errors']))

    def test_long_built_shot_gets_a_still_every_second(self):
        # The 2026-11-29 case: a 31 s one-take got 19 stills; an actor out of frame for 5 s was found only after
        # the full render.
        self.plan['timeline']['total_frames'] = 300
        self.plan['shots'][0]['duration_frames'] = 300
        frames = {t['frame']: t['why'] for t in snapshot_times(self.plan)}
        for second in range(1, 10):
            self.assertTrue(any(abs(f - second * 30) <= 3 for f in frames), (second, sorted(frames)))
        self.assertTrue(any('every 1s' in ' '.join(why) for why in frames.values()))
        self.plan['shots'][0]['route'] = 'real'
        frames = {t['frame'] for t in snapshot_times(self.plan)}
        self.assertLess(len(frames), 10, sorted(frames))

    def test_stamp_after_render_keeps_stills_preflight_and_delivery_valid(self):
        # The 2026-11-29 case: stamp --force rewrote the plan, so stills, preflight and deliver-check all had to
        # be redone although only render keys were added.
        from media_tools import composition_gate
        self.write_director('full')
        plan_file = self.root / 'visual-plan.json'
        plan_file.write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        self.assertEqual(self.take_stills(), 0)
        code, report = self.preflight_run()
        self.assertEqual(code, 0, report['errors'])
        before = plan_file.stat().st_mtime_ns
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['stamp', str(plan_file), '--shot', 's1', '--force']), 0)
        self.assertIn('render_key', json.loads(plan_file.read_text(encoding='utf-8'))['shots'][0]['asset'])
        self.assertEqual(plan_file.stat().st_mtime_ns, before)
        self.assertEqual(composition_gate(self.root), [])
        self.assertEqual(self.take_stills(), 0)
        code, report = self.preflight_run()
        self.assertEqual(code, 0, report['errors'])
        # A real change still counts.
        self.plan['shots'][0]['screen_text'] = '改了'
        plan_file.write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        self.assertTrue(composition_gate(self.root))

    def test_frames_dir_may_be_relative_to_the_working_directory(self):
        import os
        plan_file = self.root / 'visual-plan.json'
        plan_file.write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        folder = self.root / 'verify' / 'snapshots'
        folder.mkdir(parents=True)
        for k in range(len(snapshot_times(self.plan))):
            (folder / f'still_{k}.png').write_bytes(b'png fixture')
        old = os.getcwd()
        os.chdir(self.root.parent)
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(['snapshots', str(plan_file), '--frames-dir', str(Path(self.root.name) / 'verify' / 'snapshots')])
        finally:
            os.chdir(old)
        self.assertEqual(code, 0, out.getvalue())

    def test_caption_cannot_cover_a_reserved_element(self):
        self.plan['timeline']['caption_area'] = {'x': 0.1, 'y': 0.8, 'w': 0.8, 'h': 0.12}
        self.plan['shots'][0]['reserved'] = [{'name': '作品墙', 'x': 0.0, 'y': 0.75, 'w': 1.0, 'h': 0.25}]
        self.assertTrue(any('overlaps timeline.caption_area' in e for e in self.errors()))
        self.plan['shots'][0]['reserved'] = [{'name': '作品墙', 'x': 0.0, 'y': 0.2, 'w': 1.0, 'h': 0.5}]
        self.assertEqual(self.errors(), [])
        self.plan['shots'][0]['reserved'] = [{'x': 0.5, 'y': 0.5, 'w': 0.6, 'h': 0.1}]
        self.assertTrue(any('reserved must be' in e for e in self.errors()))

    def test_screen_text_respects_line_limits(self):
        self.plan['timeline']['text_limits'] = {'max_chars_per_line': 8, 'max_lines': 2}
        self.plan['shots'][0]['screen_text'] = '收集资料\n统一分类'
        self.assertEqual(self.errors(), [])
        self.plan['shots'][0]['screen_text'] = '把三个来源的资料统一分类'
        self.assertTrue(any('over text_limits.max_chars_per_line' in e for e in self.errors()))
        self.plan['shots'][0]['screen_text'] = '一\n二\n三'
        self.assertTrue(any('over text_limits.max_lines' in e for e in self.errors()))

    def test_preflight_blocks_a_composition_without_plan(self):
        # The 2026-11-04 case: a Remotion data file written from a private shot table, no decision record, no plan.
        (self.root / 'data.json').write_text('{"shots": []}', encoding='utf-8')
        code, report = self.preflight_run('--data', str(self.root / 'data.json'))
        self.assertEqual(code, 1)
        self.assertTrue(any('no director.json' in e for e in report['errors']))
        self.assertTrue(any('no visual-plan.json' in e for e in report['errors']))
        self.assertFalse((self.root / 'verify' / 'preflight.json').exists())

    def test_preflight_rejects_retired_tiers(self):
        # 素剪、轻包装已取消：旧项目里写着这两档时，提示改成 full。
        (self.root / 'visual-plan.json').write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        for tier in ('plain', 'light'):
            self.write_director(tier)
            code, report = self.preflight_run()
            self.assertEqual(code, 1)
            self.assertTrue(any(f'visual_tier is {tier}' in e and 'set it to full' in e for e in report['errors']))

    def test_preflight_missing_tier_counts_as_full(self):
        (self.root / 'visual-plan.json').write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        (self.root / 'director.json').write_text(json.dumps({'mode': 'semi', 'grids': {}}), encoding='utf-8')
        code, report = self.preflight_run()
        self.assertFalse(any('visual_tier' in e for e in report['errors']))

    def test_preflight_data_must_name_current_plan(self):
        self.write_director('full')
        plan_file = self.root / 'visual-plan.json'
        plan_file.write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        data = self.root / 'data.json'
        data.write_text('{"source_plan_sha256": "old"}', encoding='utf-8')
        code, report = self.preflight_run('--data', str(data))
        self.assertEqual(code, 1)
        self.assertTrue(any('is stale' in e for e in report['errors']))
        sha = hashlib.sha256(plan_file.read_bytes()).hexdigest()
        data.write_text(json.dumps({'source_plan_sha256': sha}), encoding='utf-8')
        self.take_stills()
        code, report = self.preflight_run('--data', str(data))
        self.assertEqual(code, 0, report['errors'])
        self.assertTrue((self.root / 'verify' / 'preflight.json').exists())

    def test_preflight_needs_a_style_check_when_a_main_style_is_set(self):
        from style_tools import style_fingerprint
        doc = {'mode': 'full-auto', 'grids': {'6': {'style_choice': 'whiteboard-world'}, '7': {'visual_tier': 'full'},
                                              '9': {'freedom': 'L1'}}}
        (self.root / 'director.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        (self.root / 'visual-plan.json').write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        self.take_stills()
        code, report = self.preflight_run()
        self.assertEqual(code, 1)
        self.assertTrue(any('style-check.json is missing' in e for e in report['errors']))
        record = self.root / 'verify' / 'style-check.json'
        failed = {'ok': False, 'errors': ['s1: L1 不允许从零定制'], 'freedom': 'L1',
                  'fingerprint': style_fingerprint(self.plan, 'L1', 'whiteboard-world')}
        record.write_text(json.dumps(failed, ensure_ascii=False), encoding='utf-8')
        code, report = self.preflight_run()
        self.assertTrue(any('style check did not pass' in e for e in report['errors']))
        record.write_text(json.dumps({**failed, 'waiver': '一镜到底的 3D 风格，暂无模板'}, ensure_ascii=False), encoding='utf-8')
        code, report = self.preflight_run()
        self.assertEqual(code, 0, report['errors'])
        self.assertEqual(report['style_check']['waiver'], '一镜到底的 3D 风格，暂无模板')
        doc['grids']['9']['freedom'] = 'L3'
        (self.root / 'director.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        code, report = self.preflight_run()
        self.assertTrue(any('changed after the style check' in e for e in report['errors']))

    def test_preflight_rechecks_current_style_files_channel_rules_and_copy(self):
        import style_tools
        channel = self.root / 'channel'
        brand = channel / 'brand.json'
        series = channel / 'series' / 'demo.json'
        spec = self.root / 'styles' / 'board' / 'style.json'
        plan_file = self.root / 'visual-plan.json'
        style_tools.dump(brand, {'forbidden': ['品牌禁词']})
        style_tools.dump(series, {'style': {'assist': 'notes', 'avoid': ['栏目禁词']}})
        style_tools.dump(spec, {'template': 'test', 'spec': {'max_chars_per_s': 5}})
        style_tools.dump(self.root / 'director.json', {
            'mode': 'semi', 'channel_path': str(channel), 'series': 'demo',
            'grids': {'6': {'style_choice': 'board'}, '9': {'freedom': 'L1'}}})
        self.plan['shots'][0].update(style='board', screen_text='原文')
        style_tools.dump(plan_file, self.plan)
        self.take_stills()
        with contextlib.redirect_stdout(io.StringIO()):
            style_tools.main(['check', '--edit', str(self.root), '--root', str(self.root / 'styles'),
                              '--forbid', '竞品'])
        checked = style_tools.load(self.root / 'verify' / 'style-check.json')
        self.assertEqual(checked['forbidden'], ['竞品', '栏目禁词', '品牌禁词'])
        self.assertEqual(checked['assist_style'], 'notes')
        self.assertEqual(self.preflight_run()[0], 0)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['stamp', str(plan_file), '--shot', 's1', '--force']), 0)
        self.assertEqual(self.preflight_run()[0], 0)
        for path, changed in [(brand, {'forbidden': ['原文']}),
                              (series, {'style': {'assist': 'notes', 'avoid': []}}),
                              (series, {'style': {'assist': 'other', 'avoid': ['栏目禁词']}}),
                              (spec, {'template': 'test', 'spec': {'max_chars_per_s': 3}})]:
            with self.subTest(change=changed):
                original = path.read_bytes()
                style_tools.dump(path, changed)
                code, report = self.preflight_run()
                path.write_bytes(original)
                self.assertEqual(code, 1, report)
                self.assertIn('changed after the style check', ' '.join(report['errors']))
        self.plan['shots'][0]['screen_text'] = '竞品'
        style_tools.dump(plan_file, self.plan)
        self.take_stills()
        code, report = self.preflight_run()
        self.assertEqual(code, 1, report)
        self.assertIn('changed after the style check', ' '.join(report['errors']))

    def test_preflight_reports_plan_errors(self):
        self.write_director('full')
        del self.plan['shots'][0]['sentence_role']
        (self.root / 'visual-plan.json').write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        code, report = self.preflight_run()
        self.assertEqual(code, 1)
        self.assertTrue(any('sentence_role is required' in e for e in report['errors']))

    def test_real_footage_needs_no_samples(self):
        shot = self.plan['shots'][0]
        del shot['refs_viewed']
        shot['route'] = 'real'
        self.assertEqual(self.errors(True), [])

    def test_no_background_audio(self):
        self.plan['input_mode'] = 'audio'
        self.plan['shots'][0]['role'] = 'overlay'
        self.assertTrue(any('coverage gap' in e for e in self.errors()))

    def test_background_gap(self):
        self.plan['shots'][0]['from_frame'] = 1
        self.plan['shots'][0]['duration_frames'] = 89
        self.assertTrue(any('coverage gap' in e for e in self.errors()))

    def test_background_overlap(self):
        second = copy.deepcopy(self.plan['shots'][0])
        second.update(id='s2', from_frame=50, duration_frames=40)
        self.plan['shots'].append(second)
        self.assertTrue(any('overlap' in e for e in self.errors()))

    def test_overlay_overlap_is_allowed(self):
        second = copy.deepcopy(self.plan['shots'][0])
        second.update(id='s2', role='overlay', from_frame=50, duration_frames=40)
        second['asset']['alpha'] = True
        self.plan['shots'].append(second)
        self.assertEqual(self.errors(True), [])

    def test_video_base_allows_no_enhancement(self):
        self.plan['input_mode'] = 'video'
        self.plan['base_video'] = {'file': '画面.bin', 'timeline_revision': 'v1', 'verified': True}
        self.plan['shots'] = []
        self.assertEqual(self.errors(True), [])

    def test_audio_cannot_claim_video_base(self):
        self.plan['input_mode'] = 'audio'
        self.plan['base_video'] = {'file': '画面.bin', 'timeline_revision': 'v1', 'verified': True}
        self.assertTrue(self.errors(True))

    def test_stale_shot_and_asset(self):
        self.plan['timeline']['revision'] = 'v2'
        errors = self.errors(True)
        self.assertGreaterEqual(sum('stale' in e for e in errors), 2)

    def test_unlocked_narration_not_ready(self):
        self.plan['narration'] = {'kind': 'tts', 'file': '声音.bin',
                                  'timeline_revision': 'v1', 'locked': False}
        self.assertTrue(any('narration is not locked' in e for e in self.errors(True)))

    def test_missing_media(self):
        self.plan['shots'][0]['asset']['file'] = 'missing.mp4'
        self.assertEqual(self.errors(), [])
        self.assertTrue(any('file does not exist' in e for e in self.errors(True)))

    def test_waiting_external_not_ready(self):
        self.plan['shots'][0]['status'] = 'waiting_external'
        self.assertTrue(any('not verified' in e for e in self.errors(True)))

    def test_awaiting_approval_is_valid_draft_not_ready(self):
        self.plan['shots'][0]['status'] = 'awaiting_approval'
        self.assertEqual(self.errors(), [])
        self.assertTrue(any('not verified' in e for e in self.errors(True)))

    def test_extreme_gain_returns_error(self):
        self.sound()
        self.plan['sfx'][0]['gain'] = 10 ** 1000
        self.assertTrue(any('finite' in e for e in self.errors()))

    def test_shot_bounds(self):
        self.plan['shots'][0]['duration_frames'] = 91
        self.assertTrue(any('beyond timeline' in e for e in self.errors()))

    def test_frame_types(self):
        self.plan['shots'][0]['from_frame'] = True
        self.plan['timeline']['fps'] = 29.97
        self.assertGreaterEqual(len(self.errors()), 2)

    def test_duplicate_ids(self):
        second = copy.deepcopy(self.plan['shots'][0])
        second['role'] = 'overlay'
        self.plan['shots'].append(second)
        self.assertTrue(any('duplicate shot' in e for e in self.errors()))

    def test_shotcraft_requires_card_and_style(self):
        self.plan['shots'][0]['route'] = 'shotcraft'
        self.assertGreaterEqual(len(self.errors()), 2)

    def test_engine_and_style_are_optional(self):
        self.assertNotIn('engine', self.plan['shots'][0])
        self.assertEqual(self.errors(True), [])

    def test_known_engine_and_style_pass_and_export(self):
        self.plan['shots'][0].update(engine='remotion', style='flat-diagram')
        self.assertEqual(self.errors(True), [])
        result = export_manifest(self.plan, self.root, 'test-sha')
        self.assertEqual(result['shots'][0]['engine'], 'remotion')
        self.assertEqual(result['shots'][0]['style'], 'flat-diagram')

    def test_unknown_engine_rejected(self):
        self.plan['shots'][0]['engine'] = 'after-effects'
        self.assertTrue(any('engine is unsupported' in e for e in self.errors()))

    def test_anchor_shape(self):
        self.plan['shots'][0]['anchor'] = {'start': {'cue': '分类'}, 'frames': 90}
        self.assertEqual(self.errors(True), [])
        self.plan['shots'][0]['anchor'] = {'start': {'cue': '分类'}}
        self.assertTrue(any('anchor' in e for e in self.errors()))

    def test_empty_style_rejected(self):
        self.plan['shots'][0]['style'] = ' '
        self.assertTrue(any('style must be nonempty' in e for e in self.errors()))

    def test_transparent_background_rejected(self):
        self.plan['shots'][0]['asset']['alpha'] = True
        self.assertTrue(any('transparent' in e for e in self.errors()))

    def sound(self):
        self.plan['shots'][0]['audio_policy'] = 'separate'
        self.plan['sfx'] = [{'id': 'fx1', 'shot_id': 's1', 'timeline_revision': 'v1',
                             'offset_frames': 30, 'duration_frames': 15,
                             'file': '声音.bin', 'gain': 0.5}]

    def test_sound_timing(self):
        self.sound()
        self.assertEqual(self.errors(True), [])
        result = export_manifest(self.plan, self.root, 'test-sha')
        self.assertEqual(result['sfx'][0]['from_frame'], 30)
        self.assertEqual(result['sfx'][0]['start_seconds'], 1)
        self.assertEqual(result['sfx'][0]['duration_seconds'], 0.5)

    def test_orphan_sound(self):
        self.sound()
        self.plan['sfx'][0]['shot_id'] = 'absent'
        self.assertTrue(any('unknown shot_id' in e for e in self.errors()))

    def test_sound_must_fit_shot(self):
        self.sound()
        self.plan['sfx'][0]['duration_frames'] = 61
        self.assertTrue(any('beyond shot' in e for e in self.errors()))

    def test_silent_shot_cannot_add_sound(self):
        self.sound()
        self.plan['shots'][0]['audio_policy'] = 'silent'
        self.assertTrue(any('silent shot' in e for e in self.errors()))

    def test_separate_sound_cannot_disappear(self):
        self.plan['shots'][0]['audio_policy'] = 'separate'
        self.assertTrue(any('no SFX' in e for e in self.errors()))

    def test_nonfinite_gain(self):
        self.sound()
        self.plan['sfx'][0]['gain'] = float('nan')
        self.assertTrue(any('finite' in e for e in self.errors()))

    def test_export_uses_plan_root_and_does_not_mutate(self):
        before = copy.deepcopy(self.plan)
        result = export_manifest(self.plan, self.root, 'test-sha')
        self.assertEqual(result['shots'][0]['asset']['file'], str((self.root / '画面.bin').resolve()))
        self.assertEqual(result['shots'][0]['duration_seconds'], 3)
        self.assertEqual(self.plan, before)

    def test_urls_not_ready(self):
        self.plan['shots'][0]['asset']['file'] = 'https://example.com/shot.mp4'
        self.assertTrue(any('local file' in e for e in self.errors(True)))

    def test_cli_export_refuses_overwrite(self):
        source, output = self.root / 'plan.json', self.root / 'out.json'
        source.write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['export', str(source), '--out', str(output)]), 0)
            before = output.read_bytes()
            self.assertEqual(main(['export', str(source), '--out', str(output)]), 1)
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(main(['export', str(source), '--out', str(source)]), 1)
        self.assertEqual(json.loads(source.read_text(encoding='utf-8')), self.plan)

    def test_invalid_root_returns_diagnostic(self):
        self.assertTrue(validate([], self.root))
        self.plan['shots'][0]['route'] = []
        self.assertTrue(self.errors())

    def test_no_narration_cannot_reference_audio(self):
        self.plan['narration']['file'] = '声音.bin'
        self.assertTrue(self.errors(True))


class RenderCacheTests(unittest.TestCase):
    """Render keys decide which shot files survive an edit; only re-rendered shots should change."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='xumu-cache-test-')
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        source = self.root / 'shots' / 's1'
        (source / 'node_modules').mkdir(parents=True)
        (source / 'scene.tsx').write_text('export const Scene = 1;', encoding='utf-8')
        (source / 'node_modules' / 'dep.js').write_text('v1', encoding='utf-8')
        # The rendered file sits inside the input folder on purpose: it must not count as input.
        (source / 'render.mp4').write_bytes(b'synthetic render')
        (self.root / '参考.jpg').write_bytes(b'synthetic fixture')
        (self.root / '短测.mp4').write_bytes(b'synthetic fixture')
        self.plan = example()
        shot = self.plan['shots'][0]
        shot.update(inputs=['shots/s1'], props={'title': '收集 → 分类'})
        shot['asset']['file'] = 'shots/s1/render.mp4'

    def stamped(self):
        stamp_shots(self.plan, self.root, ['s1'])
        return copy.deepcopy(self.plan)

    def test_stamped_asset_survives_revision_bump(self):
        self.stamped()
        self.plan['timeline']['revision'] = 'v2'
        self.plan['shots'][0]['timeline_revision'] = 'v2'
        self.assertEqual(validate(self.plan, self.root, True), [])
        self.assertEqual(stale_report(self.plan, self.root)['fresh'], ['s1'])

    def test_outputs_and_tool_folders_do_not_change_key(self):
        self.stamped()
        (self.root / 'shots' / 's1' / 'render.mp4').write_bytes(b're-encoded render')
        (self.root / 'shots' / 's1' / 'node_modules' / 'dep.js').write_text('v2', encoding='utf-8')
        self.assertEqual(stale_report(self.plan, self.root)['fresh'], ['s1'])

    def test_source_edit_makes_asset_stale(self):
        self.stamped()
        (self.root / 'shots' / 's1' / 'scene.tsx').write_text('export const Scene = 2;', encoding='utf-8')
        stale = stale_report(self.plan, self.root)['stale']
        self.assertEqual(stale, [{'id': 's1', 'reasons': ['input changed: shots/s1']}])
        self.assertTrue(any('stale, re-render' in e for e in validate(self.plan, self.root, True)))

    def test_props_and_inner_frames_are_render_inputs(self):
        self.stamped()
        self.plan['shots'][0]['props']['title'] = '收集 → 归档'
        self.plan['shots'][0]['inner_frames'] = {'hit': 12}
        reasons = stale_report(self.plan, self.root)['stale'][0]['reasons']
        self.assertEqual(reasons, ['props changed', 'inner_frames changed'])

    def test_missing_input_is_reported(self):
        self.stamped()
        self.plan['shots'][0]['inputs'] = ['shots/absent']
        self.assertTrue(any('input does not exist' in e for e in validate(self.plan, self.root)))

    def test_diff_separates_reuse_from_rerender(self):
        old = self.stamped()
        second = copy.deepcopy(old['shots'][0])
        second.update(id='s2', role='overlay', from_frame=10, duration_frames=45, inputs=[])
        second['asset'] = {'file': 'shots/s1/render.mp4', 'timeline_revision': 'v1', 'alpha': True}
        old['shots'].append(second)
        self.plan = old
        stamp_shots(self.plan, self.root, ['s2'])
        old = copy.deepcopy(self.plan)
        new = copy.deepcopy(old)
        new['shots'][0]['from_frame'] = 5                                   # moved, same length
        new['shots'][1]['duration_frames'] = 60                             # longer: render again
        new['shots'].append(dict(copy.deepcopy(second), id='s3'))
        new['sfx'] = [{'id': 'fx1', 'shot_id': 's1'}]
        report = plan_diff(old, new, self.root, self.root)
        self.assertEqual(report['reuse_moved'], [{'id': 's1', 'from': [0, 90], 'to': [5, 90]}])
        self.assertEqual(report['rerender'], [{'id': 's2', 'reasons': ['duration_frames: 45 -> 60']}])
        self.assertEqual(report['added'], ['s3'])
        self.assertEqual(report['composite'], ['sfx changed: fx1'])
        self.assertTrue(report['recomposite'])

    def test_diff_without_key_compares_plan_fields_only(self):
        old = copy.deepcopy(self.plan)
        new = copy.deepcopy(old)
        report = plan_diff(old, new, self.root, self.root)
        self.assertEqual(report['unverified'][0]['id'], 's1')
        self.assertTrue(report['recomposite'])
        new['shots'][0]['screen_text'] = '新文案'
        report = plan_diff(old, new, self.root, self.root)
        self.assertEqual(report['rerender'], [{'id': 's1', 'reasons': ['screen_text changed']}])

    def test_diff_of_identical_stamped_plans_needs_nothing(self):
        old = self.stamped()
        report = plan_diff(old, copy.deepcopy(old), self.root, self.root)
        self.assertEqual(report['unchanged'], ['s1'])
        self.assertFalse(report['recomposite'])

    def test_cli_stamp_needs_out_or_force(self):
        source, output = self.root / 'plan.json', self.root / 'stamped.json'
        source.write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['stamp', str(source), '--shot', 's1', '--out', str(output)]), 0)
            self.assertEqual(main(['stamp', str(source), '--shot', 's1', '--out', str(output)]), 1)
            self.assertNotIn('render_key', json.loads(source.read_text(encoding='utf-8'))['shots'][0]['asset'])
            self.assertEqual(main(['stamp', str(source), '--shot', 's1', '--force']), 0)
            self.assertEqual(main(['stamp', str(source), '--shot', 'absent', '--force']), 1)
        self.assertIn('render_key', json.loads(source.read_text(encoding='utf-8'))['shots'][0]['asset'])


if __name__ == '__main__':
    unittest.main()
