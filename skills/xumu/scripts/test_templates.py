"""Every packaged style template is usable and safe to ship: a how-to doc, a runnable entry, no media, no personal data."""
from pathlib import Path
import re
import unittest

SKILL = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL / 'assets' / 'templates'
MEDIA = {'.mp4', '.mov', '.webm', '.mkv', '.png', '.jpg', '.jpeg', '.webp', '.gif', '.wav', '.mp3', '.m4a', '.aac',
         '.ttf', '.otf', '.woff', '.woff2'}
PRIVATE = re.compile(r'[A-Za-z]:[\/](?:Users|skills|VVAI)|/Users/|Cecil|@gmail\.com|sk-[A-Za-z0-9]{16,}')
MAX_BYTES = 400 * 1024


def template_files(folder):
    for path in folder.rglob('*'):
        if path.is_file() and '__pycache__' not in path.parts and 'node_modules' not in path.parts:
            yield path


class TemplateTests(unittest.TestCase):
    def test_templates_have_a_doc_an_entry_and_nothing_private(self):
        folders = [p for p in TEMPLATES.iterdir() if p.is_dir()] if TEMPLATES.is_dir() else []
        self.assertTrue(folders)
        for folder in folders:
            with self.subTest(template=folder.name):
                files = list(template_files(folder))
                names = {p.name for p in files}
                doc = (folder / 'README.md').is_file() or (SKILL / 'references' / f'{folder.name}.md').is_file()
                self.assertTrue(doc, 'needs README.md or references/<key>.md')
                self.assertTrue(names & {'index.html', 'template.html', 'render.py', 'example_build.py'},
                                'needs a page or build entry')
                if (folder / 'example' / 'content.json').is_file() or (folder / 'main.js').is_file():
                    self.assertIn('README.md', names)
                    self.assertTrue((folder / 'example' / 'content.json').is_file(), 'needs example/content.json')
                media = [p.name for p in files if p.suffix.lower() in MEDIA]
                self.assertEqual(media, [], 'templates carry no media; the example generates placeholders')
                self.assertLessEqual(sum(p.stat().st_size for p in files), MAX_BYTES)
                for path in files:
                    if path.suffix.lower() in ('.js', '.mjs', '.html', '.json', '.md', '.py', '.css', '.txt'):
                        hit = PRIVATE.search(path.read_text(encoding='utf-8', errors='replace'))
                        self.assertIsNone(hit, f'{path.relative_to(folder)}: {hit and hit.group(0)}')


if __name__ == '__main__':
    unittest.main()
