"""按蓝图剪的对账、素材体检和复测：纯逻辑，用造出来的蓝图和画面方案；ref01 在本机时再跑一遍真实回归用例。"""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import blueprint_check as bc

REF01 = Path(r'D:\VV的AIGC\教材测试\refcheck\ref01')


def pick(name, p='照用', **kw):
    return {'name': name, 'group': 'edit', 'pick': p, 'method': '某法', **kw}


def blueprint(form_change='前 10 秒出镜，后半段全屏 AI 图片配画外音', chosen=None):
    picks = {'form': pick('表现形式', '改', change=form_change),
             'position': pick('景别与人物位置', rule='人居中，脸在画面上三分之一，下半屏留空给素材'),
             'angle': pick('角度与运镜', rule='三脚架固定；近景后期放大约 1.3 倍，用 4K 录'),
             'pip': pick('画中画与版式', rule='素材放下半屏约 45%，上沿羽化，人脸永远不被挡'),
             'mix': pick('素材配比与 B-roll', rule='口播一直在；说到具体的人地物就在下半屏叠一条画面'),
             'subtitle': pick('字幕样式', rule='白字黑边'), 'motion': pick('动态效果', rule='只在开头和关键数字做花字'),
             'light': pick('光线', '不要')}
    bp = {'picks': picks, 'sample_s': 30,
          'measured': {'cuts_per_min': 16.0, 'chars_per_s': 5.0, 'type_pct': {'口播出镜': 95.0, '空镜': 5.0},
                       'over_pct': {'B-roll 视频': 50.0, '花字大字': 10.0}},
          'mine': {'segments': [
              {'id': 's01', 'target_s': 20, 'shots': [
                  {'id': 's01-1', 'base': 'talk', 'source': 'shoot', 'dur_s': 20,
                   'over': [{'id': 's01-1a', 'kind': 'image', 'box': '下半屏约 45%', 'source': 'ai-image', 'dur_s': 5}]}]},
              {'id': 's02', 'target_s': 40, 'shots': [
                  {'id': f's02-{i}', 'base': 'ai', 'source': 'ai-image', 'dur_s': 10,
                   'over': [{'id': f's02-{i}a', 'kind': 'text', 'source': 'edit', 'dur_s': 10}]} for i in range(1, 5)]}]}}
    if chosen is not None:
        bp['conflicts'] = [{'id': 'form-pip', 'between': ['form', 'pip', 'mix'], 'why': '打架', 'chosen': chosen,
                            'options': [{'id': 'keep-pip', 'label': '人一直在'}, {'id': 'keep-form', 'label': '按表现形式'}]}]
    return bp


def shot(i, f, d, **kw):
    return {'id': i, 'role': 'overlay', 'route': 'mg', 'from_frame': f * 30, 'duration_frames': d * 30, 'purpose': '', **kw}


def plan(pip_layout='card'):
    """口播底片 60 秒；s01-1a 做成了 pip_layout，后面四张 AI 图全屏，配花字和字幕。"""
    shots = [shot('s01-1a', 5, 5, layout=pip_layout),
             *[shot(f's02-{i}', 20 + (i - 1) * 10, 10, route='external', props={'image': f'images/s02-{i}.png'}) for i in range(1, 5)],
             *[shot(f's02-{i}a', 20 + (i - 1) * 10, 10, screen_text='大字') for i in range(1, 5)],
             shot('captions', 0, 60, purpose='字幕')]
    return {'schema_version': 1, 'input_mode': 'video', 'base_video': {'file': 'base.mp4'},
            'timeline': {'fps': 30, 'total_frames': 1800, 'width': 1080, 'height': 1920}, 'shots': shots}


class CheckTests(unittest.TestCase):
    def test_an_old_blueprint_gets_its_conflict_found_and_asked(self):
        res = bc.check(blueprint(), plan())
        rows = {r['key']: r for r in res['picks']}
        self.assertEqual([c['id'] for c in res['conflicts']], ['form-pip'])
        self.assertEqual((rows['form']['status'], rows['pip']['status'], rows['mix']['status']), ('冲突',) * 3)
        self.assertIn('s01-1a 做成了证据卡片', rows['pip']['note'])                 # 冲突之外，画面方案的实情也写上
        self.assertTrue(res['ask'][0].startswith('取舍冲突（form-pip）'))
        self.assertIn('画面方案现在是', res['ask'][0])
        self.assertNotIn('light', rows)                                              # 不要的项不对账
        text = bc.check_text(res)
        self.assertIn('## 要问学员', text); self.assertIn('| 画中画与版式 | 照用 | s01-1a |', text)

    def test_once_settled_each_pick_is_done_partial_or_missing(self):
        res = bc.check(blueprint(chosen='keep-pip'), plan())
        rows = {r['key']: r for r in res['picks']}
        self.assertEqual(rows['pip']['status'], '没做')                              # 唯一一处画中画做成了卡片
        self.assertEqual(rows['mix']['status'], '部分'); self.assertIn('全屏', rows['mix']['note'])
        self.assertEqual(rows['subtitle']['status'], '做到')
        self.assertEqual(rows['motion']['status'], '部分'); self.assertIn('花字占全片', rows['motion']['note'])
        self.assertTrue(any(a.startswith('画中画与版式（照用）没做') for a in res['ask']))
        good = bc.check(blueprint(chosen='keep-pip'), plan('lower'))
        self.assertEqual({r['key']: r for r in good['picks']}['pip']['status'], '部分')   # 版式对了，可占比只有参考片的零头
        nocap = plan(); nocap['shots'].pop()
        self.assertEqual({r['key']: r for r in bc.check(blueprint(chosen='keep-pip'), nocap)['picks']}['subtitle']['status'], '没做')

    def test_without_a_plan_it_checks_the_blueprint_itself(self):
        bp = blueprint(chosen='keep-form')
        bp['mine']['segments'][0]['shots'][0]['over'] = []                           # 画中画一处都没排
        rows = {r['key']: r for r in bc.check(bp)['picks']}
        self.assertEqual(rows['pip']['status'], '没做'); self.assertEqual(rows['pip']['plan'], '（还没有画面方案）')
        bp['picks']['pip']['applied_to'] = 'global'                                  # 新蓝图带 applied_to 时以它为准
        self.assertEqual({r['key']: r for r in bc.check(bp)['picks']}['pip']['status'], '做到')

    def test_footage_is_checked_against_what_the_picks_need(self):
        bp = blueprint(chosen='keep-pip')
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(bc, 'probe', lambda path: (1080, 1920)):
            clip = Path(tmp) / 'take.mp4'
            clip.write_bytes(b'x')
            rows, ask = bc.health(bp, [clip], bc.parse_subjects(['take.mp4=0.2:0.6']), (1080, 1920))
        h = rows[0]
        self.assertFalse(h['ok'])
        notes, fixes = '；'.join(h['notes']), '；'.join(h['fixes'])
        self.assertIn('下巴在 60% 高度', notes); self.assertIn('直接叠会挡脸', notes)
        self.assertIn('人像整体上移 8%（154 像素', fixes)
        self.assertIn('最多只能无损放大 1.00 倍', notes); self.assertIn('补拍 4K', fixes)
        self.assertEqual(len(ask), 1)
        with mock.patch.object(bc, 'probe', lambda path: (1080, 1920)):
            rows, ask = bc.health(bp, [Path('take.mp4')], bc.parse_subjects(['0.1:0.45']), (1080, 1920))
        self.assertNotIn('挡脸', '；'.join(rows[0]['notes'])); self.assertEqual(len(ask), 1)   # 分辨率的问题还在
        with self.assertRaises(SystemExit):
            bc.parse_subjects(['0.6:0.2'])

    def test_health_problems_mark_the_shooting_picks_without_asking_twice(self):
        bp = blueprint(chosen='keep-pip')
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(bc, 'probe', lambda path: (1080, 1920)):
            clip = Path(tmp) / 'take.mp4'
            clip.write_bytes(b'x')
            res = bc.check(bp, plan('lower'), [clip], bc.parse_subjects(['0.2:0.6']))
        rows = {r['key']: r for r in res['picks']}
        self.assertEqual(rows['position']['status'], '部分')
        self.assertEqual(sum(1 for a in res['ask'] if 'take.mp4' in a), 1)
        self.assertFalse(any(a.startswith('景别与人物位置') for a in res['ask']))


class MeasureTests(unittest.TestCase):
    def test_the_remeasure_table_flags_numbers_far_from_the_reference(self):
        res = bc.measure(blueprint(chosen='keep-pip'), plan())
        rows = {r['key']: r for r in res['rows']}
        self.assertEqual((rows['talk']['mine'], rows['talk']['ref'], rows['talk']['far']), (25.0, 95.0, True))
        self.assertEqual((rows['broll']['mine'], rows['broll']['far']), (0.0, True))
        self.assertEqual(rows['full']['mine'], 75.0)
        self.assertEqual((rows['text']['mine'], rows['text']['far']), (66.7, True))
        self.assertEqual(rows['cps']['mine'], None)
        self.assertIn('⚠ 超出', bc.measure_text(res))

    def test_the_sample_must_show_every_layout_the_film_uses(self):
        res = bc.measure(blueprint(chosen='keep-pip'), plan('lower'), until=15)
        self.assertEqual(res['window_s'], 15)
        self.assertEqual(res['layouts_used'], ['full', 'lower', 'text'])
        self.assertEqual(res['layouts_missing'], ['full', 'text'])
        self.assertIn('样片里没有的版式：全屏素材、花字大字', bc.measure_text(res))
        self.assertEqual({r['key']: r for r in res['rows']}['broll']['mine'], 33.3)

    def test_choosing_full_screen_pictures_scales_the_overlay_target(self):
        res = bc.measure(blueprint(chosen='keep-form'), plan('lower'))
        rows = {r['key']: r for r in res['rows']}
        self.assertFalse(rows['talk']['far']); self.assertIn('预期', rows['talk']['note'])
        self.assertEqual((rows['talk']['mine'], rows['broll']['ref']), (33.3, 16.6))      # 50% × 出镜 33.3%

    def test_speech_rate_reads_captions(self):
        with tempfile.TemporaryDirectory() as tmp:
            cap = Path(tmp) / 'captions.json'
            cap.write_text(json.dumps({'lines': [{'text': '在悉尼住养老院', 'start': 0, 'end': 1.4}, {'text': '每天{68.93}澳币', 'start': 1.4, 'end': 2.4}]},
                                      ensure_ascii=False), encoding='utf-8')
            self.assertEqual(bc.speech_rate(str(cap), 0, 60), round(12 / 2.4, 1))                # 数字整个算一个字
            self.assertEqual(bc.speech_rate(str(cap), 0, 1), 5.0)


@unittest.skipUnless((REF01 / '蓝图.json').exists() and (REF01 / 'edit' / 'visual-plan.json').exists(), '没有 ref01 回归用例')
class Ref01Regression(unittest.TestCase):
    """ref01：拆解时画中画选了照用，成片几乎没有画中画。三处检查都要报出来。"""

    def test_ref01(self):
        bp = json.loads((REF01 / '蓝图.json').read_text(encoding='utf-8'))
        vp = json.loads((REF01 / 'edit' / 'visual-plan.json').read_text(encoding='utf-8'))
        res = bc.check(bp, vp)
        rows = {r['key']: r for r in res['picks']}
        self.assertEqual(rows['pip']['status'], '冲突')                              # pip/mix 与 form 的冲突
        self.assertEqual(rows['pip']['blueprint'], ['s04-1a'])                       # 只有 s04-1a 一处带 box
        self.assertIn('s04-1a 做成了证据卡片', rows['pip']['note'])
        self.assertTrue(res['ask'][0].startswith('取舍冲突（form-pip）'))
        m = {r['key']: r for r in bc.measure(bp, vp)['rows']}
        self.assertEqual(m['broll']['ref'], 57.0); self.assertTrue(m['broll']['far'])  # 叠加覆盖率远低于参考片的 57%
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = bc.main(['check', '--blueprint', str(REF01 / '蓝图.json'), '--plan', str(REF01 / 'edit' / 'visual-plan.json'), '--footage'])
        self.assertEqual(code, 1); self.assertIn('## 蓝图对账', out.getvalue())


if __name__ == '__main__':
    unittest.main()
