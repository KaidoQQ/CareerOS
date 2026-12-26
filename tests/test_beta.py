import unittest

from job_studio import beta


class BetaTests(unittest.TestCase):
    def test_only_fixed_categories(self):
        answers = iter("01230123")
        report = beta.feedback("0.1.0", lambda _: next(answers))
        self.assertEqual(set(report), {"format", "version", "checks"})
        self.assertEqual(tuple(report["checks"]), beta.STEPS)
        self.assertEqual(set(report["checks"].values()), set(beta.ANSWERS.values()))

    def test_rejects_free_text(self):
        for value in ("bad@example.org", "4", "", "1 extra"):
            with self.assertRaises(ValueError) as error:
                beta.feedback("0.1.0", lambda _: value)
            if value:
                self.assertNotIn(value, str(error.exception))
