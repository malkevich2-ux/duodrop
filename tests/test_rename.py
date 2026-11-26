"""Тесты переименования: новое имя, автор, перенос состояния.

Программа раньше называлась Photodrop. Теперь она называется DuoDrop,
а настройки из прежней служебной папки переносятся автоматически.

Запуск из корня проекта:
    py -m unittest discover -s tests -t . -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
import i18n


class TestNaming(unittest.TestCase):
    """Новое имя программы и подпись автора."""

    def test_app_name(self):
        self.assertEqual(config.APP_NAME, "DuoDrop")
        self.assertEqual(config.LEGACY_APP_NAME, "Photodrop")

    def test_app_title_mentions_both_directions(self):
        self.assertIn("DuoDrop", config.APP_TITLE)
        self.assertNotIn("фото", config.APP_TITLE.lower())

    def test_default_folder_name(self):
        self.assertEqual(config.DEFAULT_FOLDER_NAME, "DuoDrop")

    def test_author_constant(self):
        self.assertEqual(config.AUTHOR, "Malkevich")

    def test_window_title_in_every_language(self):
        for lang in i18n.LANGUAGES:
            title = i18n.gui("window_title", lang)
            self.assertIn("DuoDrop", title, lang)
            self.assertNotIn("Photodrop", title, lang)

    def test_about_author_translated(self):
        for lang in i18n.LANGUAGES:
            self.assertIn("Malkevich", i18n.gui("about_author", lang), lang)

    def test_no_old_name_in_translations(self):
        for table in (i18n.GUI, i18n.WEB):
            for lang in i18n.LANGUAGES:
                for key, value in table[lang].items():
                    self.assertNotIn("Photodrop", value, f"{lang}/{key}")

    def test_no_old_name_in_page(self):
        import webui

        page = webui.render_index("TOKEN", "DuoDrop", "ru").decode("utf-8")
        self.assertNotIn("Photodrop", page)
        self.assertIn("DuoDrop", page)

    def test_firewall_rule_renamed(self):
        import firewall

        self.assertIn("DuoDrop", firewall.RULE_NAME)
        self.assertTrue(firewall.LEGACY_RULE_NAMES)
        for name in firewall.LEGACY_RULE_NAMES:
            self.assertIn("Photodrop", name)


class TestMigration(unittest.TestCase):
    """Перенос состояния из прежней папки Photodrop."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.legacy = self.root / "Photodrop"
        self.fresh = self.root / "DuoDrop"
        self.legacy.mkdir(parents=True)
        (self.legacy / "pending").mkdir()
        (self.legacy / "outbox").mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _migrate(self) -> bool:
        """Запускает перенос на временных папках."""
        old_legacy = config.LEGACY_APPDATA_DIR
        old_fresh = config.APPDATA_DIR
        old_settings = config.SETTINGS_FILE
        old_tools = config.TOOLS_DIR
        config.LEGACY_APPDATA_DIR = self.legacy
        config.APPDATA_DIR = self.fresh
        config.SETTINGS_FILE = self.fresh / "settings.json"
        config.TOOLS_DIR = self.fresh / "tools"
        try:
            return config.migrate_legacy_state()
        finally:
            config.LEGACY_APPDATA_DIR = old_legacy
            config.APPDATA_DIR = old_fresh
            config.SETTINGS_FILE = old_settings
            config.TOOLS_DIR = old_tools

    def test_settings_are_copied(self):
        payload = {"port": 8767, "lang": "en", "last_folder": r"C:\Загрузки\Photodrop"}
        (self.legacy / "settings.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        self.assertTrue(self._migrate())
        self.assertTrue((self.fresh / "settings.json").is_file())
        stored = json.loads((self.fresh / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["port"], 8767)
        self.assertEqual(stored["lang"], "en")

    def test_old_folder_is_not_removed(self):
        (self.legacy / "settings.json").write_text("{}", encoding="utf-8")
        self._migrate()
        self.assertTrue(self.legacy.is_dir())
        self.assertTrue((self.legacy / "settings.json").is_file())

    def test_pending_is_copied(self):
        (self.legacy / "pending" / "abc.jpg").write_bytes(b"jpeg")
        self.assertTrue(self._migrate())
        self.assertTrue((self.fresh / "pending" / "abc.jpg").is_file())

    def test_outbox_is_not_copied(self):
        # Очередь отправки программа чистит при каждом запуске —
        # переносить её незачем.
        (self.legacy / "outbox" / "abc.txt").write_text("текст", encoding="utf-8")
        self._migrate()
        self.assertFalse((self.fresh / "outbox" / "abc.txt").exists())

    def test_cloudflared_is_copied(self):
        tools = self.legacy / "tools"
        tools.mkdir()
        (tools / "cloudflared.exe").write_bytes(b"MZ")
        self.assertTrue(self._migrate())
        self.assertTrue((self.fresh / "tools" / "cloudflared.exe").is_file())

    def test_existing_settings_are_not_overwritten(self):
        self.fresh.mkdir(parents=True)
        (self.fresh / "settings.json").write_text('{"port": 9999}', encoding="utf-8")
        (self.legacy / "settings.json").write_text('{"port": 8767}', encoding="utf-8")
        self._migrate()
        stored = json.loads((self.fresh / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["port"], 9999)

    def test_migration_without_legacy_folder(self):
        shutil_removed = self.root / "Нет"
        self.assertFalse(shutil_removed.exists())
        self.assertFalse(self._migrate())


if __name__ == "__main__":
    unittest.main(verbosity=2)
