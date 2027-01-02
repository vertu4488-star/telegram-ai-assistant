"""Network-free regression tests for the scheduled publisher."""
import datetime
import io
import json
import unittest
import traceback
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
        }, clear=False), patch.object(cron, "open_request", side_effect=fake_open), \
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

    def test_non_retryable_http_error_does_not_retry_or_expose_detail(self):
        for code in (301, 302, 307, 308, 400, 401, 403, 404, 429):
            with self.subTest(code=code):
                error = cron.urllib.error.HTTPError(
                    "https://example.invalid/secret-value", code,
                    "secret-value", {}, io.BytesIO(b"secret-value"))
                with self.assertRaisesRegex(RuntimeError, f"HTTP {code}") as caught:
                    self.run_cron([FakeResponse(), error])
                rendered = "".join(traceback.format_exception(caught.exception))
                self.assertNotIn("secret-value", rendered)

    def test_transient_http_error_reuses_slot(self):
        error = cron.urllib.error.HTTPError(
            "https://example.invalid", 503, "unavailable", {}, None)
        requests = self.run_cron([FakeResponse(), error, FakeResponse()])
        self.assertEqual(len(requests), 3)
        self.assertEqual(requests[1][0].data, requests[2][0].data)

    def test_rejects_unsafe_urls_before_any_network_request(self):
        for url in ("http://example.invalid/post", "https://user:pass@example.invalid/post",
                    "https://example.invalid/post?secret=value", "https://example.invalid/#value"):
            with self.subTest(url=url), patch.dict(cron.os.environ, {
                "PUBLISH_URL": url, "NEWS_PUBLISH_SECRET": "test-secret",
            }), patch.object(cron, "open_request") as network:
                with self.assertRaises(RuntimeError):
                    cron.main()
                network.assert_not_called()

    def test_redirect_handler_refuses_all_redirects(self):
        handler = cron.NoRedirect()
        req = cron.urllib.request.Request("https://example.invalid/post", data=b"{}",
            headers={"X-News-Publish-Secret": "test-secret"})
        for code in (301, 302, 303, 307, 308):
            self.assertIsNone(handler.redirect_request(req, None, code, "redirect", {},
                                                       "https://other.invalid/post"))

    def test_response_body_and_exception_details_are_not_logged(self):
        class SensitiveResponse(FakeResponse):
            def read(self):
                raise AssertionError("Response body must not be read into logs")
        self.run_cron([FakeResponse(), SensitiveResponse()])
        outcomes = [FakeResponse()] + [cron.urllib.error.URLError("test-secret")] * 3
        output = io.StringIO()
        with patch.dict(cron.os.environ, {
            "PUBLISH_URL": "https://example.invalid/post", "NEWS_PUBLISH_SECRET": "test-secret",
        }), patch.object(cron, "open_request", side_effect=outcomes), \
             patch.object(cron.time, "sleep"), redirect_stdout(output):
            try:
                cron.main()
            except RuntimeError as error:
                rendered = "".join(traceback.format_exception(error))
            else:
                self.fail("Expected exhausted retry error")
        self.assertNotIn("test-secret", output.getvalue() + rendered)


if __name__ == "__main__":
    unittest.main()

