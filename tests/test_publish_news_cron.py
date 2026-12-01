"""Network-free regression tests for the scheduled publisher."""
import datetime
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from scripts import publish_news_cron as cron


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return b'{"status":"published"}'


class NewsCronTests(unittest.TestCase):
    def run_cron(self, outcomes):
        requests = []
        outcomes = iter(outcomes)

        def fake_open(req, timeout):
            requests.append((req, timeout))
            outcome = next(outcomes)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        with patch.dict(cron.os.environ, {
            "PUBLISH_URL": "https://example.invalid/news/publish-next",
            "NEWS_PUBLISH_SECRET": "fake-secret-for-test",
        }, clear=False), patch.object(cron.urllib.request, "urlopen", side_effect=fake_open), \
             patch.object(cron.time, "sleep"), redirect_stdout(io.StringIO()):
            cron.main()
        return requests

    def test_preflight_has_no_secret_and_runs_before_post(self):
        requests = self.run_cron([FakeResponse(), FakeResponse()])
        self.assertEqual(len(requests), 2)
        health, publish = requests
        self.assertEqual(health[0].full_url, "https://example.invalid/health")
        self.assertEqual(health[0].get_method(), "GET")
        self.assertNotIn("fake-secret-for-test", str(health[0].header_items()))
        self.assertIsNone(health[0].data)
        self.assertEqual(health[1], 60)
        self.assertEqual(publish[0].get_method(), "POST")
        self.assertEqual(publish[0].full_url, "https://example.invalid/news/publish-next")
        self.assertEqual(publish[0].get_header("X-news-publish-secret"), "fake-secret-for-test")
        self.assertRegex(json.loads(publish[0].data)["slot_key"], r"^\d{4}-\d{2}-\d{2}-\d{2}$")
        self.assertEqual(publish[1], 180)

    def test_preflight_timeout_does_not_skip_publication(self):
        requests = self.run_cron([TimeoutError(), TimeoutError(), FakeResponse()])
        self.assertEqual([r.get_method() for r, _ in requests], ["GET", "GET", "POST"])

    def test_post_retry_keeps_slot_key(self):
        requests = self.run_cron([FakeResponse(), TimeoutError(), FakeResponse()])
        self.assertEqual([r.get_method() for r, _ in requests], ["GET", "POST", "POST"])
        self.assertEqual(requests[1][0].data, requests[2][0].data)

    def test_exhausted_post_attempts_report_failure(self):
        with self.assertRaisesRegex(RuntimeError, "News publishing failed after 3 attempts"):
            self.run_cron([FakeResponse(), TimeoutError(), TimeoutError(), TimeoutError()])


if __name__ == "__main__":
    unittest.main()
