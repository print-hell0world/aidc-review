from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from aidc_review.routes import glm_providers, normalize_endpoint, parse_model_json, redact_credentials


class RouteTests(unittest.TestCase):
    def test_provider_pool_stays_in_environment_and_is_redacted(self):
        payload = '[{"name":"glm-first","api_key":"secret-one","base_url":"https://example.test/v1"},{"name":"glm-second","api_key":"secret-two","base_url":"https://backup.test/chat/completions"}]'
        with patch.dict(os.environ, {"GLM_CREDENTIALS_JSON": payload}, clear=False):
            providers = glm_providers()
            self.assertEqual(providers[0]["name"], "glm-first")
            self.assertEqual(providers[0]["endpoint"], "https://example.test/v1/chat/completions")
            self.assertEqual(providers[1]["endpoint"], "https://backup.test/chat/completions")
            self.assertEqual(redact_credentials("secret-one and secret-two", providers), "[redacted] and [redacted]")

    def test_model_json_accepts_fenced_json(self):
        result = parse_model_json('```json\n{"observations":[]}\n```')
        self.assertEqual(result, {"observations": []})

    def test_endpoint_normalization(self):
        self.assertEqual(normalize_endpoint("https://example.test/v1/"), "https://example.test/v1/chat/completions")
        self.assertEqual(normalize_endpoint("https://open.bigmodel.cn/v1"), "https://open.bigmodel.cn/api/paas/v4/chat/completions")


if __name__ == "__main__":
    unittest.main()
