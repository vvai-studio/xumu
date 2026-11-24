"""参考片拆解：纯逻辑部分不需要 ffmpeg；带 ffmpeg 的用合成视频跑 scan → build → pick → plan → status 整条链。"""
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

import refcheck as rc


def card(group='content', **kw):
    base = {'method': '开头十六法 · 反常', 'did': ['[[t:0]] 一句话配三个镜头'], 'what': '先给常规再给例外', 'look': '常规是什么？',
            'mine': '找一件早该怎样却没有的事', 'stills': []}
    if group in rc.RULE_GROUPS:
        base['rule'] = '字幕放在画面 60% 高度，重点词变黄'
    base.update(kw)
    return base


def breakdown(**kw):
    bd = {'id': 'r1', 'title': '示例', 'summary': '一条示例参考片', 'target_s': 60,
          'shots': [{'s': 0, 'type': 'talk', 'size': 'mid', 'note': '人对着镜头说', 'in': 'start', 'over': ['image']},
                    {'s': 2.0, 'type': 'screen', 'note': '录屏', 'in': 'hard', 'over': [{'kind': 'pip', 'box': '右下小窗'}]},
                    {'s': 4.0, 'type': 'text', 'note': '落版', 'in': 'fade'}],
          'segments': [{'s': 0, 'name': '钩子', 'what': '提问', 'does': '一句提问', 'need': '你的一句提问'},
                       {'s': 2.0, 'name': '主体', 'what': '演示', 'does': '一段演示', 'need': '你的演示'},
                       {'s': 4.0, 'name': '落版', 'what': '署名', 'does': '名字', 'need': '你的名字'}],
          'cards': {k: card(g, stills=[{'t': 1.0, 'cap': '例'}] if k in rc.NEED_STILLS else []) for k, _, g in rc.CARDS},
          'accuracy': {'measured': ['时长'], 'judged': ['方法归类'], 'issues': [], 'skipped': []}}
    bd.update(kw)
    return bd


def page_data(**stats):
    """build 写进 data.js 的东西里，pick 用得到的那部分。"""
    base = {'cuts_per_min': 20.0, 'body_avg': 2.5, 'voice': {'chars': 300, 'sec': 75.0, 'cps': 4.0}, 'overs': {'pip': {'pct': 30.0, 'n': 2}},
            'sizes': {'mid': {'pct': 60.0, 'n': 3}}, 'moves': {'fixed': {'pct': 60.0, 'n': 3}}, 'cuts': {'hard': 5},
            'audio': {'bed': True, 'speech_db': -20, 'gap_db': -32, 'cut_hits': [2.0], 'cuts': 5}}
    base.update(stats)
    return {'id': 'r1', 'title': '示例', 'summary': '一条示例参考片', 'target_s': 60, 'card_order': [k for k, _, _ in rc.CARDS],
            'cards': {k: {'name': n, 'group': g, 'absent': False, 'method': '某法', 'rule': '照着做'} for k, n, g in rc.CARDS},
            'segs': [{'id': 's01', 'name': '钩子', 'what': '提问', 'does': '一句提问', 'need': '你的提问', 'd': 3.0, 'pct': 10.0},
                     {'id': 's02', 'name': '主体', 'what': '演示', 'does': '一段演示', 'need': '你的演示', 'd': 27.0, 'pct': 90.0}],
            'type_totals': {'talk': {'pct': 70.0}, 'screen': {'pct': 30.0}}, 'palette': [{'hex': '#aa3322'}], 'stats': base}


SCAN = {'source': 'ref.mp4', 'duration': 30.0, 'width': 1080, 'height': 1920}


def mine(**kw):
    base = {'voice': {'mode': 'on_camera'}, 'props': ['一个旧相框'],
            'segments': [{'id': 's01', 'script': '开了八年店，我到今天还是不敢看店里的差评。',
                          'shots': [{'base': 'talk', 'what': '我对着镜头说', 'how': '中景，平拍，固定，窗边侧光', 'dur_s': 6, 'line': '说钩子', 'source': 'shoot'}]},
                         {'id': 's02', 'script': '第一年亏了三万。' * 20,
                          'shots': [{'base': 'talk', 'what': '我坐着讲', 'how': '近景，平拍，固定', 'dur_s': 50, 'source': 'shoot',
                                     'over': [{'kind': 'image', 'box': '上半屏', 'what': '空着的店面', 'source': 'ai-image', 'dur_s': 3},
                                              {'kind': 'text', 'what': '大字：三万'}]}]}],
            'claims': [{'id': 'c1', 'say': '开了八年店', 'by': '本人'}, {'id': 'c2', 'say': '第一年亏了三万', 'by': '本人'}]}
    base.update(kw)
    return base


class CandidateTests(unittest.TestCase):
    def test_hard_and_weak_cuts_come_from_frame_scores(self):
        scores = [(i / 10, 0.01) for i in range(60)]
        scores[20] = (2.0, 0.55); scores[40] = (4.0, 0.2)
        found = rc.candidates(scores, [(120.0, 1.0)] * 30)
        self.assertEqual([(c['t'], c['kind']) for c in found], [(2.0, 'hard'), (4.0, 'weak')])

    def test_dark_crossings_are_fades_and_a_quick_dip_is_one_cut(self):
        gray = [(120.0, 1.0)] * 60
        for i in range(10, 20):              # 2.0–4.0 秒是黑底卡：进、出各算一个
            gray[i] = (8.0, 1.0)
        gray[40] = (5.0, 1.0)                # 8.0 秒闪黑一帧：只算一个
        found = rc.candidates([], gray)
        self.assertEqual([c['t'] for c in found], [2.0, 4.0, 8.1])
        self.assertTrue(found[2]['dip'])

    def test_a_cut_next_to_a_fade_is_reported_once(self):
        gray = [(120.0, 1.0)] * 20 + [(8.0, 1.0)] * 20
        found = rc.candidates([(4.1, 0.6)], gray)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['kind'], 'hard')

    def test_skeleton_prefills_only_hard_cuts_and_fades(self):
        scan = {'id': 'r1', 'candidates': [{'t': 1.0, 'kind': 'hard'}, {'t': 2.0, 'kind': 'weak'},
                                           {'t': 3.0, 'kind': 'dissolve'}, {'t': 4.0, 'kind': 'fade'}]}
        sk = rc.skeleton(scan)
        self.assertEqual([(s['s'], s['in']) for s in sk['shots']], [(0.0, 'start'), (1.0, 'hard'), (4.0, 'fade')])
        self.assertEqual(set(sk['cards']), {k for k, _, _ in rc.CARDS})
        self.assertIn('rule', sk['cards']['subtitle']); self.assertNotIn('rule', sk['cards']['hook'])


class CheckTests(unittest.TestCase):
    def test_there_are_seventeen_cards_in_three_frameworks(self):
        self.assertEqual(Counter(g for _, _, g in rc.CARDS), {'content': 6, 'shoot': 4, 'edit': 7})
        self.assertEqual(len({k for k, _, _ in rc.CARDS}), 17)

    def test_a_complete_breakdown_passes(self):
        self.assertEqual(rc.check(breakdown(), 6.0), [])

    def test_the_skeleton_is_not_enough(self):
        sk = rc.skeleton({'id': 'r1', 'candidates': []})
        bad = rc.check(sk, 6.0)
        self.assertTrue(any('title' in b for b in bad))
        self.assertTrue(any('cards.hook' in b and 'look' in b for b in bad))
        self.assertTrue(any('accuracy.judged' in b for b in bad))

    def test_shot_type_order_and_length_are_checked(self):
        bd = breakdown()
        bd['shots'][1]['type'] = 'broll'
        bd['shots'][2]['s'] = 9.0
        bad = '\n'.join(rc.check(bd, 6.0))
        self.assertIn("type='broll'", bad)
        self.assertIn('超出片长', bad)

    def test_people_shots_need_a_size_and_overlays_a_known_kind(self):
        bd = breakdown()
        del bd['shots'][0]['size']
        bd['shots'][1]['over'] = ['sticker']
        bd['shots'][1]['move'] = 'zoom'
        bad = '\n'.join(rc.check(bd, 6.0))
        self.assertIn('要写景别', bad)
        self.assertIn("叠加层 'sticker'", bad)
        self.assertIn("move='zoom'", bad)
        self.assertEqual(len(rc.check(bd, 6.0)), 3)        # 录屏和文字卡不用写景别

    def test_every_card_and_field_is_required(self):
        bd = breakdown()
        del bd['cards']['subtitle']
        bd['cards']['mix']['did'] = []
        bd['cards']['pip']['rule'] = ''
        bd['cards']['copy']['stills'] = [{'t': 1.0, 'cap': '例', 'crop': [0, 0.6, 1, 0.6]}]
        bad = '\n'.join(rc.check(bd, 6.0))
        self.assertIn('cards 缺 subtitle', bad)
        self.assertIn('cards.mix（素材配比与 B-roll）没填 did', bad)
        self.assertIn('cards.pip（画中画与版式）没填 rule', bad)
        self.assertIn('cards.copy.stills[0].crop', bad)
        bd['cards']['light']['stills'] = []
        self.assertIn('cards.light（光线）要配图', '\n'.join(rc.check(bd, 6.0)))

    def test_a_card_the_reference_does_not_have_needs_only_two_fields(self):
        bd = breakdown()
        bd['cards']['sound'] = {'absent': True, 'did': ['全片没有背景音乐'], 'mine': '可以不加'}
        bd['cards']['light'] = {'absent': True, 'did': ['全是录屏，没有实拍'], 'mine': '不涉及'}
        self.assertEqual(rc.check(bd, 6.0), [])
        bd['cards']['sound']['mine'] = ''
        self.assertIn('cards.sound（BGM 与音效）没填 mine', '\n'.join(rc.check(bd, 6.0)))

    def test_long_quotes_are_counted(self):
        bd = breakdown()
        bd['cards']['hook']['did'] = ['这句话是：“' + '字' * 40 + '”', '短的“反常”不算']
        self.assertEqual(rc.quoted_chars(bd), 40)


class MathTests(unittest.TestCase):
    def test_type_totals_sum_to_the_whole(self):
        shots = [{'t': 'talk', 'd': 2.0}, {'t': 'screen', 'd': 2.0}, {'t': 'talk', 'd': 4.0}]
        tot = rc.type_totals(shots, 8.0)
        self.assertEqual(list(tot), ['talk', 'screen'])
        self.assertEqual(tot['talk'], {'sec': 6.0, 'pct': 75.0, 'n': 2})

    def test_overlays_and_sizes_are_measured_by_shot_length(self):
        shots = [{'t': 'talk', 'd': 2.0, 'over': ['image', 'text'], 'size': 'mid'}, {'t': 'screen', 'd': 2.0, 'over': ['pip'], 'size': ''},
                 {'t': 'talk', 'd': 4.0, 'over': [], 'size': 'mid'}]
        self.assertEqual(rc.spread(shots, 'over', rc.OVERS, 8.0), {'image': {'sec': 2.0, 'pct': 25.0, 'n': 1}, 'text': {'sec': 2.0, 'pct': 25.0, 'n': 1},
                                                                  'pip': {'sec': 2.0, 'pct': 25.0, 'n': 1}})
        self.assertEqual(rc.spread(shots, 'size', rc.SIZES, 8.0), {'mid': {'sec': 6.0, 'pct': 75.0, 'n': 2}})

    def test_colours_are_grouped_not_just_counted(self):
        count = Counter({(200, 40, 40): 60, (208, 48, 40): 20, (20, 20, 220): 20})
        groups = rc.cluster_colors(count, n=2)
        self.assertEqual(len(groups), 2)
        self.assertAlmostEqual(groups[0][1], 0.8)
        self.assertGreater(groups[0][0][0], 190)          # 两种红并成一组
        self.assertEqual(rc.cluster_colors(Counter()), [])
        self.assertEqual(rc.cluster_colors(Counter({(40, 200, 120): 5})), [((40, 200, 120), 1.0)])

    def test_voice_speed_uses_word_durations_not_the_gaps(self):
        words = rc.spoken_words({'words': [{'text': '今天', 'start': 0.0, 'end': 0.5, 'type': 'word'}, {'text': ' ', 'start': 0.5, 'end': 0.6, 'type': 'spacing'},
                                           {'text': '讲剪辑。', 'start': 0.6, 'end': 1.5, 'type': 'word'}, {'text': '好', 'start': 9.0, 'end': 9.5, 'type': 'word'}]})
        self.assertEqual(rc.voice_stats(words), {'chars': 6, 'sec': 1.9, 'cps': 3.2})   # 6 字 ÷ 三个词的时长之和
        self.assertEqual(rc.voice_stats(words, 0.0, 2.0)['chars'], 5)                    # 只算这一段里的
        self.assertIsNone(rc.voice_stats(words, 2.0, 8.0))
        self.assertIsNone(rc.voice_stats([]))

    def test_sound_in_the_gaps_between_words_means_a_bed(self):
        words = [{'start': 0.0, 'end': 2.0, 'n': 8}, {'start': 4.0, 'end': 6.0, 'n': 8}]
        with_bed = [-20] * 20 + [-30] * 20 + [-20] * 20
        quiet = [-20] * 20 + [-70] * 20 + [-20] * 20
        a = rc.audio_stats(with_bed, [], words)
        self.assertTrue(a['bed']); self.assertEqual((a['speech_db'], a['gap_db'], a['basis']), (-20, -30, 'transcript'))
        self.assertFalse(rc.audio_stats(quiet, [], words)['bed'])
        self.assertIsNone(rc.audio_stats([-20] * 60, [], [{'start': 0.0, 'end': 6.0, 'n': 20}])['bed'])   # 没有停顿，量不出
        self.assertEqual(rc.audio_stats([-90] * 30, [], []), {'silent': True})
        self.assertIsNone(rc.audio_stats([], [], []))

    def test_a_sudden_rise_on_a_cut_is_a_hit_but_a_sentence_start_is_not(self):
        env = [-40] * 60
        env[30] = -15                                     # 3.0 秒突然响一下，不在任何一句话的开头
        env[50] = -15                                     # 5.0 秒也响，但正好是一句话的开头
        words = [{'start': 0.0, 'end': 2.0, 'n': 8}, {'start': 5.0, 'end': 5.5, 'n': 2}]
        a = rc.audio_stats(env, [3.1, 5.0, 1.0], words)
        self.assertEqual(a['cut_hits'], [3.1]); self.assertEqual(a['hits'], 1); self.assertEqual(a['cuts'], 3)
        self.assertEqual(rc.audio_stats(env, [3.1], words, unheard=[(3.0, 4.0)])['cut_hits'], [])   # 转录漏掉的说话声开头也不算

    def test_speech_the_transcript_missed_is_not_counted_as_a_gap(self):
        words = [{'start': 0.0, 'end': 2.0, 'n': 8}]
        env = [-20] * 50 + [-48] * 10                       # 0–2 秒有词，2–5 秒有人说话但转录漏了，5–6 秒才是真的安静
        self.assertTrue(rc.audio_stats(env, [], words)['bed'])                 # 不排除就会把漏掉的说话当成“间隙里有声音”
        a = rc.audio_stats(env, [], words, unheard=[(2.0, 5.0)])
        self.assertFalse(a['bed']); self.assertEqual((a['gap_db'], a['unheard_s']), (-48, 3.0))

    def test_timeline_flags_talking_shots_with_no_transcribed_words(self):
        scan = {'duration': 6.0, 'width': 1080, 'height': 1920, 'fps': 30, 'has_audio': True, 'audio': {'env': [-20] * 60}}
        bd = breakdown()
        bd['shots'][1].update(type='interview', size='mid')
        shots, segs, stats = rc.timeline(scan, bd, [{'start': 0.2, 'end': 1.8, 'n': 6}])
        self.assertEqual(stats['unheard'], [[2.0, 4.0]])
        self.assertIn('2.0 秒是有人说话但转录没认出来的', rc.audio_line(stats['audio']))
        self.assertIn('0:02–0:04', '\n'.join(rc.transcript_note('t.json', stats)))
        self.assertEqual(rc.timeline(scan, bd, [])[2]['unheard'], [])          # 没有转录就谈不上漏
        self.assertEqual([s['id'] for s in segs], ['s01', 's02', 's03']); self.assertNotIn('thumb', shots[0])

    def test_skeleton_seconds_add_up_to_the_target(self):
        out = rc.scale_seconds([2.9, 1.5, 11.6, 19.4, 14.0, 20.9, 20.8, 8.9], 90)
        self.assertEqual(sum(out), 90)
        self.assertTrue(all(v >= 1 for v in out))
        self.assertEqual(rc.scale_seconds([50, 50], 7), [4, 3])

    def test_a_long_reference_squeezed_short_keeps_a_real_hook(self):
        # 6 分 42 秒的参考片压成 60 秒：钩子 8.4 秒按占比只剩 1 秒，应保留 8 秒；其余每段至少 3 秒
        durs = [8.4, 27.8, 31.9, 91.4, 60.0, 78.8, 34.7, 69.3]
        pcts = [round(d / 402.1 * 100, 1) for d in durs]
        out = rc.scale_seconds(pcts, 60, rc.seg_floors(durs, 60))
        self.assertEqual(sum(out), 60); self.assertEqual(out[0], 8); self.assertTrue(all(v >= 3 for v in out))
        self.assertEqual(rc.seg_floors([2.0, 10.0], 60), [3, 3])              # 钩子短于 3 秒也给 3 秒
        self.assertEqual(rc.seg_floors([8.0] * 10, 20), [1] * 10)             # 放不下就退回每段 1 秒
        self.assertEqual(sum(rc.scale_seconds([10.0] * 10, 20, [1] * 10)), 20)

    def test_structure_change_can_drop_segments_and_respread_the_time(self):
        data = page_data()
        data['segs'].append({'id': 's03', 'name': '收尾', 'what': '号召', 'does': '一句号召', 'need': '你的号召', 'd': 5.0, 'pct': 10.0})
        change = {'structure': {'pick': '改', 'change': '拿掉主体'}}
        bp = rc.make_blueprint(data, SCAN, change, '', 30, drops=rc.resolve_drops(data, ['主体']))
        self.assertEqual([s['id'] for s in bp['segments']], ['s01', 's03']); self.assertEqual(bp['dropped'], ['s02'])
        self.assertEqual([s['target_s'] for s in bp['segments']], [15, 15])    # 留下的两段占比相同，平分 30 秒
        four = rc.scale_seconds([2.1, 6.9, 22.7, 17.2], 60, rc.seg_floors([8.4, 27.8, 91.4, 69.3], 60))
        self.assertEqual(four, [8, 8, 25, 19])                                 # 占比按留下的段重算，不平均摊
        self.assertIn('拿掉的段：s02 主体', rc.brief_text(bp))
        again = rc.make_blueprint(data, SCAN, change, None, None, old=bp)        # 重跑 pick 不传 --drop：沿用上一版
        self.assertEqual(again['dropped'], ['s02'])
        self.assertNotIn('dropped', rc.make_blueprint(data, SCAN, {}, None, None, old=bp))   # 结构改回照用：全部放回
        for names in (['钩子'], ['没有这段'], ['主体', '收尾']):
            with self.assertRaises(SystemExit):
                rc.resolve_drops(data, names)
        bad, _, _ = rc.check_mine(bp, {'voice': {'mode': 'self'}, 'segments': [{'id': 's02', 'script': '一句'}]})
        self.assertTrue(any('已经拿掉了' in b for b in bad))
        nudge = rc.brief_text(rc.make_blueprint(data, SCAN, change, '', 30))
        self.assertIn('用 pick --drop 记下', nudge)

    def test_range_header(self):
        self.assertEqual(rc.parse_range('bytes=0-99', 1000), (0, 99))
        self.assertEqual(rc.parse_range('bytes=900-', 1000), (900, 999))
        self.assertEqual(rc.parse_range('bytes=-100', 1000), (900, 999))
        self.assertEqual(rc.parse_range('bytes=500-5000', 1000), (500, 999))
        self.assertIsNone(rc.parse_range('bytes=1000-', 1000))
        self.assertIsNone(rc.parse_range('items=0-1', 1000))


class PickTests(unittest.TestCase):
    def test_picks_are_read_line_by_line(self):
        text = '对标取舍（r1 · 示例）\n改｜钩子｜想用提问开头\n改｜转场\n不要｜光线\n不要 | BGM 与音效\n其余照用'
        picks = rc.parse_picks(text, page_data())
        self.assertEqual(picks['hook'], {'pick': '改', 'change': '想用提问开头'})
        self.assertEqual(picks['transition'], {'pick': '改', 'change': ''})
        self.assertEqual(picks['light']['pick'], '不要'); self.assertEqual(picks['sound']['pick'], '不要')
        self.assertEqual(len(picks), 4)

    def test_a_whole_framework_can_be_dropped(self):
        picks = rc.parse_picks('不要｜拍摄框架\n其余照用', page_data())
        self.assertEqual(sorted(picks), ['angle', 'light', 'position', 'scene'])

    def test_text_without_any_pick_is_refused_not_read_as_keep_all(self):
        with self.assertRaises(SystemExit) as stop:
            rc.parse_picks('随便一段没复制对的话', page_data())
        self.assertIn('没有读到取舍', str(stop.exception))
        self.assertEqual(rc.parse_picks('对标取舍（r1）\n全部照用', page_data()), {})
        with self.assertRaises(SystemExit) as stop:
            rc.parse_picks('不要｜灯光\n其余照用', page_data())
        self.assertIn('不认识的项“灯光”', str(stop.exception))

    def test_a_dropped_item_takes_nothing_from_the_reference(self):
        drop = {'pick': '不要', 'change': ''}
        bp = rc.make_blueprint(page_data(), SCAN, {'structure': drop, 'mix': drop, 'pip': drop, 'style': drop, 'rhythm': drop, 'sound': drop},
                               '做家装设计', None)
        self.assertEqual(bp['segments'], []); self.assertIn('不照参考片', bp['segments_note'])
        self.assertEqual(bp['picks']['mix'], {'name': '素材配比与 B-roll', 'group': 'edit', 'pick': '不要'})
        for gone in ('type_pct', 'over_pct', 'palette', 'cuts_per_min', 'chars_per_s', 'audio'):
            self.assertNotIn(gone, bp['measured'])
        self.assertEqual(bp['measured']['size_pct'], {'中景': 60.0})
        text = rc.brief_text(bp)
        self.assertNotIn('同款骨架', text); self.assertNotIn('素材配比：', text)
        self.assertIn('| 素材配比与 B-roll | 不要 |  | 不照参考片，按本人自己的来 |', text)

    def test_the_blueprint_carries_rules_numbers_and_a_scaled_skeleton(self):
        bp = rc.make_blueprint(page_data(), SCAN, {'hook': {'pick': '改', 'change': '用提问开头'}}, '做家装设计', 90)
        self.assertEqual((bp['status'], bp['revision'], bp['aspect'], bp['sample_s']), ('拆解中', 1, '9:16', 30))
        self.assertEqual([s['target_s'] for s in bp['segments']], [9, 81])
        self.assertEqual(bp['picks']['subtitle']['rule'], '照着做'); self.assertNotIn('rule', bp['picks']['hook'])
        self.assertEqual(bp['picks']['hook']['change'], '用提问开头')
        self.assertEqual(bp['measured']['chars_per_s'], 4.0); self.assertEqual(bp['measured']['over_pct'], {'人物小窗': 30.0})
        text = rc.brief_text(bp)
        self.assertIn('| 钩子 | 改 | 某法 | 改成：用提问开头 |', text); self.assertIn('按 90 秒排', text)
        self.assertIn('## 本人的情况', text); self.assertIn('人声间隙里一直有声音', text)
        again = rc.make_blueprint(page_data(), SCAN, {}, None, None, old=bp)
        self.assertEqual((again['revision'], again['about'], again['target_s']), (2, '做家装设计', 90))


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.bp = rc.make_blueprint(page_data(), SCAN, {}, '', 60)      # s01 6 秒，s02 54 秒，每秒 4 字

    def test_a_complete_plan_passes_and_overlays_become_their_own_rows(self):
        bad, warn, segs = rc.check_mine(self.bp, mine())
        self.assertEqual((bad, warn), ([], []))
        rows = [row for _, row in rc.plan_layers(segs)]
        self.assertEqual([r['id'] for r in rows], ['s01-1', 's02-1', 's02-1a'])       # 花字是剪辑时做的，不进拍摄单
        self.assertEqual(rows[2]['source'], 'ai-image'); self.assertEqual(rows[2]['layer'], '叠加 · B-roll 图片（上半屏）')
        self.assertEqual([(o['id'], o['source']) for o in segs[1]['shots'][0]['over']], [('s02-1a', 'ai-image'), ('s02-1b', 'edit')])
        m = mine(); m['segments'][1]['shots'][0]['over'][1].pop('what')
        self.assertIn('s02-1b 没写 what', '\n'.join(rc.check_mine(self.bp, m)[0]))
        self.assertEqual(segs[0]['limit'], 24)

    def test_full_screen_text_cards_are_made_in_the_edit(self):
        m = mine()
        m['segments'][0]['shots'].append({'base': 'text', 'what': '黑底大字：面包骗不了人', 'dur_s': 3})
        bad, _, segs = rc.check_mine(self.bp, m)
        self.assertEqual(bad, []); self.assertEqual(segs[0]['shots'][1]['source'], 'edit')
        self.assertNotIn('s01-2', [r['id'] for _, r in rc.plan_layers(segs)])     # 不进拍摄单
        m['segments'][0]['shots'][1].pop('what')
        self.assertIn('s01-2 没写 what', '\n'.join(rc.check_mine(self.bp, m)[0]))
        m['segments'][0]['shots'][1].update(what='手写的价目牌', source='shoot')     # 也可以真的去拍一张
        self.assertIn('s01-2 要实拍：写 how', '\n'.join(rc.check_mine(self.bp, m)[0]))

    def test_each_segment_says_how_its_words_are_voiced(self):
        m = mine()
        m['segments'][1]['shots'] = [{'base': 'live', 'what': '揉面的手', 'how': '特写，俯拍', 'dur_s': 44, 'source': 'shoot'},
                                     {'base': 'talk', 'what': '对镜头说一句', 'how': '中景', 'dur_s': 10, 'line': '面包骗不了人', 'source': 'shoot'}]
        segs = rc.check_mine(self.bp, m)[2]
        self.assertEqual([s['say'] for s in segs], ['camera', 'both'])
        m['segments'][1]['shots'].pop()
        self.assertEqual(rc.check_mine(self.bp, m)[2][1]['say'], 'record')          # 没有出镜的镜头：全部照稿录音
        m['segments'][1]['script'] = ''
        self.assertEqual(rc.check_mine(self.bp, m)[2][1]['say'], 'none')
        self.assertEqual([s['say'] for s in rc.check_mine(self.bp, mine(voice={'mode': 'clone'}))[2]], ['tts', 'tts'])
        bp = dict(self.bp, voice={'mode': 'on_camera'}, mine={'segments': rc.check_mine(self.bp, m)[2] + segs})
        self.assertIn('s02 这几段', rc.record_note(bp))

    def test_too_few_words_for_the_slot_is_a_warning_with_a_way_out(self):
        m = mine()
        m['segments'][1]['script'] = '第一年亏了三万。'
        bad, warn, _ = rc.check_mine(self.bp, m)
        self.assertEqual(bad, []); self.assertIn('台词只有 7 字', warn[0]); self.assertIn('target_s', warn[0])
        m['segments'][1]['target_s'] = 2                                             # 缩短这一段
        m['segments'][1]['shots'][0]['dur_s'] = 2
        bad, warn, segs = rc.check_mine(self.bp, m)
        self.assertEqual((bad, warn, segs[1]['target_s']), ([], [], 2))

    def test_ai_cannot_stand_in_for_evidence_or_a_real_person_or_run_long(self):
        m = mine()
        m['segments'][0]['shots'][0].update(source='ai-video', dur_s=8)
        m['segments'][1]['shots'][0]['over'] = [{'kind': 'image', 'what': '订单截图', 'source': 'ai-image', 'evidence': True},
                                                 {'kind': 'pip', 'what': '我的小窗', 'source': 'ai-video'},
                                                 {'kind': 'video', 'what': '推轮椅的老人', 'source': 'ai-video', 'dur_s': 7}]
        bad = '\n'.join(rc.check_mine(self.bp, m)[0])
        self.assertIn('s01-1 是真人出镜的画面', bad)
        self.assertIn('s01-1 是 AI 视频，8 秒超过每段 6 秒', bad)
        self.assertIn('s02-1a 是证据镜头', bad)
        self.assertIn('s02-1b 是真人出镜的画面', bad)
        self.assertIn('s02-1c 是 AI 视频，7 秒超过每段 6 秒', bad)
        m['segments'][1]['shots'][0]['over'] = [{'kind': 'video', 'what': '推轮椅的老人', 'source': 'ai-video', 'dur_s': 6}]
        self.assertFalse([b for b in rc.check_mine(self.bp, m)[0] if 's02' in b])

    def test_a_web_capture_needs_a_link_and_the_line_to_mark(self):
        m = mine()
        m['segments'][1]['shots'][0]['over'] = [{'kind': 'image', 'what': '政府官网那一段', 'source': 'web', 'evidence': True},
                                                 {'kind': 'pip', 'what': '我的小窗', 'source': 'web', 'url': 'https://a.gov.au/x', 'mark': '一句原文在这'}]
        bad = '\n'.join(rc.check_mine(self.bp, m)[0])
        self.assertIn('s02-1a 要截取网页：写 url', bad)
        self.assertNotIn('写 mark', bad)                                # 原句可以不写：给个大概链接就行
        self.assertIn('s02-1b 是真人出镜的画面，不能用网页截图来顶', bad)
        m['segments'][1]['shots'][0]['over'] = [{'kind': 'image', 'what': '政府官网那一段', 'source': 'web', 'evidence': True,
                                                 'url': 'https://a.gov.au/x', 'mark': 'The new Act started on 1 November 2025'}]
        bad, _, segs = rc.check_mine(self.bp, m)
        self.assertFalse([b for b in bad if 's02' in b])               # 证据画面可以截官网，不算生成
        o = segs[1]['shots'][0]['over'][0]
        self.assertEqual((o['url'], o['mark']), ('https://a.gov.au/x', 'The new Act started on 1 November 2025'))
        row = [r for _, r in rc.plan_layers(segs) if r['id'] == 's02-1a'][0]
        self.assertTrue(row['how'].startswith('不用拍，剪辑时截取 https://a.gov.au/x，黄色荧光笔划出原句'))
        self.assertNotIn('url', segs[0]['shots'][0])                   # 别的来源不带这两个字段

    def test_lines_with_numbers_or_policy_need_a_source(self):
        self.assertEqual(rc.fact_lines('去年11月，新法开始实施。我们一起把账算清楚。房费可以一次付。'), ['去年11月，新法开始实施'])
        self.assertEqual(len(rc.fact_lines('自付百分之十七点五。普通优先级要等七八个月；全澳十万多位在排队！')), 3)
        m = mine(claims=[])
        warn = '\n'.join(rc.check_mine(self.bp, m)[1])
        self.assertIn('s01 有 1 句讲了数字或政策，没写出处：“开了八年店', warn); self.assertIn('"by": "本人"', warn)
        m = mine()                                                     # 本人自己的经历：写 by 本人，不用网址
        self.assertEqual(rc.check_mine(self.bp, m)[:2], ([], []))
        m['claims'].append({'id': 'c3', 'say': '第一年亏了三万', 'by': '澳洲卫生部'})
        bad = '\n'.join(rc.check_mine(self.bp, m)[0])
        self.assertIn('claims 第 3 条（c3） 没写 url', bad)
        self.assertNotIn('quote', bad); self.assertNotIn('checked', bad)   # 公开出处只要链接，原文和日期可选
        m['claims'][2]['url'] = 'https://www.health.gov.au/x'
        self.assertFalse([b for b in rc.check_mine(self.bp, m)[0] if 'c3' in b])
        m['claims'][2] = {'id': 'c1', 'say': '开了八年店', 'by': '本人'}
        self.assertIn('id 重复了', '\n'.join(rc.check_mine(self.bp, m)[0]))

    def test_a_shot_can_hang_a_source_and_inherit_its_link(self):
        m = mine()
        m['segments'][1]['script'] = '新法从去年11月开始实施。' + '第一年亏了三万。' * 19
        m['claims'].append({'id': 'c3', 'say': '新法从去年11月开始实施', 'by': '澳洲卫生部', 'url': 'https://www.health.gov.au/act',
                            'quote': 'The new Act started on 1 November 2025', 'checked': '2026-11-24'})
        bad, warn, segs = rc.check_mine(self.bp, m)
        self.assertEqual(bad, []); self.assertIn('有出处、画面没用上：c3 截官网', '\n'.join(warn))
        self.assertEqual([len(rc.NUM.findall(x)) for x in ('政府按八个等级拨钱，一年从一万一到八万多澳币', '每天基本费68块9', '自付百分之十七点五')], [4, 2, 1])
        m['claims'][2]['show'] = False                                 # 只在嘴上说
        self.assertEqual(rc.check_mine(self.bp, m)[1], [])
        m['claims'][2].pop('show')
        m['segments'][1]['shots'][0]['over'][0] = {'kind': 'image', 'what': '卫生部官网那一句', 'source': 'web', 'claim': 'c3', 'dur_s': 4}
        bad, warn, segs = rc.check_mine(self.bp, m)
        self.assertEqual((bad, warn), ([], []))
        o = segs[1]['shots'][0]['over'][0]
        self.assertEqual((o['claim'], o['url'], o['mark'], o['by'], o['evidence']),
                         ('c3', 'https://www.health.gov.au/act', 'The new Act started on 1 November 2025', '澳洲卫生部', True))
        self.assertNotIn('url', m['segments'][1]['shots'][0]['over'][0])           # 不改读进来的 mine.json
        row = [r for _, r in rc.plan_layers(segs) if r['id'] == 's02-1a'][0]
        self.assertIn('角落标出处：澳洲卫生部', row['how'])
        found = rc.claim_report(rc.read_claims(m)[0], segs)[0]
        self.assertEqual([(c['id'], c['seg'], c['self'], c['used']) for c in found['claims']],
                         [('c1', 's01', True, []), ('c2', 's02', True, []), ('c3', 's02', False, ['s02-1a'])])
        self.assertEqual(found['unsourced'], [])

    def test_ai_pictures_cannot_carry_a_source(self):
        m = mine()
        m['claims'].append({'id': 'c3', 'say': '第一年亏了三万', 'by': '统计局', 'url': 'https://abs.gov.au/x', 'quote': '一句原文', 'checked': '2026-11-24'})
        m['segments'][1]['shots'][0]['over'][0]['claim'] = 'c3'                    # ai-image 挂出处
        m['segments'][1]['shots'].append({'base': 'ai', 'what': '老人在窗边', 'source': 'ai-image', 'dur_s': 3,
                                          'over': [{'kind': 'text', 'what': '数字：21.9 万；角落小字：数据来源 myagedcare.gov.au'}]})
        bad = '\n'.join(rc.check_mine(self.bp, m)[0])
        self.assertIn('s02-1a 挂了出处 c3，可它是 AI 示意图', bad)
        self.assertIn('s02-2a 把数据来源标在 AI 示意图上', bad)
        m['segments'][1]['shots'][0]['over'][0].pop('claim')
        m['segments'][1]['shots'][1] = {'base': 'chart', 'what': '8 根柱子', 'dur_s': 3, 'claim': 'c3'}   # 图表挂出处可以
        bad, _, segs = rc.check_mine(self.bp, m)
        self.assertEqual(bad, []); self.assertEqual(segs[1]['shots'][1]['claim'], 'c3')
        self.assertIn('c3', [c['id'] for c in rc.claim_report(rc.read_claims(m)[0], segs)[0]['claims'] if c['used'] == ['s02-2']])

    def test_pdf_pages_and_public_clips_say_exactly_what_to_cut(self):
        m = mine()
        m['segments'][1]['shots'][0]['over'] = [
            {'kind': 'image', 'what': '报告那一页', 'source': 'pdf', 'url': 'https://a.gov.au/r.pdf', 'mark': '一句原文在这'},
            {'kind': 'video', 'what': '部长讲话', 'source': 'clip', 'url': 'https://a.gov.au/v', 'dur_s': 8}]
        bad = '\n'.join(rc.check_mine(self.bp, m)[0])
        self.assertNotIn('s02-1a', bad)                                # 页码可以不写
        self.assertIn('s02-1b 要截取公开视频：写 license', bad); self.assertIn('8 秒，每段不超过 5 秒', bad)
        rows = {r['id']: r for _, r in rc.plan_layers(rc.check_mine(self.bp, m)[2])}
        self.assertIn('讲这件事的那一页截图', rows['s02-1a']['how'])
        m['segments'][1]['shots'][0]['over'][0]['page'] = 12
        m['segments'][1]['shots'][0]['over'][1].update(at='1:20-1:24', license='CC BY 4.0', dur_s=4)
        bad, warn, segs = rc.check_mine(self.bp, m)
        self.assertEqual(bad, []); self.assertIn('s02-1a 截取 PDF但没挂出处', '\n'.join(warn))
        rows = {r['id']: r for _, r in rc.plan_layers(segs)}
        self.assertIn('第 12 页截图', rows['s02-1a']['how']); self.assertIn('截取 1:20-1:24（CC BY 4.0）', rows['s02-1b']['how'])
        m['segments'][1]['shots'][0]['over'][0].pop('mark')            # 没写原句：拍摄单写“找到讲……的那一段”
        rows = {r['id']: r for _, r in rc.plan_layers(rc.check_mine(self.bp, m)[2])}
        self.assertIn('找到讲“报告那一页”的那一段', rows['s02-1a']['how'])

    def test_missing_pieces_are_listed(self):
        m = mine(voice={'mode': 'robot'})
        m['segments'][0]['shots'][0].pop('how')
        m['segments'].pop()
        bad = '\n'.join(rc.check_mine(self.bp, m)[0])
        self.assertIn('voice.mode', bad); self.assertIn('s01-1 要实拍：写 how', bad); self.assertIn('蓝图的 s02（主体）在 mine.json 里没有', bad)
        m = mine()
        m['segments'][1] = {'id': 's02', 'drop': True}
        self.assertIn('s02 标了 drop，要写 why', '\n'.join(rc.check_mine(self.bp, m)[0]))
        m['segments'][1]['why'] = '本人没有这段经历'
        bad, warn, segs = rc.check_mine(self.bp, m)
        self.assertEqual((bad, [s['id'] for s in segs]), ([], ['s01']))
        self.assertIn('c2 的 say 在台词里找不到，不进出处清单', warn[-1])         # 那一段拿掉了：出处跟着不算

    def test_too_many_words_or_seconds_only_warn(self):
        m = mine()
        m['segments'][0]['script'] = '字' * 40
        m['segments'][0]['shots'][0]['dur_s'] = 20
        bad, warn, _ = rc.check_mine(self.bp, m)
        self.assertEqual(bad, [])
        self.assertIn('台词 40 字', warn[0]); self.assertIn('镜头加起来 20.0 秒', warn[1])

    def test_without_a_reference_skeleton_each_segment_names_itself(self):
        bp = rc.make_blueprint(page_data(), SCAN, {'structure': {'pick': '不要', 'change': ''}}, '', 60)
        m = mine()
        self.assertIn('s01 要有 name 和 target_s', '\n'.join(rc.check_mine(bp, m)[0]))
        m['segments'][0].update(name='开头', target_s=6); m['segments'][1].update(name='正文', target_s=54)
        self.assertEqual(rc.check_mine(bp, m)[0], [])


REF01 = Path(r'D:\VV的AIGC\教材测试\refcheck\ref01\蓝图.json')     # 真实回归用例：拆解选了画中画，镜头表却按全屏图排


def pip_data():
    """画中画要下半屏叠素材、口播一直在的参考片。"""
    data = page_data(overs={'video': {'pct': 50.0, 'n': 8}, 'text': {'pct': 10.0, 'n': 3}})
    data['cards']['pip']['rule'] = '素材放下半屏约 45%，上沿羽化，人脸永远不被挡'
    data['cards']['mix']['rule'] = '口播一直在；说到具体的人地物就在下半屏叠一条画面'
    data['type_totals'] = {'talk': {'pct': 95.0}, 'empty': {'pct': 5.0}}
    return data


def pip_mine(boxes=1):
    """前 6 秒出镜，后面全屏 AI 图配画外音：只有 boxes 个镜头带下半屏叠加。"""
    talk = {'base': 'talk', 'what': '我对着镜头说', 'how': '中景，平拍', 'dur_s': 6, 'source': 'shoot',
            'over': [{'kind': 'image', 'box': '下半屏约 45%', 'what': '门口的台阶', 'source': 'ai-image', 'dur_s': 3}] * boxes}
    ai = [{'base': 'ai', 'what': f'第 {i} 张示意图', 'dur_s': 9, 'source': 'ai-image', 'over': [{'kind': 'text', 'what': '大字'}]} for i in range(6)]
    return mine(segments=[{'id': 's01', 'script': '开了八年店，我到今天还是不敢看店里的差评。', 'shots': [talk]},
                          {'id': 's02', 'script': '第一年亏了三万。' * 20, 'shots': ai}])


class PickCheckTests(unittest.TestCase):
    FORM = {'form': {'pick': '改', 'change': '前 10 秒出镜口播，后半段全屏 AI 图片配画外音'}}

    def test_picks_that_contradict_each_other_must_be_settled_by_the_person(self):
        bp = rc.make_blueprint(pip_data(), SCAN, self.FORM, '', 60)
        self.assertEqual([c['id'] for c in bp['conflicts']], ['form-pip'])
        c = bp['conflicts'][0]
        self.assertEqual((c['between'], c['chosen']), (['form', 'pip', 'mix'], None))
        self.assertIn('取舍冲突（要本人二选一）', rc.brief_text(bp))
        segs = rc.check_mine(bp, pip_mine())[2]
        bad = '\n'.join(rc.check_picks(bp, segs, pip_mine())[0])
        self.assertIn('取舍冲突还没定：form-pip', bad); self.assertIn('keep-pip', bad)
        # 网页复制回来的那段话带“冲突｜…”行，或者 --resolve
        res = rc.parse_resolves('改｜表现形式｜…\n冲突｜form-pip｜keep-pip\n其余照用')
        self.assertEqual(res, {'form-pip': 'keep-pip'})
        self.assertEqual(rc.parse_resolves(None, ['form-pip=keep-form']), {'form-pip': 'keep-form'})
        again = rc.make_blueprint(pip_data(), SCAN, self.FORM, '', 60, old=bp, resolves=res)
        self.assertEqual(again['conflicts'][0]['chosen'], 'keep-pip')
        self.assertIn('让位给画中画', again['picks']['form']['resolved'])
        self.assertIn('取舍冲突已定', rc.brief_text(again))
        third = rc.make_blueprint(pip_data(), SCAN, self.FORM, '', 60, old=again)       # 再跑 pick 不丢已经定的
        self.assertEqual(third['conflicts'][0]['chosen'], 'keep-pip')
        self.assertNotIn('取舍冲突', '\n'.join(rc.check_picks(third, segs, pip_mine())[0]))
        with self.assertRaises(SystemExit):
            rc.make_blueprint(pip_data(), SCAN, self.FORM, '', 60, resolves={'form-pip': '随便'})
        quiet = rc.make_blueprint(pip_data(), SCAN, {}, '', 60)                          # 表现形式照用参考片：不冲突
        self.assertEqual(quiet['conflicts'], [])
        no_frame = rc.make_blueprint(pip_data(), SCAN, {'position': {'pick': '不要', 'change': ''}}, '', 60)
        self.assertEqual([c['id'] for c in no_frame['conflicts']], ['position-pip'])

    def test_every_kept_pick_says_where_it_lands_and_a_pick_with_no_shot_is_an_error(self):
        bp = rc.make_blueprint(pip_data(), SCAN, {}, '', 60)
        m = pip_mine(boxes=0)
        segs = rc.check_mine(bp, m)[2]
        bad, _, report = rc.check_picks(bp, segs, m)
        self.assertEqual(report['picks']['pip']['status'], 'unrealized')
        self.assertIn('画中画与版式（照用）没有落到任何镜头上', '\n'.join(bad))
        self.assertEqual(report['picks']['position']['applied_to'], ['s01-1'])
        self.assertEqual(report['picks']['subtitle']['applied_to'], 'global')
        m['applied'] = {'pip': 'global'}                                   # 本人确认是全片规则：手写落点
        self.assertEqual(rc.check_picks(bp, segs, m)[0], [])
        m['applied'] = {'pip': ['s09-1']}
        self.assertIn('applied.pip', '\n'.join(rc.check_picks(bp, segs, m)[0]))

    def test_coverage_far_below_the_reference_is_reported(self):
        bp = rc.make_blueprint(pip_data(), SCAN, {}, '', 60)
        m = pip_mine(boxes=1)
        segs = rc.check_mine(bp, m)[2]
        bad, warn, report = rc.check_picks(bp, segs, m)
        self.assertEqual(bad, [])
        cover = {r['key']: r for r in report['coverage']}
        self.assertEqual((cover['broll']['mine'], cover['broll']['ref'], cover['broll']['far']), (5.0, 50.0, True))
        self.assertEqual((cover['talk']['mine'], cover['talk']['far']), (10.0, True))
        self.assertEqual(report['picks']['pip']['status'], 'thin')
        text = '\n'.join(warn)
        self.assertIn('画中画与版式（照用）没落实到位：只落到 s01-1a', text)
        self.assertIn('B-roll 叠加占全片：本片 5.0%，参考片 50.0%', text)
        bp['mine'] = {'segments': segs}
        rc.apply_report(bp, report)
        self.assertEqual((bp['picks']['pip']['applied_to'], bp['picks']['pip']['status']), (['s01-1a'], 'thin'))
        self.assertIn('## 取舍落实', rc.brief_text(bp)); self.assertIn('⚠ 差得多', rc.brief_text(bp))
        # 本人选了“后半段全屏图”：B-roll 按出镜的那部分折算，口播占比不再报
        form = rc.make_blueprint(pip_data(), SCAN, self.FORM, '', 60, resolves={'form-pip': 'keep-form'})
        cover = {r['key']: r for r in rc.coverage_rows(form, segs, form['conflicts'])}
        self.assertEqual((cover['broll']['ref'], cover['talk']['far']), (5.0, False))

    @unittest.skipUnless(REF01.exists(), '没有 ref01 回归用例')
    def test_ref01_regression_pip_was_picked_but_never_cut(self):
        bp = json.loads(REF01.read_text(encoding='utf-8'))
        bad, warn, report = rc.check_picks(bp, bp['mine']['segments'])
        self.assertIn('取舍冲突还没定：form-pip', '\n'.join(bad))                     # pip/mix 与 form 的冲突
        self.assertEqual(report['picks']['pip']['applied_to'], ['s04-1a'])            # 只有 s04-1a 一处带 box
        self.assertEqual(report['picks']['pip']['status'], 'thin')
        self.assertIn('画中画与版式（照用）没落实到位', '\n'.join(warn))
        cover = {r['key']: r for r in report['coverage']}
        self.assertEqual(cover['broll']['ref'], 57.0); self.assertLess(cover['broll']['mine'], 20); self.assertTrue(cover['broll']['far'])


class ServeTests(unittest.TestCase):
    def test_a_range_request_returns_just_that_part(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'clip.bin').write_bytes(bytes(range(256)) * 4)
            srv = rc.make_server(tmp, port=0)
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
    def test_scan_build_pick_plan_status_on_a_synthetic_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            clip = tmp / 'ref.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc=d=2:s=180x320:r=10',
                            '-f', 'lavfi', '-i', 'color=c=white:d=2:s=180x320:r=10', '-f', 'lavfi', '-i', 'color=c=black:d=2:s=180x320:r=10',
                            '-f', 'lavfi', '-i', 'sine=frequency=440:duration=6', '-filter_complex', '[0][1][2]concat=n=3:v=1:a=0[v]',
                            '-map', '[v]', '-map', '3:a', '-pix_fmt', 'yuv420p', '-shortest', str(clip)], check=True)
            out = tmp / 'refcheck' / 'r1'
            log = io.StringIO()
            run = lambda *argv: rc.main([*argv])
            with contextlib.redirect_stdout(log):
                run('scan', str(clip), '--dir', str(out))
            scan = json.loads((out / 'scan.json').read_text(encoding='utf-8'))
            self.assertAlmostEqual(scan['duration'], 6.0, delta=0.2)
            self.assertTrue(any(abs(c['t'] - 2.0) < 0.4 for c in scan['candidates']))
            self.assertTrue(any(abs(c['t'] - 4.0) < 0.4 for c in scan['candidates']))
            self.assertTrue((out / 'sheets' / 'hook.jpg').exists() and (out / 'proxy.mp4').exists())
            self.assertGreater(len(scan['audio']['env']), 50); self.assertGreater(max(scan['audio']['env']), -30)
            with self.assertRaises(SystemExit) as stop:       # 骨架没填完，build 拒绝并列出缺项
                run('build', '--dir', str(out))
            self.assertIn('还有', str(stop.exception))
            with self.assertRaises(SystemExit) as stop:       # 没出过网页就不能选取舍
                run('pick', '--dir', str(out), '--keep-all')
            self.assertIn('还没有出过网页', str(stop.exception))
            bd = breakdown()
            blank = {k: {'method': '', 'did': [], 'what': '', 'look': '', 'mine': '', 'stills': []} for k in bd['cards']}
            self.assertTrue(any(x.startswith('cards 缺') for x in rc.check(dict(bd, cards={}), scan['duration'])))   # 卡片全空也要报
            (out / 'breakdown.json').write_text(json.dumps(dict(bd, cards=blank, accuracy={}), ensure_ascii=False), encoding='utf-8')
            with contextlib.redirect_stdout(log):                 # 卡片和准确度还是 scan 写的空骨架，数字先量得出来
                run('numbers', '--dir', str(out))
            self.assertIn('节奏：3 个镜头，每分钟切 2', log.getvalue()); self.assertIn('叠加层占全片：', log.getvalue())
            self.assertIn('声音：粗量，没有听', log.getvalue()); self.assertIn('没有转录文件', log.getvalue())
            bd['cards']['position']['stills'] = [{'t': 1.0, 'cap': '机位', 'grid': True}, {'t': 1.0, 'cap': '字幕', 'crop': [0, 0.5, 1, 0.3]}]
            (out / 'breakdown.json').write_text(json.dumps(bd, ensure_ascii=False), encoding='utf-8')
            with contextlib.redirect_stdout(log):
                run('build', '--dir', str(out))
                run('strip', '--dir', str(out), '--at', '2.0')
                run('status', '--dir', str(out))
            data = rc.read_data(out)
            self.assertEqual([s['d'] for s in data['shots']], [2.0, 2.0, round(scan['duration'] - 4.0, 2)])
            self.assertEqual(data['stats']['cuts'], {'hard': 1, 'fade': 1})
            self.assertEqual([s['over'] for s in data['shots']], [['image'], ['pip'], []]); self.assertEqual(data['shots'][1]['box'], '右下小窗')
            self.assertEqual(list(data['stats']['sizes']), ['mid']); self.assertFalse(data['stats']['audio'].get('silent'))
            self.assertEqual(len(data['cards']['position']['stills']), 2)
            self.assertTrue(data['cards']['position']['stills'][1]['wide'])
            self.assertTrue(all((out / s['thumb']).exists() for s in data['shots']))
            page = (out / 'index.html').read_text(encoding='utf-8')
            self.assertIn('data.js', page); self.assertIn('plan.js', page)
            self.assertEqual((out / 'plan.js').read_text(encoding='utf-8').split(), 'window.PLAN = null; window.PICKED = null;'.split())
            self.assertTrue(list((out / 'sheets').glob('strip_*.jpg')))
            self.assertIn('r1：拆解中（还没选取舍）', log.getvalue())
            with self.assertRaises(SystemExit) as stop:       # 不传取舍不当成全部照用
                run('pick', '--dir', str(out))
            self.assertIn('没有收到取舍', str(stop.exception))
            with self.assertRaises(SystemExit):
                run('pick', '--dir', str(out), '--pick', 'hook=随便')
            with contextlib.redirect_stdout(log):
                run('pick', '--dir', str(out), '--from-text', '改｜钩子｜用提问开头\n不要｜风格、色调、字体\n其余照用', '--pick', '光线=不要',
                    '--about', '做家装设计，想引流', '--target', '60')
            bp = json.loads((out / '蓝图.json').read_text(encoding='utf-8'))
            self.assertEqual((bp['status'], bp['target_s'], sum(s['target_s'] for s in bp['segments'])), ('拆解中', 60, 60))
            self.assertEqual([bp['picks'][k]['pick'] for k in ('hook', 'style', 'light', 'form')], ['改', '不要', '不要', '照用'])
            brief = (out / '对标单.md').read_text(encoding='utf-8')
            self.assertIn('| 钩子 | 改 |', brief); self.assertIn('| 风格、色调、字体 | 不要 |', brief); self.assertIn('做家装设计，想引流', brief)
            with self.assertRaises(SystemExit) as stop:       # 没有本人的文案和镜头，不能交给剪辑
                run('status', '--dir', str(out), '--set', '待剪辑')
            self.assertIn('不能进“待剪辑”', str(stop.exception))
            with self.assertRaises(SystemExit) as stop:
                run('plan', '--dir', str(out))
            self.assertIn('mine.json', str(stop.exception))
            m = mine(voice={'mode': 'clone', 'note': '不想出镜'})
            m['segments'].append({'id': 's03', 'drop': True, 'why': '不放署名'})
            (out / 'mine.json').write_text(json.dumps(m, ensure_ascii=False), encoding='utf-8')
            with contextlib.redirect_stdout(log):
                run('plan', '--dir', str(out))
            with self.assertRaises(SystemExit) as stop:       # 素材文件夹是空的：先问学员，不直接交给剪辑
                run('status', '--dir', str(out), '--set', '待剪辑')
            self.assertIn('是空的', str(stop.exception))
            (out / '素材' / 'a.mp4').write_bytes(b'x')
            with contextlib.redirect_stdout(log):
                run('status', '--dir', str(out), '--set', '待剪辑')
                run('status', '--workspace', str(tmp), '--json')
                run('build', '--dir', str(out))                 # 重出网页不丢文案和拍摄单
            bp = json.loads((out / '蓝图.json').read_text(encoding='utf-8'))
            self.assertEqual((bp['status'], bp['voice']['mode'], bp['mine']['dropped']), ('待剪辑', 'clone', ['s03']))
            self.assertTrue(bp['footage'].endswith('素材')); self.assertEqual([s['say'] for s in bp['mine']['segments']], ['tts', 'tts'])
            self.assertEqual(bp['mine']['totals']['by_source'], {'shoot': 2, 'own': 0, 'ai-image': 1, 'ai-video': 0, 'web': 0, 'pdf': 0, 'clip': 0})
            self.assertTrue((out / '素材').is_dir())
            self.assertIn('## s01 钩子', (out / '口播文案.md').read_text(encoding='utf-8'))
            self.assertEqual((out / '配音稿.md').read_text(encoding='utf-8').count('## s0'), 2)
            shots = (out / '拍摄单.md').read_text(encoding='utf-8')
            self.assertIn('| s02-1a | 叠加 · B-roll 图片（上半屏） | 空着的店面 |', shots); self.assertIn('AI 生成图片 1 个', shots)
            self.assertIn('素材拍好了，按蓝图剪', shots)
            phone = (out / '拍摄单.html').read_text(encoding='utf-8')
            self.assertIn('data-id="s02-1a"', phone); self.assertIn('空着的店面', phone); self.assertNotIn('data-id="s02-1b"', phone)
            self.assertNotIn('src=', phone)                     # 不引用别的文件，单独发到手机上也能看
            cites = (out / '出处核对.md').read_text(encoding='utf-8')
            self.assertIn('## 本人自己说的', cites); self.assertIn('c1（s01）开了八年店', cites); self.assertNotIn('## 公开出处', cites)
            self.assertEqual((bp['mine']['totals']['claims'], bp['mine']['unsourced']), (0, []))
            self.assertIn('"status": "待剪辑"', (out / 'plan.js').read_text(encoding='utf-8'))
            self.assertIn('"hook": {"pick": "改", "change": "用提问开头"}', (out / 'plan.js').read_text(encoding='utf-8'))
            self.assertIn('"status": "待剪辑"', log.getvalue())
            with contextlib.redirect_stdout(log):               # 改取舍：进度回到拆解中，文案留着等重新核对
                run('pick', '--dir', str(out), '--keep-all')
            bp = json.loads((out / '蓝图.json').read_text(encoding='utf-8'))
            self.assertEqual((bp['status'], bp['picks']['hook']['pick'], bool(bp['mine'])), ('拆解中', '照用', True))
            self.assertIn('取舍变了', log.getvalue())


if __name__ == '__main__':
    unittest.main()
