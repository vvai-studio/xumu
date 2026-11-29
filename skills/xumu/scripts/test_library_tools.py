"""Behavioral tests of the technique-card library commands."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from library_tools import main


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='xumu-library-test-')
        self.addCleanup(self.temp.cleanup)
        self.library = Path(self.temp.name)

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(['--library', str(self.library), *args])
        return code, json.loads(out.getvalue())

    def fill(self, path, triggers='[前后对比, 步骤流程]', tags='[擦除, 弹簧]'):
        text = path.read_text(encoding='utf-8')
        text = text.replace('triggers: []', f'triggers: {triggers}')
        text = text.replace('tags: []', f'tags: {tags}')
        text = text.replace('sources: []', 'sources: [https://example.com/case]')
        path.write_text(text, encoding='utf-8')

    def new_card(self, name='前后对比擦除', kind='motion'):
        code, result = self.run_cli('new', '--name', name, '--kind', kind)
        self.assertEqual(code, 0)
        return result['id'], Path(result['path'])

    def test_new_allocates_sequential_ids_in_inbox(self):
        first, path = self.new_card()
        second, _ = self.new_card('金句大字')
        self.assertEqual((first, second), ('L0001', 'L0002'))
        self.assertEqual(path.parent.name, 'inbox')

    def test_unknown_kind_rejected(self):
        code, result = self.run_cli('new', '--name', 'x', '--kind', 'magic')
        self.assertEqual(code, 1)

    def test_confirm_requires_triggers_and_sources(self):
        card_id, _ = self.new_card()
        code, result = self.run_cli('confirm', card_id)
        self.assertEqual(code, 1)
        self.assertTrue(any('triggers' in e for e in result['errors']))

    def test_confirm_moves_card_and_sets_status(self):
        card_id, path = self.new_card()
        self.fill(path)
        code, result = self.run_cli('confirm', card_id)
        self.assertEqual(code, 0)
        target = Path(result['path'])
        self.assertEqual(target.parent.name, 'cards')
        self.assertFalse(path.exists())
        self.assertIn('status: confirmed', target.read_text(encoding='utf-8'))
        self.assertEqual(self.run_cli('check')[0], 0)

    def test_search_ignores_inbox_by_default_and_ranks_triggers(self):
        draft_id, draft = self.new_card()
        self.fill(draft)
        kept_id, kept = self.new_card('数据跳变')
        self.fill(kept, triggers='[数据跳变]', tags='[前后对比]')
        self.run_cli('confirm', kept_id)
        _, result = self.run_cli('search', '前后对比')
        self.assertEqual([r['id'] for r in result['results']], [kept_id])
        _, result = self.run_cli('search', '前后对比', '--include-inbox')
        self.assertEqual(result['results'][0]['id'], draft_id)

    def test_check_flags_status_mismatch(self):
        card_id, path = self.new_card()
        self.fill(path)
        text = path.read_text(encoding='utf-8').replace('status: draft', 'status: confirmed')
        path.write_text(text, encoding='utf-8')
        code, result = self.run_cli('check')
        self.assertEqual(code, 1)
        self.assertTrue(any('status must be draft' in e for e in result['errors']))

    def test_check_resolves_assets_media_against_skill(self):
        card_id, path = self.new_card()
        self.fill(path)
        text = path.read_text(encoding='utf-8')
        path.write_text(text.replace('media: []', 'media: [assets/learning/__missing__.jpg]'), encoding='utf-8')
        code, result = self.run_cli('check')
        self.assertEqual(code, 1)
        self.assertTrue(any('assets/learning/__missing__.jpg' in e for e in result['errors']))
        path.write_text(text.replace('media: []', 'media: [assets/gallery/whiteboard-world.jpg]'), encoding='utf-8')
        code, result = self.run_cli('check')
        self.assertEqual(code, 0, result)


class StyleCardsTests(unittest.TestCase):
    setUp, run_cli, fill, new_card = LibraryTests.setUp, LibraryTests.run_cli, LibraryTests.fill, LibraryTests.new_card

    def card(self, name, kind='motion', style='demo', confirm=True):
        card_id, path = self.new_card(name, kind)
        self.fill(path)
        text = path.read_text(encoding='utf-8')
        path.write_text(text.replace('style:\n', f'style: {style}\n'), encoding='utf-8')
        if confirm:
            self.assertEqual(self.run_cli('confirm', card_id)[0], 0)
        return card_id

    def style(self, segments, learned=None, key='demo'):
        folder = self.library / 'styles' / key
        folder.mkdir(parents=True, exist_ok=True)
        data = {'key': key, 'name': '示例风格', 'content': {'segments': segments}}
        if learned is not None:
            data['learned'] = learned
        (folder / 'style.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return folder

    def test_workflow_first_then_segment_order_with_roles(self):
        hook = self.card('钩子')
        body = self.card('拆原因')
        flow = self.card('做一期', kind='workflow')
        other = self.card('别的风格借来的', style='other')
        self.card('无关', style='other')
        self.style([{'role': '钩子', 'cards': [body, hook]},
                    {'role': '收束', 'cards': [hook, other, 'L0999']}])
        code, result = self.run_cli('style-cards', 'demo')
        self.assertEqual(code, 0, result)
        self.assertEqual([c['id'] for c in result['cards']], [flow, body, hook, other])
        by_id = {c['id']: c for c in result['cards']}
        self.assertEqual(by_id[hook]['segments'], ['钩子', '收束'])
        self.assertEqual(by_id[other]['linked_by'], ['segments'])
        self.assertEqual(by_id[flow]['linked_by'], ['style'])
        self.assertEqual(result['workflow'], [flow])
        self.assertEqual(result['missing'], ['L0999'])
        self.assertFalse(result['drafts_included'])

    def test_inbox_cards_only_when_style_has_no_confirmed_card(self):
        draft = self.card('新学的', confirm=False)
        _, result = self.run_cli('style-cards', 'demo')
        self.assertEqual([c['id'] for c in result['cards']], [draft])
        self.assertTrue(result['cards'][0]['draft'])
        self.assertTrue(result['drafts_included'])
        kept = self.card('已确认的')
        _, result = self.run_cli('style-cards', 'demo')
        self.assertEqual([c['id'] for c in result['cards']], [kept])
        self.assertEqual(result['skipped_inbox'], [draft])
        _, result = self.run_cli('style-cards', 'demo', '--include-inbox')
        self.assertEqual(sorted(c['id'] for c in result['cards']), sorted([draft, kept]))

    def test_breakdown_pointer_resolves_against_media_root(self):
        self.card('钩子')
        media = self.library / 'media'
        with mock.patch.dict(os.environ, {'XUMU_LIBRARY_MEDIA': str(media)}):
            self.style([], learned={'breakdown': 'styles/demo/refs/1/拆解.md'})
            _, result = self.run_cli('style-cards', 'demo')
            self.assertFalse(result['breakdown']['exists'])
            self.assertEqual(Path(result['breakdown']['path']), media / 'styles/demo/refs/1/拆解.md')
            target = media / 'styles' / 'demo' / 'refs' / '1' / '拆解.md'
            target.parent.mkdir(parents=True)
            target.write_text('# 拆解', encoding='utf-8')
            _, result = self.run_cli('style-cards', 'demo')
            self.assertTrue(result['breakdown']['exists'])
        self.style([])
        _, result = self.run_cli('style-cards', 'demo')
        self.assertIsNone(result['breakdown'])

    def test_unknown_style_fails(self):
        code, result = self.run_cli('style-cards', 'nosuch')
        self.assertEqual(code, 1)
        self.assertIn('nosuch', result['errors'][0])


if __name__ == '__main__':
    unittest.main()
