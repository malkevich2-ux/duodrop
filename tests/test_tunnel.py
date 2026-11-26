"""Тесты разбора сообщений туннеля.

Запуск из корня проекта:
    py -m unittest discover -s tests -t . -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tunnel


class TestIsErrorLine(unittest.TestCase):
    """Настоящие ошибки отличаются от безобидных предупреждений."""

    def test_error_level_is_error(self):
        self.assertTrue(tunnel.is_error_line(
            "2026-11-25T16:18:45Z ERR error=\"failed to serve tunnel connection\""))
        self.assertTrue(tunnel.is_error_line(
            "2026-11-25T16:18:45Z level=error something went wrong"))

    def test_quic_precheck_is_not_error(self):
        # UDP/QUIC у нас закрыт, поэтому cloudflared пишет об этом
        # предупреждением — туннель при этом работает по HTTP/2.
        self.assertFalse(tunnel.is_error_line(
            '2026-11-25T16:18:45Z INF precheck component="UDP Connectivity" '
            'details="QUIC connection failed" status=fail'))
        self.assertFalse(tunnel.is_error_line(
            "2026-11-25T16:18:45Z WRN Failed to dial to origin: connection refused"))

    def test_normal_messages_are_not_errors(self):
        for line in (
            "2026-11-25T16:18:45Z INF Registered tunnel connection connIndex=0",
            "2026-11-25T16:18:45Z INF Your quick Tunnel has been created!",
            "2026-11-25T16:18:45Z INF Cannot determine default configuration path.",
            "",
            "   ",
        ):
            self.assertFalse(tunnel.is_error_line(line), line)

    def test_fatal_phrases(self):
        self.assertTrue(tunnel.is_error_line("tunnel registration failed: timeout"))
        self.assertTrue(tunnel.is_error_line("failed to start the tunnel"))
        self.assertTrue(tunnel.is_error_line("fatal: cannot create tunnel"))


class TestPublicUrl(unittest.TestCase):
    """Ссылка с токеном и языком."""

    def test_link_has_token_and_language(self):
        link = tunnel.public_url("https://example.trycloudflare.com", "ABC123", "ru")
        self.assertEqual(link, "https://example.trycloudflare.com?t=ABC123&lang=ru")

    def test_link_without_language(self):
        link = tunnel.public_url("https://example.trycloudflare.com", "ABC123")
        self.assertEqual(link, "https://example.trycloudflare.com?t=ABC123")

    def test_empty_url(self):
        self.assertEqual(tunnel.public_url("", "ABC123", "ru"), "")


if __name__ == "__main__":
    unittest.main()
