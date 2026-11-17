"""对标拆解：纯逻辑部分不需要 ffmpeg；带 ffmpeg 的用合成视频跑 scan → build → brief 整条链。"""
from collections import Counter
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request

import benchmark as bm


def card(**kw):
    base = {'method': '开头十六法 · 反常', 'did': ['[[t:0]] 一句话配三个镜头'], 'what': '先给常规再给例外', 'look': '常规是什么？',
            'mine': '找一件早该怎样却没有的事', 'ask': '用同一法给我写 3 个开头', 'stills': []}
    base.update(kw)
    return base


def breakdown(**kw):
    bd = {'id': 'r1', 'title': '示例', 'summary': '一条示例参考片', 'target_s': 60,
          'shots': [{'s': 0, 'type': 'talk', 'note': '人对着镜头说', 'in': 'start'},
                    {'s': 2.0, 'type': 'screen', 'note': '录屏', 'in': 'hard'},
                    {'s': 4.0, 'type': 'text', 'note': '落版', 'in': 'fade'}],
          'segments': [{'s': 0, 'name': '钩子', 'what': '提问', 'does': '一句提问', 'need': '你的一句提问'},
                       {'s': 2.0, 'name': '主体', 'what': '演示', 'does': '一段演示', 'need': '你的演示'},
                       {'s': 4.0, 'name': '落版', 'what': '署名', 'does': '名字', 'need': '你的名字'}],
          'cards': {k: card(stills=[{'t': 1.0, 'cap': '例'}] if k in ('subtitle', 'position') else []) for k, _ in bm.CARDS},
          'accuracy': {'measured': ['时长'], 'judged': ['方法归类'], 'issues': [], 'skipped': []}}
    bd.update(kw)
    return bd


class CandidateTests(unittest.TestCase):
    def test_hard_and_weak_cuts_come_from_frame_scores(self):
        scores = [(i / 10, 0.01) for i in range(60)]
        scores[20] = (2.0, 0.55); scores[40] = (4.0, 0.2)
        found = bm.candidates(scores, [(120.0, 1.0)] * 30)
        self.assertEqual([(c['t'], c['kind']) for c in found], [(2.0, 'hard'), (4.0, 'weak')])

    def test_dark_crossings_are_fades_and_a_quick_dip_is_one_cut(self):
        gray = [(120.0, 1.0)] * 60
        for i in range(10, 20):              # 2.0–4.0 秒是黑底卡：进、出各算一个
            gray[i] = (8.0, 1.0)
        gray[40] = (5.0, 1.0)                # 8.0 秒闪黑一帧：只算一个
        found = bm.candidates([], gray)
        self.assertEqual([c['t'] for c in found], [2.0, 4.0, 8.1])
        self.assertTrue(found[2]['dip'])

    def test_a_cut_next_to_a_fade_is_reported_once(self):
        gray = [(120.0, 1.0)] * 20 + [(8.0, 1.0)] * 20
        found = bm.candidates([(4.1, 0.6)], gray)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['kind'], 'hard')

    def test_skeleton_prefills_only_hard_cuts_and_fades(self):
        scan = {'id': 'r1', 'candidates': [{'t': 1.0, 'kind': 'hard'}, {'t': 2.0, 'kind': 'weak'},
                                           {'t': 3.0, 'kind': 'dissolve'}, {'t': 4.0, 'kind': 'fade'}]}
        sk = bm.skeleton(scan)
        self.assertEqual([(s['s'], s['in']) for s in sk['shots']], [(0.0, 'start'), (1.0, 'hard'), (4.0, 'fade')])
        self.assertEqual(set(sk['cards']), {k for k, _ in bm.CARDS})


class CheckTests(unittest.TestCase):
    def test_a_complete_breakdown_passes(self):
        self.assertEqual(bm.check(breakdown(), 6.0), [])

    def test_the_skeleton_is_not_enough(self):
        sk = bm.skeleton({'id': 'r1', 'candidates': []})
        bad = bm.check(sk, 6.0)
        self.assertTrue(any('title' in b for b in bad))
        self.assertTrue(any('cards.hook' in b and 'look' in b for b in bad))
        self.assertTrue(any('accuracy.judged' in b for b in bad))

    def test_shot_type_order_and_length_are_checked(self):
        bd = breakdown()
        bd['shots'][1]['type'] = 'broll'
        bd['shots'][2]['s'] = 9.0
        bad = '\n'.join(bm.check(bd, 6.0))
        self.assertIn("type='broll'", bad)
        self.assertIn('超出片长', bad)

    def test_every_card_and_field_is_required(self):
        bd = breakdown()
        del bd['cards']['subtitle']
        bd['cards']['mix']['did'] = []
        bd['cards']['copy']['stills'] = [{'t': 1.0, 'cap': '例', 'crop': [0, 0.6, 1, 0.6]}]
        bad = '\n'.join(bm.check(bd, 6.0))
        self.assertIn('cards 缺 subtitle', bad)
        self.assertIn('cards.mix（素材配比）没填 did', bad)
        self.assertIn('cards.copy.stills[0].crop', bad)
        bd['cards']['position']['stills'] = []
        self.assertIn('cards.position（人物的摆放位置）要配图', '\n'.join(bm.check(bd, 6.0)))

    def test_long_quotes_are_counted(self):
        bd = breakdown()
        bd['cards']['hook']['did'] = ['这句话是：“' + '字' * 40 + '”', '短的“反常”不算']
        self.assertEqual(bm.quoted_chars(bd), 40)


class MathTests(unittest.TestCase):
    def test_type_totals_sum_to_the_whole(self):
        shots = [{'t': 'talk', 'd': 2.0}, {'t': 'screen', 'd': 2.0}, {'t': 'talk', 'd': 4.0}]
        tot = bm.type_totals(shots, 8.0)
        self.assertEqual(list(tot), ['talk', 'screen'])
        self.assertEqual(tot['talk'], {'sec': 6.0, 'pct': 75.0, 'n': 2})

    def test_colours_are_grouped_not_just_counted(self):
        count = Counter({(200, 40, 40): 60, (208, 48, 40): 20, (20, 20, 220): 20})
        groups = bm.cluster_colors(count, n=2)
        self.assertEqual(len(groups), 2)
        self.assertAlmostEqual(groups[0][1], 0.8)
        self.assertGreater(groups[0][0][0], 190)          # 两种红并成一组
        self.assertEqual(bm.cluster_colors(Counter()), [])

    def test_voice_speed_uses_word_durations_not_the_gaps(self):
        words = [{'text': '今天', 'start': 0.0, 'end': 0.5, 'type': 'word'}, {'text': ' ', 'start': 0.5, 'end': 0.6, 'type': 'spacing'},
                 {'text': '讲剪辑。', 'start': 0.6, 'end': 1.5, 'type': 'word'}, {'text': '好', 'start': 9.0, 'end': 9.5, 'type': 'word'}]
        self.assertEqual(bm.voice_stats({'words': words}, []), {'chars': 6, 'sec': 1.9, 'cps': 3.2})   # 6 字 ÷ 三个词的时长之和
        self.assertIsNone(bm.voice_stats({'words': []}, []))

    def test_skeleton_seconds_add_up_to_the_target(self):
        out = bm.scale_seconds([2.9, 1.5, 11.6, 19.4, 14.0, 20.9, 20.8, 8.9], 90)
        self.assertEqual(sum(out), 90)
        self.assertTrue(all(v >= 1 for v in out))
        self.assertEqual(bm.scale_seconds([50, 50], 7), [4, 3])

    def test_picks_are_read_from_the_pasted_paragraph(self):
        data = {'card_order': [k for k, _ in bm.CARDS], 'cards': {k: {'name': n} for k, n in bm.CARDS}}
        text = ('用对标拆解“示例”（r1）做我的片子，骨架照用，内容换成我的。\n照用：钩子、内容结构、文案形式、字幕样式、人物的摆放位置、转场和特效。\n'
                '要改：表现形式、素材配比。这几项先问我想怎么改。\n不要：风格、色调、字体、观感。这几项按我的频道档案来。\n按同款骨架逐段问我要素材。')
        picks = bm.picks_from_text(text, data)
        self.assertEqual(picks['form'], '改'); self.assertEqual(picks['mix'], '改')
        self.assertEqual(picks['style'], '不要'); self.assertEqual(picks['hook'], '照用')
        self.assertEqual(len(picks), 9)

    def test_a_single_colour_is_its_own_group(self):
        self.assertEqual(bm.cluster_colors(Counter({(40, 200, 120): 5})), [((40, 200, 120), 1.0)])

    def test_range_header(self):
        self.assertEqual(bm.parse_range('bytes=0-99', 1000), (0, 99))
        self.assertEqual(bm.parse_range('bytes=900-', 1000), (900, 999))
        self.assertEqual(bm.parse_range('bytes=-100', 1000), (900, 999))
        self.assertEqual(bm.parse_range('bytes=500-5000', 1000), (500, 999))
        self.assertIsNone(bm.parse_range('bytes=1000-', 1000))
        self.assertIsNone(bm.parse_range('items=0-1', 1000))


class ServeTests(unittest.TestCase):
    def test_a_range_request_returns_just_that_part(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'clip.bin').write_bytes(bytes(range(256)) * 4)
            srv = bm.make_server(tmp, port=0)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                url = f'http://127.0.0.1:{srv.server_address[1]}/clip.bin'
                req = urllib.request.Request(url, headers={'Range': 'bytes=10-19'})
                with urllib.request.urlopen(req, timeout=10) as r:
                    self.assertEqual(r.status, 206)
                    self.assertEqual(r.headers['Content-Range'], 'bytes 10-19/1024')
                    self.assertEqual(r.read(), bytes(range(10, 20)))
                with urllib.request.urlopen(url, timeout=10) as r:
                    self.assertEqual(len(r.read()), 1024)
            finally:
                srv.shutdown(); srv.server_close()


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs ffmpeg')
class ChainTests(unittest.TestCase):
    def test_scan_build_brief_on_a_synthetic_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            clip = tmp / 'ref.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc=d=2:s=180x320:r=10',
                            '-f', 'lavfi', '-i', 'color=c=white:d=2:s=180x320:r=10', '-f', 'lavfi', '-i', 'color=c=black:d=2:s=180x320:r=10',
                            '-filter_complex', '[0][1][2]concat=n=3:v=1:a=0', '-pix_fmt', 'yuv420p', str(clip)], check=True)
            out = tmp / 'benchmark' / 'r1'
            with contextlib.redirect_stdout(io.StringIO()) as log:
                bm.main(['scan', str(clip), '--dir', str(out)])
            scan = json.loads((out / 'scan.json').read_text(encoding='utf-8'))
            self.assertAlmostEqual(scan['duration'], 6.0, delta=0.2)
            self.assertTrue(any(abs(c['t'] - 2.0) < 0.4 for c in scan['candidates']))
            self.assertTrue(any(abs(c['t'] - 4.0) < 0.4 for c in scan['candidates']))
            self.assertTrue((out / 'sheets' / 'hook.jpg').exists() and (out / 'proxy.mp4').exists())
            with self.assertRaises(SystemExit) as stop:       # 骨架没填完，build 拒绝并列出缺项
                bm.main(['build', '--dir', str(out)])
            self.assertIn('还有', str(stop.exception))
            bd = breakdown()
            bd['cards']['position']['stills'] = [{'t': 1.0, 'cap': '机位', 'grid': True}, {'t': 1.0, 'cap': '字幕', 'crop': [0, 0.5, 1, 0.3]}]
            (out / 'breakdown.json').write_text(json.dumps(bd, ensure_ascii=False), encoding='utf-8')
            with contextlib.redirect_stdout(log):
                bm.main(['build', '--dir', str(out)])
                bm.main(['strip', '--dir', str(out), '--at', '2.0'])
                bm.main(['brief', '--dir', str(out), '--pick', 'hook=改', '风格、色调、字体、观感=不要', '--about', '做家装设计，想引流'])
            text = (out / 'data.js').read_text(encoding='utf-8')
            data = json.loads(text[text.index('{'):text.rindex('}') + 1])
            self.assertEqual([s['d'] for s in data['shots']], [2.0, 2.0, round(scan['duration'] - 4.0, 2)])
            self.assertEqual(data['stats']['cuts'], {'hard': 1, 'fade': 1})
            self.assertEqual(len(data['cards']['position']['stills']), 2)
            self.assertTrue(data['cards']['position']['stills'][1]['wide'])
            self.assertTrue(all((out / s['thumb']).exists() for s in data['shots']))
            self.assertIn('data.js', (out / 'index.html').read_text(encoding='utf-8'))
            brief = (out / '对标单.md').read_text(encoding='utf-8')
            self.assertIn('| 钩子 | 改 |', brief)
            self.assertIn('| 风格、色调、字体、观感 | 不要 |', brief)
            self.assertIn('按 60 秒排', brief)
            self.assertIn('## 本人的情况', brief); self.assertIn('做家装设计，想引流', brief)
            self.assertIn('**钩子（改）**', brief); self.assertNotIn('**风格、色调、字体、观感（', brief)
            self.assertEqual(sum(s['target'] for s in data['segs']), 60)
            self.assertTrue(list((out / 'sheets').glob('strip_*.jpg')))
            with self.assertRaises(SystemExit):
                bm.main(['brief', '--dir', str(out), '--pick', 'hook=随便'])


if __name__ == '__main__':
    unittest.main()
