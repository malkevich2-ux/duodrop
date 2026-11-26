"""Тесты переводов: полнота словарей, страница телефона, язык по ссылке.

Запуск из корня проекта:
    py -m unittest discover -s tests -t . -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import urllib.error
import urllib.request
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import i18n
import config
import netguard
import server
import storage
import tunnel
import webui


class TestDictionaries(unittest.TestCase):
    """Словари переводов."""

    def test_all_languages_present(self):
        self.assertEqual(set(i18n.LANGUAGES), {"ru", "en", "zh"})
        for lang in i18n.LANGUAGES:
            self.assertIn(lang, i18n.GUI)
            self.assertIn(lang, i18n.WEB)

    def test_gui_keys_match(self):
        base = set(i18n.GUI["ru"])
        for lang in i18n.LANGUAGES:
            self.assertEqual(set(i18n.GUI[lang]), base, lang)

    def test_web_keys_match(self):
        base = set(i18n.WEB["ru"])
        for lang in i18n.LANGUAGES:
            self.assertEqual(set(i18n.WEB[lang]), base, lang)

    def test_no_empty_translations(self):
        for table in (i18n.GUI, i18n.WEB):
            for lang in i18n.LANGUAGES:
                for key, value in table[lang].items():
                    self.assertTrue(value.strip(), f"{lang}/{key} пусто")

    def test_normalize(self):
        self.assertEqual(i18n.normalize("EN"), "en")
        self.assertEqual(i18n.normalize("zh"), "zh")
        self.assertEqual(i18n.normalize("de"), "ru")
        self.assertEqual(i18n.normalize(""), "ru")
        self.assertEqual(i18n.normalize(None), "ru")

    def test_lookups(self):
        self.assertEqual(i18n.gui("btn_save", "en"), "Save")
        self.assertEqual(i18n.gui("btn_save", "zh"), "保存")
        self.assertEqual(i18n.web("btn_send", "en"), "Send to computer")
        # Неизвестный ключ не ломает интерфейс.
        self.assertEqual(i18n.gui("нет_такого_ключа", "en"), "нет_такого_ключа")


class TestPage(unittest.TestCase):
    """Страница телефона."""

    def test_language_is_embedded(self):
        page = webui.render_index("TOKEN123", "Photodrop", "en").decode("utf-8")
        self.assertIn('let LANG = "en";', page)
        self.assertIn('<html lang="en">', page)
        self.assertIn("TOKEN123", page)
        # Переводы всех языков едут вместе со страницей.
        self.assertIn('"btn_camera": "Take a photo"', page)

    def test_chinese_language(self):
        page = webui.render_index("TOKEN123", "Photodrop", "zh").decode("utf-8")
        self.assertIn('let LANG = "zh";', page)
        self.assertIn('<html lang="zh-CN">', page)

    def test_unknown_language_falls_back(self):
        page = webui.render_index("TOKEN123", "Photodrop", "de").decode("utf-8")
        self.assertIn('let LANG = "ru";', page)

    def test_language_switcher_present(self):
        page = webui.render_index("TOKEN123", "Photodrop", "ru").decode("utf-8")
        for code in i18n.LANGUAGES:
            self.assertIn(f'data-lang="{code}"', page)

    def test_no_placeholders_left(self):
        page = webui.render_index("TOKEN123", "Photodrop", "ru").decode("utf-8")
        for marker in ("__TOKEN__", "__LANG__", "__I18N__", "__HTML_LANG__"):
            self.assertNotIn(marker, page)


class TestServerLanguage(unittest.TestCase):
    """Язык страницы по ссылке."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.store = storage.Storage(root / "Downloads" / "Фото", root / "pending")
        self.store.prepare()
        self.store.set_target(root / "Downloads" / "Фото")
        self.tokens = netguard.TokenManager()
        self.app = server.PhotodropServer(
            self.store, self.tokens, netguard.RateLimiter(),
        )
        self.port = self.app.start(8798)
        self.token = self.tokens.current()

    def tearDown(self):
        self.app.stop()
        self._tmp.cleanup()

    def _page(self, query: str) -> bytes:
        url = f"http://127.0.0.1:{self.port}/?t={self.token}{query}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=10) as response:
            self.assertEqual(response.status, 200)
            return response.read()

    def test_language_from_link(self):
        body = self._page("&lang=en").decode("utf-8")
        self.assertIn('let LANG = "en";', body)

    def test_default_language_from_app(self):
        self.app.language = "zh"
        body = self._page("").decode("utf-8")
        self.assertIn('let LANG = "zh";', body)

    def test_bad_language_ignored(self):
        self.app.language = "en"
        body = self._page("&lang=xx").decode("utf-8")
        self.assertIn('let LANG = "en";', body)


class TestRemovedText(unittest.TestCase):
    """Пояснение про роутер убрано из окна."""

    def test_no_router_hint_in_page(self):
        source = Path(__file__).resolve().parent.parent / "webui.py"
        text = source.read_text(encoding="utf-8")
        self.assertNotIn("Роутер настраивать не нужно", text)

    def test_no_router_hint_in_gui(self):
        source = Path(__file__).resolve().parent.parent / "photodrop.py"
        text = source.read_text(encoding="utf-8")
        self.assertNotIn("Роутер настраивать не нужно", text)


class TestAbout(unittest.TestCase):
    """Окно «О программе» и просьба о донате."""

    def test_about_text_setting_exists(self):
        self.assertIn("about_text", config.default_settings())

    def test_about_keys_translated(self):
        for lang in i18n.LANGUAGES:
            self.assertTrue(i18n.gui("about_button", lang).strip())
            self.assertTrue(i18n.gui("about_donate_title", lang).strip())
            self.assertTrue(i18n.gui("about_default_text", lang).strip())

    def test_about_button_in_gui(self):
        source = Path(__file__).resolve().parent.parent / "photodrop.py"
        text = source.read_text(encoding="utf-8")
        self.assertIn("_show_about", text)
        self.assertIn("about_button", text)


class TestTunnelLink(unittest.TestCase):
    """Публичная ссылка несёт язык страницы."""

    def test_language_in_link(self):
        link = tunnel.public_url("https://x.trycloudflare.com", "TOKEN", "en")
        self.assertIn("t=TOKEN", link)
        self.assertIn("lang=en", link)

    def test_link_without_language(self):
        link = tunnel.public_url("https://x.trycloudflare.com", "TOKEN")
        self.assertIn("t=TOKEN", link)
        self.assertNotIn("lang=", link)

    def test_empty_url(self):
        self.assertEqual(tunnel.public_url("", "TOKEN"), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
