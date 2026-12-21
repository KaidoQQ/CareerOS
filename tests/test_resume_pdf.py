import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import core, filter_review, resume, resume_pdf


class PDFTests(unittest.TestCase):
    def setUp(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(core, "DATA", data))
        filter_review.state()
        core.put(dict(title="Developer", company="Example", url="https://justjoin.it/job-offer/test",
                      description="Python", source="Local", location="Kraków"))
        with core.connect() as db:
            self.key = db.execute("SELECT id FROM jobs").fetchone()[0]

    def test_requires_saved_job_revision(self):
        resume.save(1, "", "Base", 0)
        for version in (0, 1, None):
            with self.assertRaises(ValueError):
                resume_pdf.export(1, self.key, version)
        resume.save(1, self.key, "Tailored", 0)
        resume.save(1, self.key, "Updated", 1)
        with patch.object(resume_pdf, "render", return_value=b"%PDF") as render:
            for version in (1, True, 3):
                with self.assertRaises(ValueError):
                    resume_pdf.export(1, self.key, version)
            result = resume_pdf.export(1, self.key, 2)
            render.assert_called_once_with("Updated")
            self.assertEqual(base64.b64decode(result["base64"]), b"%PDF")
            self.assertTrue(result["filename"].endswith("-v2.pdf"))
        self.assertEqual(resume.read(1)["text"], "Base")

    def test_untrusted_markup_is_text(self):
        doc = resume_pdf.document("Кандидат\nSKILLS\n<img src='https://invalid'>")
        self.assertNotIn("<img", doc)
        self.assertIn("&lt;img", doc)
        self.assertIn("<h2>SKILLS</h2>", doc)

    def test_desktop_prints_offline_with_system_browser(self):
        import os
        from unittest.mock import MagicMock
        browser = MagicMock()
        browser.new_page.return_value.pdf.return_value = b"%PDF"
        with patch.dict(os.environ, JOB_STUDIO_DESKTOP="1"), patch.object(resume_pdf, "sync_playwright") as pw:
            launch = pw.return_value.__enter__.return_value.chromium.launch
            launch.side_effect = [resume_pdf.Error("missing chromium"), browser]
            self.assertEqual(resume_pdf.render("Synthetic"), b"%PDF")
            self.assertEqual([x.kwargs["channel"] for x in launch.call_args_list], ["chromium", "msedge"])
            browser.new_page.assert_called_once_with(offline=True, java_script_enabled=False)
            browser.close.assert_called_once()
