"""Тесты новых возможностей: текст с телефона, HEIC → JPG, буфер обмена.

Запуск из корня проекта:
    py -m unittest discover -s tests -t . -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import clipboard
import config
import heic
import storage


def make_heic(path: Path, size=(24, 16), color=(200, 30, 30)) -> bool:
    """Создаёт настоящий HEIC-файл для проверок."""
    if not heic.AVAILABLE:
        return False
    try:
        import pillow_heif
        from PIL import Image

        image = Image.new("RGB", size, color)
        pillow_heif.encode("RGB", size, image.tobytes(), str(path))
        return path.is_file()
    except Exception:
        return False


class TestTextItems(unittest.TestCase):
    """Текст или ссылка, присланные с телефона."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "out"
        self.store = storage.Storage(self.target, root / "pending")
        self.store.prepare()
        self.store.set_target(self.target)

    def tearDown(self):
        self._tmp.cleanup()

    def test_text_becomes_queue_item(self):
        item = self.store.save_text("Пароль: 12345\nСсылка: https://example.com")
        self.assertTrue(item.is_text)
        self.assertEqual(item.kind, "text")
        self.assertIsNone(item.temp_path)
        self.assertEqual(len(self.store.pending_items()), 1)

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            self.store.save_text("   \n  ")

    def test_too_long_text_rejected(self):
        with self.assertRaises(ValueError):
            self.store.save_text("x" * (config.MAX_TEXT_BYTES + 10))

    def test_title_line_is_first_line(self):
        item = self.store.save_text("первая строка\nвторая строка")
        self.assertEqual(item.title_line(), "первая строка")

    def test_saving_writes_txt_file(self):
        item = self.store.save_text("Трек-номер: ABC-123")
        path = self.store.commit(item)
        self.assertTrue(path.is_file())
        self.assertEqual(path.suffix, ".txt")
        self.assertEqual(path.read_text(encoding="utf-8"), "Трек-номер: ABC-123")
        self.assertEqual(item.status, "saved")

    def test_edited_text_is_saved(self):
        item = self.store.save_text("черновик")
        item.text = "исправленный текст"
        path = self.store.commit(item)
        self.assertEqual(path.read_text(encoding="utf-8"), "исправленный текст")

    def test_reject_does_not_touch_disk(self):
        item = self.store.save_text("не сохранять")
        self.store.reject(item)
        self.assertEqual(item.status, "rejected")
        self.assertEqual(list(self.target.iterdir()), [])

    def test_dict_carries_kind_and_text(self):
        item = self.store.save_text("видно в API")
        payload = item.to_dict()
        self.assertEqual(payload["kind"], "text")
        self.assertEqual(payload["text"], "видно в API")


class TestHeicConversion(unittest.TestCase):
    """Конвертация .heic в .jpg при сохранении."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "out"
        self.store = storage.Storage(self.target, root / "pending")
        self.store.prepare()
        self.store.set_target(self.target)
        self.source = root / "IMG_0001.heic"
        self.made = make_heic(self.source)

    def tearDown(self):
        self._tmp.cleanup()

    def test_detects_heic_names(self):
        self.assertTrue(heic.is_heic_name("IMG_1.heic"))
        self.assertTrue(heic.is_heic_name("IMG_1.HEIF"))
        self.assertFalse(heic.is_heic_name("IMG_1.jpg"))

    @unittest.skipUnless(heic.AVAILABLE, "не установлен pillow-heif")
    def test_converts_on_save(self):
        if not self.made:
            self.skipTest("не удалось создать HEIC")
        data = self.source.read_bytes()
        item = self.store.save_upload(data, "IMG_0001.heic", "image/heic")
        path = self.store.commit(item, convert_heic=True)
        self.assertEqual(path.suffix, ".jpg")
        self.assertTrue(path.is_file())
        with self.open_image(path) as img:
            self.assertEqual(img.size, (24, 16))

    @unittest.skipUnless(heic.AVAILABLE, "не установлен pillow-heif")
    def test_keeps_original_when_disabled(self):
        if not self.made:
            self.skipTest("не удалось создать HEIC")
        data = self.source.read_bytes()
        item = self.store.save_upload(data, "IMG_0001.heic", "image/heic")
        path = self.store.commit(item, convert_heic=False)
        self.assertEqual(path.suffix, ".heic")
        self.assertEqual(path.read_bytes(), data)

    @unittest.skipUnless(heic.AVAILABLE, "не установлен pillow-heif")
    def test_thumbnail_of_heic(self):
        if not self.made:
            self.skipTest("не удалось создать HEIC")
        data = storage.Storage.make_thumbnail(self.source, max_size=100)
        self.assertIsNotNone(data)
        self.assertGreater(len(data), 0)

    def open_image(self, path: Path):
        from PIL import Image

        return Image.open(path)


class TestClipboard(unittest.TestCase):
    """Буфер обмена: текст кладётся и читается обратно."""

    @unittest.skipUnless(clipboard.IS_WINDOWS, "только Windows")
    def test_text_roundtrip(self):
        saved = None
        try:
            saved = clipboard.read_text()
        except Exception:
            saved = None
        try:
            self.assertTrue(clipboard.copy_text("Photodrop: пароль-123"))
            self.assertEqual(clipboard.read_text(), "Photodrop: пароль-123")
        finally:
            # Буфер пользователя восстанавливаем как был.
            if saved:
                try:
                    clipboard.copy_text(saved)
                except Exception:
                    pass

    @unittest.skipUnless(clipboard.IS_WINDOWS, "только Windows")
    def test_image_goes_to_clipboard(self):
        import io

        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), "blue").save(buffer, format="PNG")
        buffer.seek(0)
        with Image.open(buffer) as img:
            self.assertTrue(clipboard.copy_image(img))
        self.assertTrue(clipboard.has_image())


class TestSettings(unittest.TestCase):
    """Настройки: недавние папки и переключатель HEIC."""

    def test_defaults(self):
        defaults = config.default_settings()
        self.assertEqual(defaults["recent_folders"], [])
        self.assertTrue(defaults["heic_to_jpg"])
        self.assertEqual(defaults["last_folder"], "")

    def test_recent_folders_limit(self):
        self.assertGreaterEqual(config.RECENT_FOLDERS_LIMIT, 2)


if __name__ == "__main__":
    unittest.main()
