import unittest
from unittest.mock import patch

from benchmarks import letter_quality as bench


class LetterQualityTests(unittest.TestCase):
    def test_accounting_excludes_skipped_requests_and_never_guesses(self):
        cases = [{"id": x, "title": x, "description": "Python"} for x in ("keep", "skip")]
        with patch.object(bench.providers, "complete_prompt", side_effect=[
                ("Thank you.", 12), ("[Your Name]", 50)]) as call:
            result = bench.evaluate(cases, {"keep"}, "infercom")
            self.assertEqual(call.call_count, 2)
            self.assertEqual(result["measured_total"], 62)
            self.assertEqual(result["retained_total"], 12)
            self.assertTrue(result["results"][1]["placeholder"])
            self.assertNotIn("[Your Name]", str(result))
        with patch.object(bench.providers, "complete_prompt", return_value=("Ok", None)):
            self.assertIsNone(bench.evaluate(cases, set(), "infercom")["measured_total"])

    def test_hard_limit_and_fixed_profile(self):
        cases = [dict(id=str(n), title="job", description="role") for n in range(12)]
        with patch.object(bench.providers, "complete_prompt", return_value=("Ok", 10)) as call:
            result = bench.evaluate(cases, set(), "infercom")
            self.assertEqual(call.call_count, 10)
            self.assertFalse(result["complete"])
            self.assertIsNone(result["retained_total"])
            self.assertIn(bench.PROFILE["profile"], call.call_args.args[0])
            self.assertFalse(call.call_args.args[1]["fallback"])
