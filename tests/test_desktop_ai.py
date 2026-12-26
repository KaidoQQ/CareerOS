"""Synthetic provider contracts. No real credentials, SDK requests or outbound traffic."""
import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from job_studio import network, providers


class DesktopAI(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(network, "_paused", {}))
        self.transport = self.enterContext(patch.object(providers, "urlopen"))

    def generate(self, fallback=False):
        return providers.complete_prompt(
            "Draft a letter for a fictional Python trainee.",
            {"provider": "infercom", "fallback": fallback},
            get_key=lambda _: "fixture-only", model_name=lambda _: "fixture-model",
            with_usage=True,
        )

    def test_quota_cooldown_and_recovery(self):
        self.transport.side_effect = HTTPError("https://example.invalid", 429, "fixture-only",
                                              {"Retry-After": "120"}, None)
        with patch.object(network.time, "monotonic", return_value=100) as clock:
            with self.assertRaisesRegex(RuntimeError, "^infercom: 429$"):
                self.generate()
            clock.return_value = 219
            with self.assertRaisesRegex(RuntimeError, "cooling down"):
                self.generate()
            self.transport.assert_called_once()
            clock.return_value = 221
            self.transport.side_effect = None
            self.transport.return_value = io.BytesIO(
                b'{"choices":[{"message":{"content":"Test draft"}}],"usage":{"total_tokens":47}}')
            self.assertEqual(self.generate(), ("Test draft", 47))

    def test_offline_fallback_only_when_enabled(self):
        self.transport.side_effect = TimeoutError("fixture-only")
        with patch("google.genai.Client") as sdk:
            with self.assertRaisesRegex(RuntimeError, "^infercom: TimeoutError$"):
                self.generate()
            sdk.assert_not_called()
            generate = sdk.return_value.__enter__.return_value.models.generate_content
            generate.return_value.text = "Fallback draft"
            generate.return_value.usage_metadata = None
            self.assertEqual(self.generate(fallback=True), ("Fallback draft", None))
            self.transport.assert_called_once()
            generate.assert_called_once()
