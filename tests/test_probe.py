"""Exercise the production response classifier without opening a network socket."""
from unittest import TestCase
from unittest.mock import patch

import httpx
from tests.support import TARGETS, monitor


class Probes(TestCase):
    def probe(self, response):
        with patch.object(monitor.httpx, "Client") as client:
            get = client.return_value.__enter__.return_value.get
            if isinstance(response, Exception):
                get.side_effect = response
            else:
                get.return_value = response
            result = monitor.probe(TARGETS["demo"])
            get.assert_called_once_with(TARGETS["demo"].url)
            return result

    def test_expected_json_is_up(self):
        status, code, ms = self.probe(httpx.Response(200, json=TARGETS["demo"].expected))
        self.assertEqual((status, code), ("UP", 200))
        self.assertGreaterEqual(ms, 0)

    def test_invalid_or_unexpected_json_is_unhealthy(self):
        for response in (httpx.Response(200, text="not json"),
                         httpx.Response(200, json=["ok"]),
                         httpx.Response(200, json={"status": "ok", "service": "other"})):
            with self.subTest(body=response.text):
                self.assertEqual(self.probe(response)[:2], ("UNHEALTHY", 200))

    def test_http_error_cannot_pass_with_good_body(self):
        response = httpx.Response(503, json=TARGETS["demo"].expected)
        self.assertEqual(self.probe(response)[:2], ("UNHEALTHY", 503))

    def test_timeout_and_connection_failure_are_distinct(self):
        self.assertEqual(self.probe(httpx.ReadTimeout("timed out")), ("TIMEOUT", None, None))
        self.assertEqual(self.probe(httpx.ConnectError("offline")), ("DOWN", None, None))
