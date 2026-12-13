#!/usr/bin/env python3
"""总控的派活单。每次尝试只新建文件，先后看派活单、快照、回执和验收决定。"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


SKILLS = Path(__file__).resolve().parents[2]
PLAN = 'visual-plan.json'
OWNER_ONLY = (PLAN, 'director.json', 'project.md', 'assets.json', 'timeline*.json',
              'keeps*.json', 'edl*.json', '*.edl', 'cue_chars.json', 'sections.json', 'rhythm.json',
              'index.html', 'data.json', 'compose/**', 'hyperframes/**', 'remotion/**', 'coord/**')
CHOICES = ('NEEDS_ONBOARDING', 'NEEDS_RUNNER_CHOICE', 'NEEDS_ROLE_CHOICE', 'USE_HOST')
CLOSED = ('accepted', 'rejected', 'reclaimed')
GRACE = 60  # 秒。对方脚本到点后自己收尾，这里比它多等这么久再判超时


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds')


def seconds(start, end):
    return round((dt.datetime.fromisoformat(end) - dt.datetime.fromisoformat(start)).total_seconds(), 3)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except ValueError as exc:
        raise ValueError(f'{path} 读不成 JSON：{exc}') from exc


def save(path, data):
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def plan_sha(edit):
    plan = edit / PLAN
    return sha256(plan) if plan.is_file() else None


def relative(edit, raw, glob=False):
    name = raw.replace('\\', '/').removesuffix('/')
    if (':' in name or any(not p or p.endswith(('.', ' ')) for p in name.split('/'))
            or not glob and ('*' in name or '?' in name)):
        raise ValueError(f'{raw} 要用相对 --edit 的路径，不能带盘符、空段或 .、..')
    path = edit
    for part in name.split('/'):
        if '*' in part or '?' in part:
            break
        path /= part
        if path.resolve() != path:
            raise ValueError(f'{raw} 经过链接 {path}，请直接给项目里的路径')
    if glob and (raw.endswith(('/', '\\')) or (path == edit / name and path.is_dir())):
        name += '/**'
    return name


def intersect(a, b, star, equal):
    """两条通配能否匹配同一串。星号可跳过，也可吃掉对面一项，含尚未创建的文件。"""
    pending = [(0, 0)]
    seen = set()
    while pending:
        i, j = pending.pop()
        if (i, j) in seen:
            continue
        seen.add((i, j))
        if i == len(a) and j == len(b):
            return True
        if i < len(a) and a[i] == star:
            pending.append((i + 1, j))
            if j < len(b):
                pending.append((i, j + 1))
        elif j < len(b) and b[j] == star:
            pending.append((i, j + 1))
            if i < len(a):
                pending.append((i + 1, j))
        elif i < len(a) and j < len(b) and equal(a[i], b[j]):
            pending.append((i + 1, j + 1))
    return False


def overlap(left, right):
    def segment(a, b):
        if not any(c in a + b for c in '*?'):
            return a == b
        return intersect(a, b, '*', lambda x, y: x == y or '?' in (x, y))

    return intersect(left.casefold().split('/'), right.casefold().split('/'), '**', segment)


def label(job):
    return f"{job['job']}/a{job['attempt']}"


def latest(edit):
    """每单只看最近一次。没有决定的看回执，没有回执的看是否已拍快照。"""
    jobs = {}
    for path in sorted((edit / 'coord/jobs').glob('*/a*/job.json')):
        relative(edit, path.relative_to(edit).as_posix())
        job = read_json(path)
        if not isinstance(job, dict) or not all(k in job for k in
                ('job', 'attempt', 'role', 'runner', 'write_allow', 'timeout', 'plan_sha256', 'returns')):
            raise ValueError(f'{path} 派活单字段不全')
        if label(job) != path.parent.relative_to(edit / 'coord/jobs').as_posix():
            raise ValueError(f'{path} 的 job 或 attempt 和目录不一致')
        key = job['job'].casefold()
        if key not in jobs or job['attempt'] > jobs[key]['attempt']:
            jobs[key] = dict(job, folder=path.parent, status='queued')
    for job in jobs.values():
        folder = job['folder']
        if (folder / 'receipt.json').exists():
            job.update(read_json(folder / 'receipt.json'))
        elif (folder / 'snapshot.json').exists():
            job['status'] = 'running'
        if (folder / 'decision.json').exists():
            job.update(read_json(folder / 'decision.json'))
        job['folder'] = folder
    return jobs


def new(args, jobs):
    edit = args.edit
    prev = jobs.get(args.job.casefold())
    if prev and prev['status'] not in ('rejected', *CHOICES, 'ERROR'):
        raise ValueError(f"{label(prev)} 已是 {prev['status']}，不能重派或覆盖")
    if prev and (args.job != prev['job'] or args.role != prev['role']):
        raise ValueError(f"{label(prev)} 返工须沿用原编号和角色 {prev['role']}")
    attempt = prev['attempt'] + 1 if prev else 1
    folder = edit / 'coord/jobs' / args.job / f'a{attempt}'
    prefix = folder.relative_to(edit).as_posix()
    relative(edit, prefix)
    allow = [prefix + '/out/**'] + [relative(edit, raw, glob=True) for raw in args.allow]
    for other in jobs.values():
        if other['status'] in (*CLOSED, *CHOICES, 'ERROR'):
            continue
        for pattern in allow:
            for taken in other['write_allow']:
                if overlap(pattern, taken):
                    raise ValueError(f'可写范围 {pattern} 与 {label(other)} 的 {taken} 重叠')
    for pattern in allow[1:]:
        for reserved in OWNER_ONLY:
            if overlap(pattern, reserved):
                raise ValueError(f'--allow {pattern} 涵盖总控保留的 {reserved}')

    brief = args.brief.read_bytes()
    files = []
    for raw, purpose in args.input:
        name = relative(edit, raw)
        path = edit / name
        if not path.is_file():
            raise ValueError(f'--input {path} 不是文件')
        files.append(dict(path=name, size=path.stat().st_size, sha256=sha256(path), purpose=purpose))
    job = dict(job=args.job, attempt=attempt, role=args.role, runner=args.runner,
               model_requested=args.model, effort_requested=args.effort, requires=args.requires,
               timeout=args.timeout, write_allow=allow, plan_sha256=plan_sha(edit),
               returns=prev['returns'] if prev else 0)
    folder.mkdir(parents=True)
    (folder / 'in').mkdir()
    (folder / 'out').mkdir()
    with (folder / 'brief.md').open('xb') as f:
        f.write(brief)
    save(folder / 'in/files.json', files)
    save(folder / 'job.json', job)
    print(f'{label(job)}  queued  {prefix}/')


def snapshot(edit):
    files = {}

    def walk(folder):
        for path in folder.iterdir():
            try:
                info = path.lstat()
                link = stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                if not link and stat.S_ISDIR(info.st_mode):
                    walk(path)
                    continue
                entry = dict(size=info.st_size, mtime_ns=info.st_mtime_ns)
                if link:
                    entry['link'] = True
                elif stat.S_ISREG(info.st_mode) and info.st_size < 1024 * 1024:
                    entry['sha256'] = sha256(path)
                files[path.relative_to(edit).as_posix()] = entry
            except FileNotFoundError:  # 并行工人刚移走了临时文件
                continue
    walk(edit)
    return files


def usage_row(job, event, outcome):
    row = {k: job[k] for k in ('job', 'attempt', 'role', 'runner', 'model_requested',
                               'effort_requested', 'returns')}
    row.update(event=event, status=outcome['status'], actual_model=outcome.get('actual_model', 'unknown'),
               started_at=outcome['started_at'], ended_at=outcome.get('ended_at'), wall_seconds=outcome.get('wall_seconds'))
    return row


def log_usage(edit, job, event, outcome):
    with (edit / relative(edit, 'coord/usage.jsonl')).open('a', encoding='utf-8') as f:
        f.write(json.dumps(usage_row(job, event, outcome), ensure_ascii=False) + '\n')


def usage_appended(edit, before, after):
    """只放过本次派出或交回追加的行，原有的账仍须比对。"""
    log = 'coord/usage.jsonl'
    old, current = before.get(log, {}), after.get(log, {})
    size = old.get('size', 0)
    if current.get('link') or current.get('size', 0) <= size:
        return False
    with (edit / log).open('rb') as f:
        if 'sha256' in old and hashlib.sha256(f.read(size)).hexdigest() != old['sha256']:
            return False
        f.seek(size)
        seen = set()
        try:
            for line in f.read(current['size'] - size).splitlines():
                row = json.loads(line)
                prefix = f'coord/jobs/{label(row)}/'
                if prefix + 'job.json' not in after:
                    return False
                source = read_json(edit / prefix / 'job.json')
                host = source['runner'] == 'host'
                start = host and row['event'] == 'run'
                record = prefix + ('snapshot.json' if start else 'receipt.json')
                if record in before or record in seen:
                    return False
                seen.add(record)
                outcome = read_json(edit / record)
                if start:
                    outcome = dict(started_at=outcome['started_at'], status='running')
                if row != usage_row(source, 'collect' if host and not start else 'run', outcome):
                    return False
        except (KeyError, TypeError, ValueError, OSError):
            return False
    return True


def changes(edit, job, before, after):
    changed = {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)}
    # 总控自己追加的账和新建的派活文件不算工人改动。已存在的派活单仍须比对。
    others = []
    for name in after:
        if not re.fullmatch(r'coord/jobs/[^/]+/a\d+/job.json', name):
            continue
        prefix = name[:-len('job.json')]
        if prefix == f'coord/jobs/{label(job)}/':
            changed.discard(prefix + 'snapshot.json')
            continue
        for item in ('job.json', 'brief.md', 'in/files.json', 'snapshot.json', 'receipt.json', 'decision.json'):
            if prefix + item not in before:
                changed.discard(prefix + item)
        # 只扣除本次快照区间内真正在跑的单，不能放过改动旧单的文件。
        if prefix + 'snapshot.json' in after and prefix + 'receipt.json' not in before and name not in changed:
            others.extend(read_json(edit / name)['write_allow'])
    log = 'coord/usage.jsonl'
    if log in changed and usage_appended(edit, before, after):
        changed.remove(log)
    inside, outside = [], []
    for name in sorted(changed):
        if any(overlap(p, name) for p in others):
            continue
        if not after.get(name, {}).get('link') and any(overlap(p, name) for p in job['write_allow']):
            inside.append(name)
        else:
            outside.append(name)
    return inside, outside


def find_delegate(given):
    script = given or os.environ.get('XUMU_DELEGATE')
    if script:
        path = Path(script).expanduser().resolve()
        if path.is_file():
            return path
        raise ValueError(f'找不到 vv-switch-model 的 delegate.py：{path}，请检查 --delegate 或 XUMU_DELEGATE')
    roots = [SKILLS, *(Path.home() / name / 'skills' for name in ('.claude', '.codex', '.agents'))]
    for root in roots:
        path = root / 'vv-switch-model/scripts/delegate.py'
        if path.is_file():
            return path
    raise ValueError('找不到 vv-switch-model/scripts/delegate.py。用 --delegate 或 XUMU_DELEGATE 指定，'
                     '或由总控改派 host、自己做。')


def check_session(args, job):
    if not args.session:
        return
    if job['runner'] == 'host' or job['role'] == 'final-qc' or job['attempt'] == 1:
        raise ValueError('--session 只用于同一外部 runner 返工，独立终检须开新会话')
    prev = job['folder'].parent / f"a{job['attempt'] - 1}"
    receipt = prev / 'receipt.json'
    if (read_json(prev / 'job.json')['runner'] != job['runner'] or not receipt.is_file()
            or read_json(receipt).get('session_id') != args.session):
        raise ValueError(f'--session 须与 {prev} 上次的 runner 和 session_id 一致')


def delegate(args, job):
    cmd = [sys.executable, str(find_delegate(args.delegate)), 'run']
    options = dict(cwd=args.edit, capture_output=True, text=True, encoding='utf-8-sig', errors='replace',
                   env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    help_run = subprocess.run([*cmd, '--help'], timeout=job['timeout'], **options)
    if help_run.returncode:
        raise ValueError(f"{cmd[1]} run --help 失败：{help_run.stderr.strip()}")
    flags = set(re.findall(r'--[\w-]+', help_run.stdout))
    cmd += ['--runner', job['runner'], '--workspace', str(args.edit), '--timeout', str(job['timeout']), '--json']
    for flag in ('model', 'effort'):
        requested = job[flag + '_requested']
        if requested and '--' + flag in flags:
            cmd += ['--' + flag, requested]
    if args.session:
        cmd += ['--session', args.session]
    prefix = job['folder'].relative_to(args.edit).as_posix()
    for item in ('job.json', 'brief.md', 'in/files.json'):
        cmd += ['--file', f'{prefix}/{item}']
    cmd += ['--prompt', f"按 {prefix}/brief.md 完成这一次派活。只准写 job.json 中 write_allow 列出的范围"
            f"（相对工作区，默认 {prefix}/out/），其余只读。不再派活，不付费，不发布。"
            "交回改动文件、检查结果、证据路径和未完成项。"]
    # 对方脚本自己按 --timeout 收尾并结束它启动的 CLI；这里多等一分钟，免得先杀掉脚本、留下还在写的 CLI。
    result = subprocess.run(cmd, timeout=job['timeout'] + GRACE, **options)
    try:
        reply = json.loads(result.stdout)
    except ValueError as exc:
        raise ValueError(f'{cmd[1]} run --json 没有返回单个 JSON 对象：{exc}') from exc
    if not isinstance(reply, dict) or not isinstance(reply.get('status'), str):
        raise ValueError(f'{cmd[1]} run --json 缺少 status')
    status = reply['status'].upper()
    if status in (*CHOICES, 'ERROR'):
        outcome = status
    elif status in ('TIMEOUT', 'TIMED_OUT') or reply.get('exit_code') == 124:  # 124：对方脚本自己判的超时
        outcome = 'timeout'
    elif (result.returncode == 0 and reply.get('contract_version', 1) == 1
          and status in ('OK', 'SUCCESS', 'SUCCEEDED', 'COMPLETED', 'DONE')):
        outcome = 'returned'
    else:
        outcome = 'ERROR'
    model = (reply.get('actual_model') or reply.get('model')) if '--model' in flags else None
    return outcome, reply, model or 'unknown'


def collect(args, job, baseline, status='returned', reply=None, model='unknown'):
    inside, outside = changes(args.edit, job, baseline, snapshot(args.edit))
    stale = plan_sha(args.edit) != job['plan_sha256']
    end = now()
    receipt = dict(status='violated' if outside else status, stale=stale, inside=inside, outside=outside,
                   started_at=job['started_at'], ended_at=end, wall_seconds=seconds(job['started_at'], end),
                   actual_model=model)
    if reply is not None:
        receipt['runner_status'] = reply['status']
        for key in ('session_id', 'output_path', 'result_path', 'elapsed_seconds'):
            receipt[key] = reply.get(key)
        if status != 'returned':
            receipt['response'] = reply
            print(json.dumps(reply, ensure_ascii=False))
    save(job['folder'] / 'receipt.json', receipt)
    log_usage(args.edit, job, args.command, receipt)
    if status == 'returned' or outside:
        print(f"{label(job)}  {receipt['status']}  范围内 {len(inside)} 项，越界 {len(outside)} 项，"
              f"stale={'是' if stale else '否'}", file=sys.stdout if status == 'returned' else sys.stderr)
        for path in outside:
            print(f'越界：{path}', file=sys.stderr)
    return int(bool(outside or stale or status != 'returned'))


def run(args, job):
    if job['status'] != 'queued':
        raise ValueError(f"{label(job)} 已是 {job['status']}，不能重复 run")
    check_session(args, job)
    if plan_sha(args.edit) != job['plan_sha256']:
        raise ValueError(f'{label(job)} 建单后 {PLAN} 已变，先 reject，再按新计划建单')
    baseline = snapshot(args.edit)
    job['started_at'] = now()
    save(job['folder'] / 'snapshot.json', dict(started_at=job['started_at'], files=baseline))
    if job['runner'] == 'host':
        log_usage(args.edit, job, 'run', dict(status='running', started_at=job['started_at']))
        print(f'{label(job)}  running  由宿主子 agent 执行，做完后运行 collect')
        return 0
    try:
        result = delegate(args, job)
    except subprocess.TimeoutExpired:
        result = 'timeout', dict(status='TIMEOUT', message=f"{label(job)} 超过 {job['timeout']} 秒，请核对进程"), 'unknown'
    except (ValueError, OSError) as exc:
        result = 'ERROR', dict(status='ERROR', message=str(exc)), 'unknown'
    return collect(args, job, baseline, *result)


def decide(args, job):
    status = job['status']
    if args.command == 'accept':
        if status != 'returned' or job.get('stale') or plan_sha(args.edit) != job['plan_sha256']:
            raise ValueError(f"{label(job)} 不能验收（{status}），须已交回、未越界且 {PLAN} 未过期")
        decision = dict(status='accepted')
    else:
        if status in (*CLOSED, 'running') or not args.reason.strip():
            raise ValueError(f"{label(job)} 当前 {status}，须先收齐回执且 --reason 不能为空，不能重复退回")
        count = job['returns']
        decision = dict(status='reclaimed' if count >= 2 else 'rejected',
                        reason=args.reason, returns=min(count + 1, 2))
    save(job['folder'] / 'decision.json', decision)
    print(f"{label(job)}  {decision['status']}")


def report(edit, jobs, resume):
    plan, end = plan_sha(edit), now()
    if not resume:
        print('任务\t角色\trunner\t状态\t退回次数\tstale\t耗时(秒)')
    groups = {k: [] for k in ('待派', '在途', '交回未验', '计划过期（stale）', '超时没消息', '越界作废', '待处理')}
    for job in jobs.values():
        key, status = label(job), job['status']
        stale = job.get('stale') or (status not in CLOSED and job['plan_sha256'] != plan)
        elapsed = job.get('wall_seconds')
        if status == 'running':
            elapsed = seconds(read_json(job['folder'] / 'snapshot.json')['started_at'], end)
        if not resume:
            print('\t'.join(map(str, (key, job['role'], job['runner'], status, job['returns'],
                                     '是' if stale else '否', '-' if elapsed is None else elapsed))))
            continue
        if stale and status not in CLOSED:
            groups['计划过期（stale）'].append(key)
        if status == 'timeout' or (status == 'running' and elapsed >= job['timeout']):
            groups['超时没消息'].append(key)
        if status in ('queued', 'running', 'returned', 'violated'):
            group = {'queued': '待派', 'running': '在途', 'returned': '交回未验', 'violated': '越界作废'}[status]
            groups[group].append(key)
        elif status not in ('accepted', 'timeout'):
            groups['待处理'].append(f"{key}（{status} {job.get('reason', '')}）")
    if resume:
        for group, items in groups.items():
            print(f"{group}：{'、'.join(items) or '无'}")
        print('下一步：读 project.md，核对 director.json、计划和实际确认记录。不能从成片存在倒推确认。')
        if groups['超时没消息'] or groups['在途']:
            print('先查在途和超时的进程，确认工人已停再 collect 尚无回执的单，不重复启动。')
        if groups['越界作废'] or groups['计划过期（stale）']:
            print('核对 receipt.json 的越界文件和计划差异，暂停采纳。由总控决定恢复、退回或收回。')
        if groups['交回未验']:
            print('逐单复看实物并重跑检查，再 accept 或 reject --reason。')
        if groups['待处理']:
            print('查回执或退回原因，按原样处理选择和错误。退回后用 new 返工，reclaimed 由总控接手。')
        if groups['待派']:
            print('核对待派单的输入和可写范围，再 run。')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name, help_text in [('new', '新建派活单或另起一次返工'), ('run', '拍快照并派出'),
                            ('collect', '核对改动、写回执'), ('accept', '总控验收，不合并'),
                            ('reject', '总控退回或收回'), ('status', '查看各单最新状态'),
                            ('resume', '列出断点与待办'), ('usage', '查看每次 run / collect 的账')]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument('--edit', required=True, type=Path, help='项目的 edit 目录')
        if name not in ('status', 'resume', 'usage'):
            p.add_argument('--job', required=True, help='任务编号，返工沿用原编号')
        if name == 'new':
            p.add_argument('--role', required=True, help='工人角色，独立终检用 final-qc')
            p.add_argument('--runner', required=True, help='host 或指定的外部 runner')
            p.add_argument('--brief', required=True, type=Path, help='总控写好的说明文件')
            p.add_argument('--model')
            p.add_argument('--effort')
            p.add_argument('--requires', action='append', default=[], help='需要的能力，可多次给')
            p.add_argument('--timeout', type=int, default=3600, help='秒，默认 3600')
            p.add_argument('--allow', action='append', default=[], help='在本单 out/ 之外加可写路径或通配，可多次给')
            p.add_argument('--input', nargs=2, metavar=('相对路径', '用途'), action='append', default=[])
        elif name == 'run':
            p.add_argument('--delegate', help='直接指定 vv-switch-model 的 delegate.py')
            p.add_argument('--session', help='同一 runner 上次回执里的 session_id')
        elif name == 'reject':
            p.add_argument('--reason', required=True)
    args = parser.parse_args(argv)
    args.edit = args.edit.resolve()
    if not args.edit.is_dir():
        parser.error(f'--edit {args.edit} 不是目录')
    if hasattr(args, 'job') and (not re.fullmatch(r'[\w-][\w.-]*', args.job) or args.job.endswith('.')):
        parser.error(f'--job {args.job} 须是单个目录名，只用文字、数字、下划线、点和短横线')
    if args.command == 'new' and args.timeout <= 0:
        parser.error('--timeout 须为正整数秒')
    try:
        relative(args.edit, 'coord/jobs')
        if args.command == 'usage':
            log = args.edit / 'coord/usage.jsonl'
            if log.is_file():
                print(log.read_text(encoding='utf-8'), end='')
            return 0
        jobs = latest(args.edit)
        if args.command == 'new':
            new(args, jobs)
        elif args.command in ('status', 'resume'):
            report(args.edit, jobs, args.command == 'resume')
        else:
            job = jobs.get(args.job.casefold())
            if not job:
                raise ValueError(f"{args.edit / 'coord/jobs'} 找不到派活单 {args.job}")
            if args.command == 'run':
                return run(args, job)
            if args.command == 'collect':
                if job['status'] != 'running':
                    raise ValueError(f"{label(job)} 是 {job['status']}，只收在途的单")
                start = read_json(job['folder'] / 'snapshot.json')
                job['started_at'] = start['started_at']
                return collect(args, job, start['files'])
            decide(args, job)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    sys.exit(main())
