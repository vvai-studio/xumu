"""临时项目和假的 delegate.py。只测派活契约，不调用真实 runner。"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import dispatch


FAKE = r'''
import argparse
import json
import os
from pathlib import Path
import sys
import time

parser = argparse.ArgumentParser()
parser.add_argument('run', choices=['run'])
parser.add_argument('--workspace', required=True, type=Path)
parser.add_argument('--file', required=True, action='append')
parser.add_argument('--prompt', required=True)
parser.add_argument('--runner', required=True)
parser.add_argument('--session')
parser.add_argument('--timeout', required=True, type=int)
parser.add_argument('--json', action='store_true', required=True)
if os.environ.get('FAKE_FLAGS') != 'old':
    parser.add_argument('--model')
    parser.add_argument('--effort')
args = parser.parse_args()
edit = args.workspace
assert edit.is_absolute()
job, brief, manifest = [edit / f for f in args.file]
assert job.is_file() and brief.is_file() and manifest.is_file()
out = job.parent / 'out'
(edit.parent / 'argv.json').write_text(json.dumps(sys.argv[1:]), encoding='utf-8')
mode = os.environ.get('FAKE_MODE', 'OK')
if mode == 'sleep':
    time.sleep(8)
if mode == 'invalid':
    print('no JSON')
    sys.exit(0)
if mode == 'own-timeout':
    print(json.dumps(dict(status='failed', exit_code=124, error='Timeout expired after 1s', contract_version=1)))
    sys.exit(124)
if mode in ('NEEDS_ONBOARDING', 'NEEDS_RUNNER_CHOICE', 'NEEDS_ROLE_CHOICE', 'USE_HOST', 'ERROR'):
    print(json.dumps(dict(status=mode, candidates=['x', 'y'], message='请总控处理', contract_version=1)))
    sys.exit(12)
if mode == 'violate':
    (edit / 'director.json').write_text('bad', encoding='utf-8')
    (edit / '新增.txt').touch()
    (edit / 'old.txt').unlink()
if mode == 'plan':
    (edit / 'visual-plan.json').write_text('{"revision": 2}', encoding='utf-8')
(out / 'proof.txt').write_text('验收证据', encoding='utf-8')
print(json.dumps(dict(status='OK', contract_version=1, runner=args.runner, session_id='round-one',
                      output_path='run/out.md', result_path='run/result.json',
                      elapsed_seconds=0.01, actual_model='observed')))
'''


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


class DispatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='xumu-dispatch-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.edit = self.root / '测试 edit'
        self.edit.mkdir()
        self.coord = self.edit / 'coord'
        self.brief = self.root / 'brief 说明.md'
        self.brief.write_text('请看四帧。', encoding='utf-8')
        self.plan = self.edit / 'visual-plan.json'
        self.plan.write_bytes(b'{}')
        self.fake = self.root / 'fake delegate.py'
        self.fake.write_text(FAKE, encoding='utf-8')
        env = mock.patch.dict(os.environ, XUMU_DELEGATE=str(self.fake), FAKE_MODE='OK', FAKE_FLAGS='new')
        env.start()
        self.addCleanup(env.stop)

    def cli(self, command, *argv, job='s01', code=0):
        args = [command, '--edit', str(self.edit)]
        if command not in ('usage', 'status', 'resume'):
            args += ['--job', job]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                actual = dispatch.main(args + list(argv))
            except SystemExit as exc:
                actual = exc.code
        self.assertEqual(actual, code, out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def new(self, *argv, job='s01', runner='fake', role='shot', code=0):
        return self.cli('new', '--role', role, '--runner', runner, '--brief', str(self.brief),
                        *argv, job=job, code=code)

    def folder(self, job='s01', attempt=1):
        return self.coord / 'jobs' / job / f'a{attempt}'

    def usage(self):
        return [json.loads(line) for line in self.cli('usage').splitlines()]

    def test_new_external_run_and_accept_leave_merge_to_owner(self):
        clip = self.edit / '参考 1.txt'
        clip.write_bytes(b'abc')
        self.new('--model', 'wanted', '--effort', 'high', '--requires', '看帧', '--timeout', '42',
                 '--input', clip.name, '对照')
        folder = self.folder()
        job = read(folder / 'job.json')
        self.assertEqual(job['plan_sha256'], hashlib.sha256(b'{}').hexdigest())
        self.assertEqual(job['write_allow'], ['coord/jobs/s01/a1/out/**'])
        self.assertEqual(job['requires'], ['看帧'])
        self.assertEqual((folder / 'brief.md').read_bytes(), self.brief.read_bytes())
        self.assertEqual(read(folder / 'in/files.json'), [
            dict(path=clip.name, size=3, sha256=hashlib.sha256(b'abc').hexdigest(), purpose='对照')])
        self.new(code=2)
        self.assertIn('returned', self.cli('run'))
        argv = read(self.root / 'argv.json')
        for flag, value in [('--model', 'wanted'), ('--effort', 'high'), ('--timeout', '42'), ('--runner', 'fake')]:
            self.assertEqual(argv[argv.index(flag) + 1], value)
        receipt = read(folder / 'receipt.json')
        self.assertEqual(receipt['inside'], ['coord/jobs/s01/a1/out/proof.txt'])
        self.assertEqual(receipt['outside'], [])
        self.assertEqual(receipt['session_id'], 'round-one')
        self.assertEqual(receipt['output_path'], 'run/out.md')
        self.assertEqual(receipt['result_path'], 'run/result.json')
        self.assertEqual(receipt['elapsed_seconds'], 0.01)
        self.assertIn('s01/a1\tshot\tfake\treturned\t0\t否', self.cli('status'))
        self.cli('run', code=2)
        self.cli('collect', code=2)
        self.assertIn('accepted', self.cli('accept'))
        self.assertEqual(read(folder / 'decision.json'), {'status': 'accepted'})
        self.assertFalse((self.edit / 'proof.txt').exists())
        self.cli('reject', '--reason', '不能重写决定', code=2)
        row, = self.usage()
        self.assertEqual(row, dict(job='s01', attempt=1, role='shot', runner='fake', event='run',
                                  model_requested='wanted', effort_requested='high', actual_model='observed',
                                  started_at=receipt['started_at'], ended_at=receipt['ended_at'],
                                  wall_seconds=receipt['wall_seconds'], returns=0, status='returned'))
        self.assertGreaterEqual(row['wall_seconds'], 0)

    def test_old_cli_and_explicit_path(self):
        os.environ.update(FAKE_FLAGS='old', XUMU_DELEGATE='missing')
        self.new('--model', 'wanted', '--effort', 'high')
        self.cli('run', '--delegate', str(self.fake))
        argv = read(self.root / 'argv.json')
        self.assertNotIn('--model', argv)
        self.assertNotIn('--effort', argv)
        self.assertEqual(read(self.folder() / 'receipt.json')['actual_model'], 'unknown')
        self.assertEqual(self.usage()[0]['actual_model'], 'unknown')

    def test_delegate_search_and_missing_hint(self):
        del os.environ['XUMU_DELEGATE']
        with mock.patch.object(dispatch, 'SKILLS', self.root / 'skills'), mock.patch.object(Path, 'home', return_value=self.root):
            self.new()
            message = self.cli('run', code=1)
            self.assertIn('找不到 vv-switch-model', message)
            self.assertIn('--delegate', message)
            self.assertEqual(self.usage()[0]['status'], 'ERROR')
            sibling = self.root / 'skills/vv-switch-model/scripts/delegate.py'
            sibling.parent.mkdir(parents=True)
            sibling.write_bytes(self.fake.read_bytes())
            self.new()
            self.cli('run')
            self.assertTrue((self.folder(attempt=2) / 'out/proof.txt').is_file())

    def test_stop_statuses_return_whole_object_even_on_nonzero_exit(self):
        for status in ('NEEDS_ONBOARDING', 'NEEDS_RUNNER_CHOICE', 'NEEDS_ROLE_CHOICE', 'USE_HOST', 'ERROR'):
            with self.subTest(status=status):
                os.environ['FAKE_MODE'] = status
                self.new(job=status)
                reply = json.loads(self.cli('run', job=status, code=1))
                self.assertEqual(reply, dict(status=status, candidates=['x', 'y'], message='请总控处理', contract_version=1))
                receipt = read(self.folder(status) / 'receipt.json')
                self.assertEqual(receipt['response'], reply)
                self.assertEqual(receipt['status'], status)
                self.cli('accept', job=status, code=2)
        self.assertEqual(len(self.usage()), 5)

    def test_invalid_json_is_not_a_return(self):
        os.environ['FAKE_MODE'] = 'invalid'
        self.new()
        self.assertIn('JSON', self.cli('run', code=1))
        self.assertEqual(self.usage()[0]['status'], 'ERROR')

    def test_violation_lists_new_changed_deleted_without_restoring(self):
        os.environ['FAKE_MODE'] = 'violate'
        (self.edit / 'director.json').write_bytes(b'{}')
        (self.edit / 'old.txt').touch()
        self.new()
        self.assertIn('violated', self.cli('run', code=1))
        receipt = read(self.folder() / 'receipt.json')
        self.assertEqual(receipt['outside'], ['director.json', 'old.txt', '新增.txt'])
        self.assertEqual((self.edit / 'director.json').read_bytes(), b'bad')
        self.assertEqual(self.usage()[0]['status'], 'violated')
        self.cli('accept', code=2)

    def test_changed_plan_is_both_stale_and_outside(self):
        os.environ['FAKE_MODE'] = 'plan'
        self.new()
        self.cli('run', code=1)
        receipt = read(self.folder() / 'receipt.json')
        self.assertTrue(receipt['stale'])
        self.assertEqual(receipt['status'], 'violated')
        self.assertEqual(receipt['outside'], ['visual-plan.json'])
        self.assertIn('计划过期（stale）：s01/a1', self.cli('resume'))
        self.cli('accept', code=2)

    def test_host_no_delegate_and_resume_before_and_after_collect(self):
        self.plan.unlink()
        (self.edit / '成片.mp4').touch()
        self.assertIn('不能从成片存在倒推确认', self.cli('resume'))
        self.assertFalse(self.coord.exists())
        self.new('--timeout', '2', runner='host')
        with mock.patch.object(dispatch, 'find_delegate', side_effect=AssertionError('host 不找 CLI')):
            self.assertIn('由宿主子 agent 执行，做完后运行 collect', self.cli('run'))
        row, = self.usage()
        self.assertEqual(row['status'], 'running')
        for field in ('ended_at', 'wall_seconds', 'model_requested', 'effort_requested'):
            self.assertIsNone(row[field])
        self.assertEqual(row['actual_model'], 'unknown')
        with mock.patch.object(dispatch, 'now', return_value='2099-12-01T00:00:00+00:00'):
            report = self.cli('resume')
            self.assertIn('在途：s01/a1', report)
            self.assertIn('超时没消息：s01/a1', report)
            self.assertIn('collect', report)
        (self.folder() / 'out/qc.md').touch()
        self.cli('collect')
        report = self.cli('resume')
        self.assertIn('交回未验：s01/a1', report)
        self.assertIn('accept', report)
        first, last = self.usage()
        self.assertEqual(last['event'], 'collect')
        self.assertEqual(last['started_at'], first['started_at'])
        self.assertEqual(last['status'], 'returned')
        self.plan.write_bytes(b'{}')
        self.assertIn('计划过期（stale）：s01/a1', self.cli('resume'))
        self.cli('accept', code=2)

    def test_timeout_keeps_receipt_and_does_not_retry(self):
        os.environ['FAKE_MODE'] = 'sleep'
        self.new('--timeout', '1')
        with mock.patch.object(dispatch, 'GRACE', 0):
            self.assertIn('TIMEOUT', self.cli('run', code=1))
        self.assertEqual(read(self.folder() / 'receipt.json')['status'], 'timeout')
        self.assertIn('超时没消息：s01/a1', self.cli('resume'))
        self.assertEqual(self.usage()[0]['status'], 'timeout')
        self.cli('accept', code=2)
        self.cli('run', code=2)

    def test_delegate_reporting_its_own_timeout_counts_as_timeout(self):
        os.environ['FAKE_MODE'] = 'own-timeout'
        self.new('--timeout', '1')
        self.cli('run', code=1)
        self.assertEqual(read(self.folder() / 'receipt.json')['status'], 'timeout')

    def test_hash_small_files_but_not_large_media(self):
        small = self.edit / 'a.txt'
        small.write_bytes(b'ab')
        mtime = small.stat().st_mtime_ns
        (self.edit / 'big.mp4').write_bytes(b'x' * 1024 * 1024)
        self.new(runner='host')
        self.cli('run')
        files = read(self.folder() / 'snapshot.json')['files']
        self.assertEqual(files['a.txt'], dict(size=2, mtime_ns=mtime, sha256=hashlib.sha256(b'ab').hexdigest()))
        self.assertNotIn('sha256', files['big.mp4'])
        small.write_bytes(b'cd')
        os.utime(small, ns=(mtime, mtime))
        self.assertIn('a.txt', self.cli('collect', code=1))

    def test_overlapping_paths_and_globs_rejected_before_files_exist(self):
        self.new('--allow', 'shots/s01/', '--allow', 'frames/**/s0?-*.png')
        for pattern in ('coord/jobs/s01/a1/out/', 'shots/s01/x.txt', 'shots/*/', 'shots\\s01\\**', 'frames/s02-x.png',
                        'frames/sub/s*-a.png', 'frames/sub/**'):
            with self.subTest(pattern=pattern):
                self.assertIn('s01/a1', self.new('--allow', pattern, job='s02', code=2))
                self.assertFalse(self.folder('s02').exists())
        self.new('--allow', 'shots/s02/', '--allow', 'frames/s1?-*.png', job='s02')

    def test_paths_cannot_escape_or_claim_owner_files(self):
        for raw in ('../outside', '/tmp/a', 'C:\\file', 'dir/../x', 'coord/jobs/x/', '*.json', 'keeps.json',
                    'edl_voice.json', 'assets.json', 'compose/hyperframes/index.html', 'timeline.json'):
            with self.subTest(raw=raw):
                self.new('--allow', raw, code=2)
        self.new('--input', '../brief 说明.md', '说明', code=2)
        self.new(job='../escape', code=2)
        self.assertFalse(self.coord.exists())

    def test_interleaved_workers_with_disjoint_scopes_and_a_finished_job(self):
        self.new('--allow', 'shots/one/*.html', runner='host')
        self.cli('run')
        self.new('--allow', 'shots/two/', runner='host', job='s02')
        self.cli('run', job='s02')
        for key, path in [('s01', 'shots/one/a.html'), ('s02', 'shots/two/still/1.png')]:
            (self.folder(key) / 'out/notes.txt').touch()
            (self.edit / path).parent.mkdir(parents=True)
            (self.edit / path).touch()
        self.cli('collect', job='s02')
        self.cli('accept', job='s02')
        self.cli('collect')
        self.assertEqual(read(self.folder() / 'receipt.json')['inside'],
                         ['coord/jobs/s01/a1/out/notes.txt', 'shots/one/a.html'])
        self.assertEqual(read(self.folder('s02') / 'receipt.json')['inside'],
                         ['coord/jobs/s02/a1/out/notes.txt', 'shots/two/still/1.png'])
        self.cli('accept')
        self.new('--allow', 'shots/two/', job='s03', runner='host')
        self.cli('run', job='s03')
        (self.folder('s02') / 'out/notes.txt').write_bytes(b'bad')
        self.assertIn('s02/a1/out/notes.txt', self.cli('collect', job='s03', code=1))

    def test_accounting_only_exempts_the_dispatcher_append(self):
        self.new(runner='host')
        self.cli('run')
        self.new(job='s02')
        self.cli('run', job='s02')
        self.cli('collect')
        self.assertEqual(len(self.usage()), 3)
        self.new(job='s03', runner='host')
        self.cli('run', job='s03')
        log = self.coord / 'usage.jsonl'
        log.write_bytes(log.read_bytes().replace(b's01', b's04'))
        self.assertIn('coord/usage.jsonl', self.cli('collect', job='s03', code=1))

    def test_forged_host_start_line_is_outside(self):
        self.new(runner='host')
        self.cli('run')
        log = self.coord / 'usage.jsonl'
        log.write_bytes(log.read_bytes().replace(b'running', b'accepted'))
        self.assertIn('coord/usage.jsonl', self.cli('collect', code=1))

    def test_two_returns_then_reclaim_and_session_continuation(self):
        for attempt in (1, 2, 3):
            self.new()
            self.cli('run', *(['--session', 'round-one'] if attempt > 1 else []))
            if attempt > 1:
                argv = read(self.root / 'argv.json')
                self.assertEqual(argv[argv.index('--session') + 1], 'round-one')
            self.cli('reject', '--reason', '截帧少了末帧')
            decision = read(self.folder(attempt=attempt) / 'decision.json')
            self.assertEqual(decision, dict(status='reclaimed' if attempt == 3 else 'rejected',
                                            reason='截帧少了末帧', returns=min(2, attempt)))
        self.assertEqual([r['returns'] for r in self.usage()], [0, 1, 2])
        self.assertIn('reclaimed', self.new(code=2))
        self.assertFalse(self.folder(attempt=4).exists())

    def test_session_cannot_cross_runner_job_or_final_review(self):
        self.new()
        self.cli('run')
        self.cli('reject', '--reason', '缺图')
        self.new(runner='another')
        self.assertIn('runner', self.cli('run', '--session', 'round-one', code=2))
        self.new(job='s02')
        self.cli('run', '--session', 'round-one', job='s02', code=2)
        self.new(job='review', role='final-qc')
        self.cli('run', job='review')
        self.cli('reject', '--reason', '缺证据', job='review')
        self.new(job='review', role='final-qc')
        self.assertIn('独立终检', self.cli('run', '--session', 'round-one', job='review', code=2))


if __name__ == '__main__':
    unittest.main()
