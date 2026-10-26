"""三层档案与创作决策书的结构行为；不涉及真实媒体。"""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import director
from director import main


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        main(list(argv))
    return out.getvalue()


class DirectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='xumu-director-')
        self.ws = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.channel = self.ws / 'channel'
        self.edit = self.ws / 'outputs' / 'demo' / 'edit'
        self.edit.mkdir(parents=True)
        (self.ws / 'talk.mp4').write_bytes(b'not real media')
        (self.ws / 'script.md').write_text('# 文案', encoding='utf-8')
        # 没有 ffprobe 也要能清点
        director.ffprobe_facts = lambda path: None
        run('init', '--workspace', str(self.ws), '--name', '测试频道', '--platform', '抖音')
        run('series', 'add', '--channel', str(self.channel), '--key', 'ai-tutorial', '--title', 'AI 工具教程',
            '--spine', 'narration', '--style', 'whiteboard-world')

    def doc(self):
        return json.loads((self.edit / 'director.json').read_text(encoding='utf-8'))

    def test_init_and_series(self):
        brand = json.loads((self.channel / 'brand.json').read_text(encoding='utf-8'))
        self.assertEqual(brand['name'], '测试频道')
        self.assertEqual(brand['platforms'], ['抖音'])
        series = json.loads((self.channel / 'series' / 'ai-tutorial.json').read_text(encoding='utf-8'))
        self.assertEqual(series['style']['main'], 'whiteboard-world')
        self.assertIn('新建栏目 ai-tutorial', (self.channel / 'changelog.md').read_text(encoding='utf-8'))
        self.assertIn('ai-tutorial', run('series', 'list', '--channel', str(self.channel)))
        with self.assertRaises(SystemExit):
            run('init', '--workspace', str(self.ws))

    def test_series_copy(self):
        run('series', 'add', '--channel', str(self.channel), '--key', 'vlog', '--title', '周末记录',
            '--copy-from', 'ai-tutorial', '--spine', 'storyline')
        copied = json.loads((self.channel / 'series' / 'vlog.json').read_text(encoding='utf-8'))
        self.assertEqual(copied['spine']['kind'], 'storyline')
        self.assertEqual(copied['style']['main'], 'whiteboard-world')

    def test_propose_inherits_and_inventories(self):
        out = run('propose', '--edit', str(self.edit), '--channel', str(self.channel),
                  '--inputs', str(self.ws / 'talk.mp4'), str(self.ws / 'script.md'), '--first-time')
        self.assertIn('决策书草稿已写', out)
        doc = self.doc()
        self.assertEqual(doc['series'], 'ai-tutorial')
        self.assertEqual(doc['mode'], 'full-auto')
        self.assertEqual(doc['grids']['0']['series_action'], 'reuse')
        self.assertEqual(doc['grids']['6']['style_choice'], 'whiteboard-world')
        self.assertEqual(doc['grids']['2']['spine']['kind'], 'narration')
        kinds = sorted(i['kind'] for i in doc['grids']['1']['inputs'])
        self.assertEqual(kinds, ['media', 'text'])
        md = (self.edit / '创作决策书.md').read_text(encoding='utf-8')
        self.assertIn('当前模式', md)
        self.assertIn('全托', md)
        self.assertIn('## 编剧页', md)
        self.assertIn('## 导演页', md)

    def test_no_series_means_new(self):
        run('propose', '--edit', str(self.edit), '--channel', str(self.channel), '--no-default-series')
        doc = self.doc()
        self.assertIsNone(doc['series'])
        self.assertEqual(doc['grids']['0']['series_action'], 'new')
        self.assertEqual(doc['mode'], 'semi')

    def filled_draft(self):
        return {
            'grids': {
                '2': {'spine': {'kind': 'narration', 'source': 'talk.mp4', 'reason': '口播已经把结构说清'}},
                '3': {'promise': '三步学会用 X 剪视频'},
                '4': {'storyline': [
                    {'id': 'S1', 'goal': '引出问题', 'source_refs': ['talk.mp4#0:00-0:20'], 'beat': '铺垫', 'est_duration': 20},
                    {'id': 'S2', 'goal': '演示三步', 'source_refs': ['talk.mp4#0:20-2:00'], 'beat': '证据', 'est_duration': 100},
                ]},
                '5': {'must_keep': ['三步演示'], 'cut_candidates': ['开头寒暄'], 'opener': 'S1', 'target_duration': 150},
                '7': {'visual_ratio': {'person': 0.3, 'real': 0.5, 'animation': 0.2}, 'evidence_segments': ['S2']},
                '9': {'freedom': 'L1'},
            },
            'reasons': ['栏目已定白板，沿用'],
        }

    def test_update_check_confirm_merge(self):
        run('propose', '--edit', str(self.edit), '--channel', str(self.channel), '--inputs', str(self.ws / 'talk.mp4'))
        draft = self.ws / 'draft.json'
        draft.write_text(json.dumps(self.filled_draft(), ensure_ascii=False), encoding='utf-8')
        run('update', '--edit', str(self.edit), '--from', str(draft))
        self.assertEqual(self.doc()['version'], 2)
        run('check', '--edit', str(self.edit))
        with self.assertRaises(SystemExit):
            run('check', '--edit', str(self.edit), '--ready')  # 还没确认
        with self.assertRaises(SystemExit):
            run('merge', '--edit', str(self.edit))
        run('merge', '--edit', str(self.edit), '--draft')  # 草稿可以先写
        run('confirm', '--edit', str(self.edit), '--grids', '0,4,6')
        self.assertIsNone(self.doc()['confirmed_at'])
        run('confirm', '--edit', str(self.edit), '--all', '--mode', 'full-auto')
        doc = self.doc()
        self.assertIsNotNone(doc['confirmed_at'])
        self.assertEqual(doc['grids']['9']['mode'], 'full-auto')
        self.assertIn('可以合并', run('check', '--edit', str(self.edit), '--ready'))
        run('merge', '--edit', str(self.edit))
        project = (self.edit / 'project.md').read_text(encoding='utf-8')
        self.assertIn('## 制作定位', project)
        self.assertIn('| 一句话 | 三步学会用 X 剪视频 | 本片 | 已确认 |', project)
        # 和栏目一样的值标为栏目继承，但带本片的确认状态；本片改过的才标本片
        self.assertIn('| 主风格 | whiteboard-world | 栏目 | 已确认 |', project)
        self.assertIn('| 画面比例 | person 0.3；real 0.5；animation 0.2；strong_motion opener | 本片 | 已确认 |', project)
        self.assertIn('| 旁白 | original | 品牌 | 已确认 |', project)
        self.assertIn('| 品牌色 | 待定 | 待定 |  |', project)
        self.assertIn('| 受众与目的 | 待定 | 待定 |  |', project)
        self.assertIn('S2 证据：演示三步', project)
        self.assertEqual(project.count(director.BEGIN), 1)
        # 再合并一次只替换标记之间的内容
        run('merge', '--edit', str(self.edit))
        self.assertEqual((self.edit / 'project.md').read_text(encoding='utf-8').count(director.BEGIN), 1)

    def test_merge_keeps_other_sections(self):
        run('propose', '--edit', str(self.edit), '--channel', str(self.channel))
        (self.edit / 'project.md').write_text('# demo\n\n## 进度\n\n- 还没开始\n', encoding='utf-8')
        run('merge', '--edit', str(self.edit), '--draft')
        project = (self.edit / 'project.md').read_text(encoding='utf-8')
        self.assertIn('## 进度', project)
        self.assertIn('## 制作定位', project)
        self.assertIn('未全部确认', project)

    def test_validate_rejects_bad_values(self):
        run('propose', '--edit', str(self.edit), '--channel', str(self.channel))
        doc = self.doc()
        doc['grids']['9']['freedom'] = 'L9'
        doc['grids']['0']['series_action'] = 'maybe'
        errors = director.validate(doc)
        self.assertTrue(any('freedom' in e for e in errors))
        self.assertTrue(any('series_action' in e for e in errors))


if __name__ == '__main__':
    unittest.main()
