"""风格规范生成与合规检查；静帧比对需要 ffmpeg。"""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import style_tools
from style_tools import main


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        main(list(argv))
    return out.getvalue()


CATALOG = """# 风格目录

## A. 教学解说

| key | 观感 | 标志动作 | 适合内容 | 实现与素材 |
|---|---|---|---|---|
| `whiteboard-world` 白板一镜到底 **已验证 · 有模板**（[做法](whiteboard-world.md)） | 白底 | 推、甩、拉；画笔手跟随 | 教程 | HyperFrames；`hf:whiteboard-ink` |
| `isometric` 等距 2.5D **有参考片** | 等距网格 | 分层抬升、爆炸拆解 | 架构 | SVG；`gn:exploded-assembly`；`mg15:03-isometric` |
| `cartoon-collage` 卡通拼贴 | 米色纸纹 | 剪贴落地 | 科普 | 插画剪贴 **需素材**；`hf:hw-box-label` |

## J. 组合方式

| key | 说明 |
|---|---|
| `person-in-scene` 人物入景 | 抠像后放进任一场景风格 |
"""


def shot(sid, route, style=None, **kw):
    s = {'id': sid, 'role': 'background', 'route': route, 'from_frame': 0, 'duration_frames': 90, 'purpose': 'p',
         'audio_policy': 'silent', 'status': 'planned'}
    if style:
        s['style'] = style
    s.update(kw)
    return s


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='xumu-style-')
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.catalog = self.root / 'catalog.md'
        self.catalog.write_text(CATALOG, encoding='utf-8')
        self.out = self.root / 'styles'

    def test_parse_and_sync(self):
        rows = style_tools.parse_catalog(CATALOG)
        self.assertEqual([r['key'] for r in rows], ['whiteboard-world', 'isometric', 'cartoon-collage', 'person-in-scene'])
        self.assertEqual(rows[0]['name'], '白板一镜到底')
        self.assertEqual(rows[0]['tags'], ['已验证 · 有模板'])
        self.assertEqual(rows[3]['kind'], 'combo')
        out = run('sync-catalog', '--catalog', str(self.catalog), '--out', str(self.out))
        self.assertIn('新建 4', out)
        wb = json.loads((self.out / 'whiteboard-world' / 'style.json').read_text(encoding='utf-8'))
        self.assertEqual(wb['template'], 'assets/templates/whiteboard-world')   # 真实模板目录存在
        self.assertIsNone(wb['reference'])
        iso = json.loads((self.out / 'isometric' / 'style.json').read_text(encoding='utf-8'))
        self.assertEqual(iso['reference'], 'mg15:03-isometric')
        self.assertEqual(iso['spec']['signature_moves'], ['分层抬升、爆炸拆解'])   # 只按逗号分号拆，顿号留在一个动作里
        cc = json.loads((self.out / 'cartoon-collage' / 'style.json').read_text(encoding='utf-8'))
        self.assertTrue(cc['needs_assets'])
        # 人填的 spec 在再次同步时保留，目录文字变了描述跟着更新
        run('set', 'isometric', '--root', str(self.out), '--set', 'spec.palette=["#112233"]', '--set', 'spec.strength_max=克制')
        self.catalog.write_text(CATALOG.replace('等距网格', '等距网格、柔和阴影'), encoding='utf-8')
        out = run('sync-catalog', '--catalog', str(self.catalog), '--out', str(self.out))
        self.assertIn('更新描述 1', out)
        iso = json.loads((self.out / 'isometric' / 'style.json').read_text(encoding='utf-8'))
        self.assertEqual(iso['look'], '等距网格、柔和阴影')
        self.assertEqual(iso['spec']['palette'], ['#112233'])
        self.assertIn('isometric', run('list', '--root', str(self.out)))

    def test_sync_keeps_hand_written_styles_and_reads_content(self):
        run('sync-catalog', '--catalog', str(self.catalog), '--out', str(self.out))
        p = self.out / 'isometric' / 'style.json'
        d = json.loads(p.read_text(encoding='utf-8'))
        d['family'] = 'X. 用户新增'
        d['look'] = '手写的长观感'
        d['spec']['signature_moves'] = ['手写动作一', '手写动作二']
        d['content'] = {'material_mix': {'real_screenshot': [0.2, 0.4], 'drawn': [0.6, 0.8]}}
        p.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
        self.catalog.write_text(CATALOG.replace('`isometric` 等距 2.5D **有参考片**', '`isometric` 等距 2.5D').replace('等距网格', '目录缩写'), encoding='utf-8')
        run('sync-catalog', '--catalog', str(self.catalog), '--out', str(self.out))
        d = json.loads(p.read_text(encoding='utf-8'))
        self.assertEqual(d['look'], '手写的长观感')                       # 用户新增风格的描述不被目录缩写覆盖
        self.assertEqual(d['spec']['signature_moves'], ['手写动作一', '手写动作二'])
        self.assertTrue(d['needs_assets'])                                 # 真实素材占比 > 0 推出需要素材
        self.assertIn('content', d)
        self.assertFalse(style_tools.content_needs_assets({'content': {'material_mix': {'drawn': [1, 1], 'real_footage': [0, 0]}}}))

    def test_learned_styles_record_content_and_structure(self):
        specs = style_tools.all_specs()
        keys = ['dark-evidence-flythrough', 'news-timeline-explainer', 'paper-canvas-product-demo', 'oneshot-3d-review', 'chapter-ritual-decode']
        if not all(k in specs for k in keys):
            self.skipTest('这几种风格只在完整版')
        for k in keys:
            c = specs[k].get('content') or {}
            self.assertTrue(style_tools.content_needs_assets(specs[k]), k)
            self.assertTrue(specs[k]['needs_assets'], k)
            self.assertGreaterEqual(len(c.get('segments', [])), 3, k)
            for field in ('warmup', 'attribution', 'measured_from'):
                self.assertTrue(c.get(field), (k, field))
            for seg in c['segments']:
                for cid in seg.get('cards', []):
                    self.assertTrue(list((style_tools.SKILL / 'library' / 'cards').glob(cid + '-*.md')), (k, cid))
        self.assertEqual(specs['chapter-ritual-decode']['content']['extends'], 'dark-evidence-flythrough')
        self.assertNotIn('自己用 HTML 画的界面', specs['paper-canvas-product-demo']['implementation'])

    def test_real_catalog_entries(self):
        rows = style_tools.parse_catalog(style_tools.CATALOG.read_text(encoding='utf-8'))
        full = any(s.get('inspired_by') for s in style_tools.all_specs().values())   # 免费版不带这 171 种
        expected = 311 if full else 128
        self.assertEqual(len(rows), expected)
        self.assertEqual(len({r['key'] for r in rows}), expected)

    def test_mosaic_evidence_review_bundle(self):
        specs = style_tools.all_specs()
        if not any(s.get('inspired_by') for s in specs.values()):
            self.skipTest('用户新增风格只在完整版提供')
        s = specs['mosaic-evidence-review']
        self.assertTrue(all(state == '已填' for _, _, state in style_tools.learn_dims(s)))
        self.assertTrue(Path(style_tools.sample_path(s)).is_file())
        example = style_tools.SKILL / s['template'] / 'example' / 'content.json'
        content = json.loads(example.read_text(encoding='utf-8'))
        self.assertTrue(all(not value for value in content['slots'].values()))
        self.assertTrue(all(start >= content['cuts'][2] and start < end <= content['duration']
                            for start, end in content['presenterWindows']))
        self.assertEqual(len(content['report']), len(content['truth']))
        self.assertEqual(len(content['hitTimes']), len(content['report']))
        for guess, actual, cue in zip(content['report'], content['truth'], content['hitTimes']):
            self.assertEqual(guess != '?' and guess == actual, cue is not None)
        self.assertLessEqual(max(len(line) for _, _, line in content['captions']), 18)

    def test_styles_with_brief_are_complete(self):
        specs = [s for s in style_tools.all_specs().values() if s.get('spec', {}).get('brief')]
        if not specs:
            self.skipTest('这批风格只在完整版')
        self.assertEqual(len([s for s in specs if s.get('inspired_by')]), 171)
        for s in specs:
            self.assertEqual(set(s['spec']['brief']), {'scene', 'material', 'type', 'motion', 'camera', 'narration'}, s['key'])
            self.assertTrue(s['spec']['concept_prompt'], s['key'])
            self.assertTrue(s['spec']['palette'], s['key'])
            self.assertGreaterEqual(len(s['spec']['signature_moves']), 3, s['key'])
            # 那 171 种是生图示意；用户新增的风格用成片真帧或参考片帧
            kinds = {'concept'} if s.get('inspired_by') else {'concept', 'render', 'reference'}
            self.assertIn(s['gallery']['frame_kind'], kinds, s['key'])
            self.assertTrue((style_tools.SKILL / s['gallery']['frame']).is_file(), s['key'])

    def test_opuscar_styles_have_reference_source_and_packed_frame(self):
        rows = [r for r in style_tools.parse_catalog(style_tools.CATALOG.read_text(encoding='utf-8')) if r['key'].startswith('opuscar-')]
        self.assertEqual(len(rows), 59)
        specs = style_tools.all_specs()
        if not any(k.startswith('opuscar-') for k in specs):
            self.skipTest('Opuscar style packs are not part of this edition')
        for r in rows:
            spec = style_tools.spec_from_row(r)
            self.assertEqual(spec['reference'], 'opus:' + r['key'][len('opuscar-'):])
            g = specs[r['key']]['gallery']
            self.assertEqual(g['frame_kind'], 'reference')
            self.assertTrue((style_tools.SKILL / g['frame']).is_file(), r['key'])
            self.assertTrue(g['sample_url'].startswith('https://github.com/lemomo-ai/lemo-opuscar/releases/'))

    @unittest.skipUnless(shutil.which('ffmpeg') and style_tools.have_numpy(), '要 ffmpeg 与 numpy')
    def test_dominant_colors_reads_a_still_image(self):
        with tempfile.TemporaryDirectory(prefix='xumu-still-') as tmp:
            img = Path(tmp) / 'still.png'
            subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-y', '-f', 'lavfi', '-i', 'color=c=0x1F3B2E:size=64x36',
                            '-frames:v', '1', str(img)], check=True, capture_output=True)
            self.assertTrue(style_tools.dominant_colors(img))


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.specs = {
            'whiteboard-world': {'template': 'assets/templates/whiteboard-world', 'reference': None,
                                 'spec': {'palette': ['#ffffff', '#2b2b2b'], 'strength_max': '中', 'max_chars_per_s': 4.0, 'min_dwell_s': 1.2}},
            'isometric': {'template': None, 'reference': 'mg15:03-isometric', 'spec': {'strength_max': '强'}},
            'neon': {'template': None, 'reference': None, 'spec': {}},
        }

    def plan(self, *shots):
        return {'timeline': {'fps': 30}, 'shots': list(shots)}

    def test_text_and_duration_each_invalidate_the_style_check(self):
        plan = self.plan(shot('s1', 'mg', 'whiteboard-world', screen_text='原文'))
        rules = {'freedom': 'L1', 'main_style': 'whiteboard-world', 'forbidden': ['竞品']}
        before = style_tools.style_fingerprint(plan, **rules)
        for field, value in [('screen_text', '竞品'), ('duration_frames', 10)]:
            with self.subTest(field=field):
                changed = self.plan({**plan['shots'][0], field: value})
                errors, warnings, _ = style_tools.check_plan(changed, self.specs, **rules)
                self.assertTrue(errors if field == 'screen_text' else warnings)
                self.assertNotEqual(before, style_tools.style_fingerprint(changed, **rules))

    def test_fingerprint_covers_the_other_rule_inputs_but_not_stamp(self):
        from plan_tools import stamp_shots
        s = shot('s1', 'mg', 'whiteboard-world', asset={'file': 'shot.mp4'})
        plan = self.plan(s)
        plan['timeline']['revision'] = 'v1'
        before = style_tools.style_fingerprint(plan, 'L1', 'whiteboard-world')
        for field, value in [('route', 'real'), ('engine', 'html'), ('role', 'overlay'), ('style', 'neon'),
                             ('purpose', '新用途'), ('quote', '新引文'), ('motion', '强'), ('props', {'title': '新标题'})]:
            with self.subTest(field=field):
                changed = self.plan({**s, field: value})
                self.assertNotEqual(before, style_tools.style_fingerprint(changed, 'L1', 'whiteboard-world'))
        for options in ({'forbidden': ['竞品']}, {'assist_style': 'neon'}):
            with self.subTest(options=options):
                self.assertNotEqual(before, style_tools.style_fingerprint(plan, 'L1', 'whiteboard-world', **options))
        plan['timeline']['fps'] = 60
        self.assertNotEqual(before, style_tools.style_fingerprint(plan, 'L1', 'whiteboard-world'))
        plan['timeline']['fps'] = 30
        with tempfile.TemporaryDirectory() as tmp:
            stamp_shots(plan, Path(tmp), ['s1'])
        self.assertIn('render_key', s['asset'])
        self.assertEqual(before, style_tools.style_fingerprint(plan, 'L1', 'whiteboard-world'))

    def test_fingerprint_tracks_only_the_style_files_used_and_the_cli_forbidden_words(self):
        with tempfile.TemporaryDirectory() as tmp:
            edit = Path(tmp)
            styles = edit / 'styles'
            for key in ('main', 'assist', 'overlay', 'unused'):
                style_tools.dump(styles / key / 'style.json', {'key': key})
            style_tools.dump(edit / 'visual-plan.json', self.plan(shot('s1', 'real', 'overlay', role='overlay')))

            def checked(*args):
                run('check', '--edit', tmp, '--root', str(styles), '--style', 'main', '--assist', 'assist', *args)
                return style_tools.load(edit / 'verify' / 'style-check.json')['fingerprint']

            before = checked()
            self.assertNotEqual(before, checked('--forbid', '竞品'))
            for key in ('main', 'assist', 'overlay', 'unused'):
                with self.subTest(key=key):
                    path = styles / key / 'style.json'
                    style_tools.dump(path, {'key': key, 'spec': {'max_chars_per_s': 3}})
                    if key == 'unused':
                        self.assertEqual(checked(), before)
                    else:
                        self.assertNotEqual(checked(), before)
                    style_tools.dump(path, {'key': key})

    def test_freedom_levels(self):
        plan = self.plan(shot('a', 'real'), shot('b', 'mg', 'whiteboard-world'), shot('c', 'mg', 'isometric'),
                         shot('d', 'mg', 'neon'), shot('e', 'three', 'neon'))
        errors, _, custom = style_tools.check_plan(plan, self.specs, 'L0', 'whiteboard-world', 'neon')
        self.assertEqual(custom, ['d', 'e'])
        self.assertTrue(any('c: L0' in e for e in errors))
        self.assertTrue(any('e: L0' in e for e in errors))
        self.assertTrue(any('c: 风格 isometric 不在' in e for e in errors))
        errors, _, _ = style_tools.check_plan(plan, self.specs, 'L1', 'whiteboard-world', 'isometric')
        self.assertFalse(any('c:' in e and 'L1' in e for e in errors))   # 有参考片源码的不算从零定制
        self.assertTrue(any('d: L1' in e for e in errors))
        errors, _, _ = style_tools.check_plan(plan, self.specs, 'L2', 'whiteboard-world', 'neon')
        self.assertTrue(any('L2 定制镜头 2 个超过两成' in e for e in errors))
        errors, _, _ = style_tools.check_plan(self.plan(*[shot(f's{i}', 'real') for i in range(8)], shot('x', 'three', 'neon')),
                                              self.specs, 'L2', 'whiteboard-world', 'neon')
        self.assertFalse(any('L2' in e for e in errors))
        errors, _, _ = style_tools.check_plan(plan, self.specs, 'L3', 'whiteboard-world', 'neon')
        self.assertFalse(any('L3' in e or 'L2' in e for e in errors))

    def test_readability_forbidden_strength(self):
        plan = self.plan(shot('t1', 'mg', 'whiteboard-world', screen_text='一二三四五六七八九十一二', duration_frames=60),
                         shot('t2', 'mg', 'whiteboard-world', screen_text='短', duration_frames=20),
                         shot('t3', 'mg', 'whiteboard-world', props={'strength': '强'}),
                         shot('t4', 'real', purpose='放一段竞品 logo'))
        errors, warnings, _ = style_tools.check_plan(plan, self.specs, 'L1', 'whiteboard-world', forbidden=['竞品'])
        self.assertTrue(any('t1' in w and '字/秒' in w for w in warnings))
        self.assertTrue(any('t2' in w and '最短停留' in w for w in warnings))
        self.assertTrue(any('t3' in w and '动作档位 强' in w for w in warnings))
        self.assertTrue(any('t4' in e and '禁用项' in e for e in errors))

    def test_cli_writes_report(self):
        with tempfile.TemporaryDirectory(prefix='xumu-style-') as tmp:
            root = Path(tmp)
            styles = root / 'styles'
            for key, spec in self.specs.items():
                (styles / key).mkdir(parents=True)
                (styles / key / 'style.json').write_text(json.dumps({'key': key, 'name': key, 'family': 'A. x', 'tags': [], **spec}), encoding='utf-8')
            edit = root / 'edit'
            edit.mkdir()
            (edit / 'visual-plan.json').write_text(json.dumps(self.plan(shot('a', 'real'), shot('b', 'mg', 'neon'))), encoding='utf-8')
            with self.assertRaises(SystemExit):
                run('check', '--edit', str(edit), '--root', str(styles), '--freedom', 'L1', '--style', 'whiteboard-world')
            report = json.loads((edit / 'verify' / 'style-check.json').read_text(encoding='utf-8'))
            self.assertFalse(report['ok'])
            self.assertTrue((edit / 'verify' / 'style-check.md').exists())
            out = run('check', '--edit', str(edit), '--root', str(styles), '--freedom', 'L3', '--style', 'neon')
            self.assertIn('通过', out)


class RecommendTests(unittest.TestCase):
    def specs(self):
        def s(key, name, family, fits, strength='中', template=None, reference=None, frame=''):
            return {'key': key, 'name': name, 'family': family, 'kind': 'style', 'fits': fits, 'look': '',
                    'template': template, 'reference': reference, 'spec': {'strength_max': strength},
                    'gallery': {'frame': frame, 'frame_kind': 'concept' if frame else '', 'sample': ''}}
        return {
            'whiteboard-world': s('whiteboard-world', '白板一镜到底', 'A. 教学', '教程、案例拆解', template='x', frame='styles/wb/concept.png'),
            'flat-diagram': s('flat-diagram', '扁平图解', 'A. 教学', '概念、机制、流程'),
            'terminal-code': s('terminal-code', '终端代码', 'C. 界面', '编程、AI 工具、开发教程'),
            'poster-colorblock': s('poster-colorblock', '海报色块', 'D. 平面', '观点冲击、口号', strength='强'),
            'neon': s('neon', '霓虹', 'G. 科技', '夜生活、娱乐', strength='强'),
            'person-in-scene': {'key': 'person-in-scene', 'kind': 'combo', 'family': 'J', 'name': '人物入景', 'spec': {}, 'gallery': {}},
        }

    def test_recommend_diversifies_by_family_and_respects_tone(self):
        picks, ranked = style_tools.recommend(self.specs(), 'AI 工具教程', tone='克制', n=3, media='/m')
        keys = [p['key'] for p in picks]
        self.assertEqual(keys[0], 'whiteboard-world')          # 教程命中 + 模板 + 有图
        self.assertEqual(len({p['family'] for p in picks}), 3)   # 三个不同大类
        self.assertNotIn('person-in-scene', [r['key'] for r in ranked])
        self.assertEqual(picks[0]['frame'].replace('\\', '/'), '/m/styles/wb/concept.png')
        neon = next(r for r in ranked if r['key'] == 'neon')
        self.assertTrue(any('比要的 克制 强' in w for w in neon['why']))
        picks, ranked = style_tools.recommend(self.specs(), 'AI 工具教程', n=3, avoid={'whiteboard-world'}, replaced={'terminal-code'})
        self.assertNotIn('whiteboard-world', [p['key'] for p in picks])
        tc = next(r for r in ranked if r['key'] == 'terminal-code')
        self.assertIn('最近刚换掉', tc['why'])
        self.assertNotIn('terminal-code', [p['key'] for p in picks])   # 刚换掉的被压到后面

    def test_recently_replaced_and_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'changelog.md'
            log.write_text('- 2026-10-27 栏目 a style.main：whiteboard-world → chalkboard（用户说）\n', encoding='utf-8')
            self.assertEqual(style_tools.recently_replaced(log), {'whiteboard-world'})
        prompt = style_tools.concept_prompt({'name': '黑板粉笔', 'look': '墨绿板面', 'signature': '粉笔描画', 'fits': '课堂感'}, '9:16')
        self.assertIn('竖屏 9:16', prompt)
        self.assertIn('墨绿板面', prompt)
        self.assertIn('无水印', prompt)
        written = style_tools.concept_prompt({'name': '字雨', 'spec': {'concept_prompt': '深色夜空落下文字'}}, '16:9')
        self.assertTrue(written.startswith('深色夜空落下文字'))
        self.assertIn('横屏 16:9', written)
        self.assertIn('无水印', written)

    def test_gallery_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'index.html'
            style_tools.write_gallery_html(self.specs(), Path(tmp), out)
            page = out.read_text(encoding='utf-8')
            self.assertIn('wb/concept.png', page)     # 相对索引页的路径
            self.assertEqual(style_tools.frame_path({'gallery': {'frame': 'assets/gallery/x.jpg'}}, '/m').replace('\\', '/'),
                             (style_tools.SKILL / 'assets/gallery/x.jpg').as_posix())
            self.assertIn('暂无代表帧', page)
            self.assertNotIn('person-in-scene', page)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs ffmpeg')
class LearnTests(unittest.TestCase):
    def test_learn_writes_refs_and_fills_spec(self):
        with tempfile.TemporaryDirectory(prefix='xumu-learn-') as tmp:
            root = Path(tmp)
            styles, media = root / 'styles', root / 'media'
            (styles / 'chalkboard').mkdir(parents=True)
            (styles / 'chalkboard' / 'style.json').write_text(json.dumps({
                'key': 'chalkboard', 'name': '黑板', 'family': 'A', 'kind': 'style', 'spec': {'palette': []}, 'gallery': {'frame': ''}}), encoding='utf-8')
            clip = root / 'ref.mp4'
            subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-y', '-f', 'lavfi', '-i', 'testsrc=duration=4:size=320x240:rate=10',
                            '-f', 'lavfi', '-i', 'color=c=0x1F3B2E:duration=4:size=320x240:rate=10',
                            '-filter_complex', '[0:v][1:v]concat=n=2:v=1:a=0[v]', '-map', '[v]', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(clip)],
                           check=True, capture_output=True)
            out = run('learn', '--ref', str(clip), '--key', 'chalkboard', '--root', str(styles), '--media', str(media), '--keyframes', '4')
            self.assertIn('第 1 份参考', out)
            spec = json.loads((styles / 'chalkboard' / 'style.json').read_text(encoding='utf-8'))
            self.assertTrue(spec['spec']['palette'])
            self.assertEqual(spec['spec']['palette_status'], 'draft')
            self.assertEqual(spec['gallery']['frame_kind'], 'reference')
            self.assertTrue((media / spec['gallery']['frame']).exists())
            index = json.loads((media / 'styles' / 'chalkboard' / 'refs.json').read_text(encoding='utf-8'))
            self.assertEqual(len(index['refs']), 1)
            self.assertEqual(len(index['refs'][0]['keyframes']), 4)
            self.assertTrue((media / index['refs'][0]['sample']).exists())
            with self.assertRaises(SystemExit):
                run('learn', '--ref', str(clip), '--key', 'brand-new', '--root', str(styles), '--media', str(media))  # 新风格要 --title


@unittest.skipUnless(shutil.which('ffmpeg'), 'needs ffmpeg')
class FrameTests(unittest.TestCase):
    def test_palette_share(self):
        with tempfile.TemporaryDirectory(prefix='xumu-style-') as tmp:
            img = Path(tmp) / 'red.png'
            subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-y', '-f', 'lavfi', '-i', 'color=c=0xC93B3B:size=64x36:duration=0.1',
                            '-frames:v', '1', str(img)], check=True, capture_output=True)
            self.assertGreaterEqual(style_tools.frame_palette_share(img, ['#c93b3b', '#ffffff']), 0.95)
            self.assertLessEqual(style_tools.frame_palette_share(img, ['#1133aa']), 0.05)


class PackedSampleTest(unittest.TestCase):
    """随包样片：文件在、够小、只给原创；媒体目录有原片时用原片。"""

    def test_packed_samples_exist_small_and_original(self):
        packed = {k: s for k, s in style_tools.all_specs().items() if (s.get('gallery') or {}).get('sample_pack')}
        self.assertIn('collage', packed)
        for key, s in packed.items():
            g = s['gallery']
            self.assertEqual(g['sample_pack'], f'assets/gallery/{key}.mp4')
            path = style_tools.SKILL / g['sample_pack']
            self.assertTrue(path.is_file(), key)
            self.assertLess(path.stat().st_size, 3 * 2 ** 20, key)
            self.assertEqual(g.get('frame_kind'), 'render', f'{key}: only original renders ship as packed samples')
        on_disk = {p.stem for p in (style_tools.SKILL / 'assets' / 'gallery').glob('*.mp4')}
        self.assertEqual(on_disk, set(packed), 'every packed mp4 belongs to a style')

    def test_media_original_wins_over_packed(self):
        spec = {'gallery': {'sample': 'styles/x/sample.mp4', 'sample_pack': 'assets/gallery/collage.mp4'}}
        self.assertEqual(style_tools.sample_path(spec), str(style_tools.SKILL / 'assets/gallery/collage.mp4'))
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'styles/x').mkdir(parents=True)
            (Path(d) / 'styles/x/sample.mp4').write_bytes(b'x')
            self.assertEqual(style_tools.sample_path(spec, d), str(Path(d) / 'styles/x/sample.mp4'))
        self.assertEqual(style_tools.sample_path({'gallery': {'sample_pack': 'assets/gallery/missing.mp4'}}), '')

    def test_gallery_page_links_packed_sample(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'index.html'
            with contextlib.redirect_stdout(io.StringIO()):
                style_tools.write_gallery_html({'collage': style_tools.all_specs()['collage']}, Path(d), out)
            self.assertIn('collage.mp4', out.read_text(encoding='utf-8'))
            self.assertIn('看样片', out.read_text(encoding='utf-8'))


class _Word:
    def __init__(self, word, start, end):
        self.word, self.start, self.end = word, start, end


class _Seg:
    def __init__(self, start, end, text, words):
        self.start, self.end, self.text, self.words = start, end, text, words


class _FakeWhisper:
    """faster-whisper 的替身：两句、词级时间戳，第二句前停 0.6 秒。"""
    def __init__(self, model):
        self.model = model

    def transcribe(self, samples, **kw):
        assert kw.get('word_timestamps') is True
        segs = [_Seg(0.2, 1.4, '你好世界', [_Word('你好', 0.2, 0.7), _Word('世界', 0.8, 1.4)]),
                _Seg(2.0, 3.1, '再见 AI', [_Word('再见', 2.0, 2.6), _Word(' AI', 2.7, 3.1)])]
        return iter(segs), None


class DeepUnitTests(unittest.TestCase):
    def test_timecodes_and_srt(self):
        self.assertEqual(style_tools.fmt_tc(83.467), '1:23.47')
        self.assertEqual(style_tools.tc_name(83.4671), '0083.467')
        self.assertEqual(style_tools.srt_time(3723.5), '01:02:03,500')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 't.srt'
            style_tools.write_srt([{'start': 0.2, 'end': 1.4, 'text': '你好'}], path)
            self.assertEqual(path.read_text(encoding='utf-8').splitlines()[:3], ['1', '00:00:00,200 --> 00:00:01,400', '你好'])

    def test_whisper_segments_with_fake_model(self):
        segs = style_tools.whisper_segments('x.wav', 'medium', 'zh', loader=_FakeWhisper, decode=lambda p: [])
        self.assertEqual([s['text'] for s in segs], ['你好世界', '再见 AI'])
        self.assertEqual(segs[1]['words'][1], {'text': 'AI', 'start': 2.7, 'end': 3.1})
        self.assertEqual(style_tools.count_chars('再见 AI，GPT-4o 发布了'), 7)   # 再 见 AI GPT-4o 发 布 了
        self.assertEqual(style_tools.pauses(segs), [(1.4, 0.6)])

    def test_chunk_plan_and_stats(self):
        self.assertEqual(style_tools.chunk_plan(170, []), [])
        segs = [{'start': float(t), 'end': t + 2.0, 'text': '一二三', 'words': []} for t in range(0, 400, 20)]
        chunks = style_tools.chunk_plan(400, segs)
        self.assertEqual([(c['start'], c['end']) for c in chunks], [(0.0, 180.0), (180.0, 360.0), (360.0, 400.0)])
        chunks = style_tools.chunk_plan(380, segs)           # 尾巴不到 30 s 并进最后一段
        self.assertEqual([(c['start'], c['end']) for c in chunks], [(0.0, 180.0), (180.0, 380.0)])
        self.assertEqual(chunks[0]['sheets'], [1, 12])                # 15 秒一张长图
        self.assertEqual(chunks[0]['srt_lines'], [1, 9])
        md = style_tools.stats_md('ref.mp4', 60.0, [10.0, 25.0, 40.0], 0.25, segs[:3], [])
        self.assertIn('| 镜头总数 | 4 |', md)
        self.assertIn('| 每分钟切 | 3.0 次 |', md)
        self.assertIn('停顿（词间 ≥0.25 s）', md)
        self.assertIn('没有转写', style_tools.stats_md('ref.mp4', 60.0, [], 0.25, [], []))

    def test_cell_size_keeps_orientation(self):
        self.assertEqual(style_tools.cell_size(1920, 1080), (320, 180))
        self.assertEqual(style_tools.cell_size(576, 1024), (180, 320))


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs ffmpeg')
@unittest.skipUnless(importlib.util.find_spec('PIL'), 'needs Pillow (setup_env.py installs it)')
class DeepLearnTests(unittest.TestCase):
    def test_deep_kit_and_strip(self):
        with tempfile.TemporaryDirectory(prefix='xumu-deep-') as tmp:
            root = Path(tmp)
            styles, media = root / 'styles', root / 'media'
            styles.mkdir()
            clip = root / 'ref.mp4'
            subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-y', '-f', 'lavfi', '-i', 'testsrc=duration=4:size=320x240:rate=10',
                            '-f', 'lavfi', '-i', 'color=c=0x1F3B2E:duration=12:size=320x240:rate=10',
                            '-f', 'lavfi', '-i', 'sine=frequency=440:duration=16',
                            '-filter_complex', '[0:v][1:v]concat=n=2:v=1:a=0[v]', '-map', '[v]', '-map', '2:a',
                            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(clip)], check=True, capture_output=True)
            args = ['learn', '--deep', '--ref', str(clip), '--key', 'provisional-key', '--root', str(styles), '--media', str(media)]
            # 转写用替身：直接调 cmd_learn，把 loader 塞进 args
            parser_args = style_tools.argparse.Namespace(ref=str(clip), key='provisional-key', title=None, source=None, note=None,
                                                         keyframes=4, scene=None, deep=True, whisper_model='medium', language='zh',
                                                         no_transcribe=False, media=str(media), root=str(styles),
                                                         loader=_FakeWhisper, decode=lambda p: [])
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                style_tools.cmd_learn(parser_args)
            self.assertIn('深度', buf.getvalue())
            self.assertFalse((styles / 'provisional-key').exists())          # 深度模式不写规范，key 可以是暂定名
            kit = media / 'styles' / 'provisional-key' / 'refs' / '01'
            meta = json.loads((kit / 'meta.json').read_text(encoding='utf-8'))
            self.assertEqual(meta['deep']['scene'], 0.25)
            self.assertTrue(meta['deep']['transcript'])
            self.assertEqual(Path(meta['file']), clip.resolve())
            # 转写
            self.assertIn('00:00:00,200 --> 00:00:01,400', (kit / 'transcript.srt').read_text(encoding='utf-8'))
            words = json.loads((kit / 'words.json').read_text(encoding='utf-8'))
            self.assertEqual(words['segments'][0]['words'][0]['text'], '你好')
            # 切点：testsrc → 纯色至少一个切点，每个镜头一张起点图
            cuts = [l for l in (kit / 'cuts.txt').read_text(encoding='utf-8').splitlines() if not l.startswith('#')]
            self.assertGreaterEqual(len(cuts), 2)
            self.assertEqual(len(list((kit / 'cuts').glob('*.jpg'))), len(cuts))
            self.assertTrue((kit / 'cuts' / '0000.000.jpg').exists())
            # 长图：16 s × 4 fps = 64 格 → 两张，第一张 6×10 满格
            sheets = sorted((kit / 'sheets').glob('sheet_*.jpg'))
            self.assertEqual([p.name for p in sheets], ['sheet_01.jpg', 'sheet_02.jpg'])
            from PIL import Image
            cw, ch = style_tools.cell_size(320, 240)
            with Image.open(sheets[0]) as im:
                self.assertEqual(im.size, (cw * 6, ch * 10))
            # 统计、关键帧候选；16 s 不分段
            stats = (kit / 'stats.md').read_text(encoding='utf-8')
            for needle in ('镜头总数', '平均 / 中位镜头', '每分钟切', '每秒字数', '停顿'):
                self.assertIn(needle, stats)
            self.assertEqual(len(list((kit / 'key').glob('cand_*.jpg'))), 5)
            self.assertFalse((kit / 'chunks.json').exists())
            # 帧条 + top-5 关键帧
            out = run('strip', '--dir', str(kit), '--at', '4.0', '--before', '0.2', '--after', '0.8', '--fps', '10', '--key')
            self.assertIn('f01 = 3.800 s', out)
            strip = kit / 'strips' / 'strip_0004.000.jpg'
            self.assertTrue(strip.exists())
            with Image.open(strip) as im:
                self.assertEqual(im.size[0], cw * 10)
            self.assertTrue((kit / 'key' / 'key_01_0004.000.jpg').exists())
            # 不转写也能跑；第二份参考编号 02
            run(*args, '--no-transcribe')
            meta2 = json.loads((media / 'styles' / 'provisional-key' / 'refs' / '02' / 'meta.json').read_text(encoding='utf-8'))
            self.assertFalse(meta2['deep']['transcript'])
            self.assertIn('没有转写', (media / 'styles' / 'provisional-key' / 'refs' / '02' / 'stats.md').read_text(encoding='utf-8'))


class LearnDimsTests(unittest.TestCase):
    def test_dims_status_and_sync_keeps_them(self):
        with tempfile.TemporaryDirectory(prefix='xumu-dims-') as tmp:
            root = Path(tmp)
            catalog = root / 'catalog.md'
            catalog.write_text(CATALOG, encoding='utf-8')
            styles = root / 'styles'
            run('sync-catalog', '--catalog', str(catalog), '--out', str(styles))
            spec_file = styles / 'isometric' / 'style.json'
            spec = json.loads(spec_file.read_text(encoding='utf-8'))
            self.assertTrue(all(status == '空' for _, _, status in style_tools.learn_dims(spec)))
            spec['spec'].update({
                'captions': {'running': {'font': 'Noto Sans SC', 'weight': 900, 'size_px': 56}, 'emphasis': {'size_px': 140}},
                'broll': {'size': '62% 宽', 'per_min': 9, 'relation': '盖住人'},
                'presenter': None,                       # 没人出镜也算填了
                'sound': {'bgm_vs_voice_lu': -14.5, 'uncertain': ['BGM 速度听不准']},
                'graphics': {'icons': '面性 3D'},
                'variation': {'templates': ['信息卡'], 'layout_change_s': 6}})
            spec.setdefault('content', {})['warmup'] = '第 0 帧就是大字钩子'
            spec['content']['ending'] = ''
            spec_file.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
            status = {name: st for name, _, st in style_tools.learn_dims(spec)}
            self.assertEqual(status['出镜人物'], '已填')
            self.assertEqual(status['声音'], '有不确定')
            self.assertEqual(status['开头与结尾'], '空')       # ending 还空着
            out = run('dims', 'isometric', '--root', str(styles))
            self.assertIn('空 1（开头与结尾）', out)
            with self.assertRaises(SystemExit):
                run('dims', 'isometric', '--root', str(styles), '--strict')
            # 目录再同步：人填的七项原样保留
            run('sync-catalog', '--catalog', str(catalog), '--out', str(styles))
            again = json.loads(spec_file.read_text(encoding='utf-8'))
            self.assertEqual(again['spec']['captions']['running']['weight'], 900)
            self.assertIsNone(again['spec']['presenter'])
            self.assertEqual(again['content']['warmup'], '第 0 帧就是大字钩子')


class ArchiveTests(unittest.TestCase):
    def test_archive_copies_breakdown_and_points_style_to_it(self):
        with tempfile.TemporaryDirectory(prefix='xumu-archive-') as tmp:
            root = Path(tmp)
            styles, media, work = root / 'styles', root / 'media', root / 'work'
            (styles / 'k').mkdir(parents=True)
            (styles / 'k' / 'style.json').write_text(json.dumps({'key': 'k', 'spec': {}, 'learned': {'refs': 1}}), encoding='utf-8')
            for n in ('01', '02'):
                (media / 'styles' / 'k' / 'refs' / n).mkdir(parents=True)
            (work / 'chunks' / 'strips_段01').mkdir(parents=True)
            (work / '拆解.md').write_text('# 拆解', encoding='utf-8')
            (work / '区分说明.md').write_text('# 区分', encoding='utf-8')
            (work / 'chunks' / '拆解_段01.md').write_text('# 段一', encoding='utf-8')
            (work / 'chunks' / 'strips_段01' / 'strip.jpg').write_bytes(b'x')
            out = run('archive', '--key', 'k', '--work', str(work), '--media', str(media), '--root', str(styles))
            kit = media / 'styles' / 'k' / 'refs' / '02'               # 默认最新一份
            self.assertIn('chunks/ 1 份', out)
            self.assertEqual((kit / '拆解.md').read_text(encoding='utf-8'), '# 拆解')
            self.assertTrue((kit / '区分说明.md').exists())
            self.assertTrue((kit / 'chunks' / '拆解_段01.md').exists())
            self.assertFalse((kit / 'chunks' / 'strips_段01').exists())   # 帧条不搬
            spec = json.loads((styles / 'k' / 'style.json').read_text(encoding='utf-8'))
            self.assertEqual(spec['learned'], {'refs': 1, 'breakdown': 'styles/k/refs/02/拆解.md'})
            # 指定第 1 份；没有 style.json 时只提示怎么写
            out = run('archive', '--key', 'new-key', '--work', str(work), '--media', str(media), '--root', str(styles), '--ref', '1')
            self.assertIn('"breakdown": "styles/new-key/refs/01/拆解.md"', out)
            self.assertTrue((media / 'styles' / 'new-key' / 'refs' / '01' / '拆解.md').exists())
            with self.assertRaises(SystemExit):
                run('archive', '--key', 'k', '--work', str(root / 'nowhere'), '--media', str(media), '--root', str(styles))


class SevenStepStylesTests(unittest.TestCase):
    """2026-11-29 按学风格七步学进来的五种风格：七项、真实素材下限、拆解指针、草稿卡片都在。"""
    KEYS = ('vertical-anchor-broll', 'blackgold-isometric-city', 'cinematic-talk-vlog', 'software-stage-mascot', 'tierlist-koubo')
    REAL = ('real_screenshot', 'real_footage', 'screen_recording')

    def test_learned_with_seven_steps(self):
        specs = style_tools.all_specs()
        if not all(k in specs for k in self.KEYS):
            self.skipTest('这几种风格只在完整版')
        for k in self.KEYS:
            s = specs[k]
            self.assertTrue(all(st != '空' for _, _, st in style_tools.learn_dims(s)), k)
            c = s['content']
            self.assertTrue(c.get('measured_from'), k)                     # 参考片实测配比，0 也要写
            low = sum((c['material_mix'].get(m) or [0, 0])[0] for m in self.REAL)
            self.assertGreaterEqual(low + 1e-9, 0.25, k)                   # 序幕规定：真实素材下限 ≥ 0.25
            self.assertTrue(s['needs_assets'], k)
            self.assertTrue(s['learned']['breakdown'].startswith(f'styles/{k}/refs/'), k)   # 拆解只在本机，规范只存指针
            self.assertEqual(s['gallery']['frame_kind'], 'render', k)
            self.assertTrue((style_tools.SKILL / s['gallery']['frame']).is_file(), k)
            self.assertTrue(s['verified_in'], k)
            library = style_tools.SKILL / 'library'
            cards = [p for d in ('inbox', 'cards') for p in (library / d).glob('L0*.md')
                     if f'style: {k}' in p.read_text(encoding='utf-8')]
            self.assertGreaterEqual(len(cards), 5, k)


if __name__ == '__main__':
    unittest.main()


class WordListTests(unittest.TestCase):
    def test_avoid_saved_as_one_string_is_split_into_words_not_characters(self):
        self.assertEqual(style_tools.word_list('[平面浮窗,模板转场，过冲]'), ['平面浮窗', '模板转场', '过冲'])
        self.assertEqual(style_tools.word_list(['平面浮窗']), ['平面浮窗'])
        self.assertEqual(style_tools.word_list(None), [])


class TemplatedStyleTests(unittest.TestCase):
    def test_styles_with_a_template_pass_l1_even_for_three_shots(self):
        specs = {'stage': {'template': 'assets/templates/stage', 'spec': {}}, 'bare': {'template': None, 'spec': {}}}
        plan = {'timeline': {'fps': 30}, 'shots': [{'id': 's1', 'route': 'three', 'style': 'stage', 'duration_frames': 900}]}
        self.assertEqual(style_tools.check_plan(plan, specs, 'L1', 'stage')[0], [])
        plan['shots'][0]['style'] = 'bare'
        self.assertTrue(style_tools.check_plan(plan, specs, 'L1', 'bare')[0])
        plan['shots'][0].update(route='external', style='stage')
        self.assertTrue(style_tools.check_plan(plan, specs, 'L1', 'stage')[0])
