import json
import tempfile
import unittest
from pathlib import Path

from job_studio.desktop_service import read_language, save_language


class LanguageTests(unittest.TestCase):
    def test_preference_survives_new_session_without_touching_drafts(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            view = root / "desktop-view.json"
            view.write_text('{"edit":"fixture"}')
            self.assertIsNone(read_language(root))
            for language in ("en", "ru"):
                save_language(root, language)
                self.assertEqual(read_language(Path(folder)), language)
            for invalid in ("de", 1, None, {}, ["en"]):
                with self.assertRaises(ValueError):
                    save_language(root, invalid)
            self.assertEqual(read_language(root), "ru")
            self.assertEqual(json.loads(view.read_text()), {"edit": "fixture"})
            (root / "language.json").write_text("{")
            self.assertIsNone(read_language(root))

    def test_english_catalog_covers_static_labels(self):
        import re
        src = Path(__file__).resolve().parents[1] / "frontend/src"
        catalog = json.loads((src / "en.json").read_text("utf8"))
        for path in src.glob("*.js*"):
            if path.suffix not in {".js", ".jsx"}:
                continue
            for literal in re.findall(r'\btr\(("(?:[^"\\]|\\.)*")\)', path.read_text("utf8")):
                key = json.loads(literal)
                self.assertTrue(catalog.get(key), (path.name, key))
                self.assertNotRegex(catalog[key], "[а-яА-ЯёЁ]")
