"""Тесты ядра: приём файлов, атомарность, токен, ограничение попыток.

Запуск из корня проекта:
    py -m unittest discover -s tests -t . -v
"""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
import netguard
import qrmake
import storage


class TestNames(unittest.TestCase):
    """Имена файлов: безопасность и расширения."""

    def test_strips_paths(self):
        self.assertEqual(storage.sanitize_filename("C:\\temp\\IMG_1.jpg"), "IMG_1.jpg")
        self.assertEqual(storage.sanitize_filename("../../etc/passwd"), "passwd")

    def test_replaces_unsafe_chars(self):
        self.assertEqual(storage.sanitize_filename('a<b>c:d"e|f?g*h.jpg'), "a_b_c_d_e_f_g_h.jpg")

    def test_empty_name_gets_default(self):
        self.assertEqual(storage.sanitize_filename(""), "photo.jpg")

    def test_extension_from_mime(self):
        self.assertEqual(storage.extension_for("photo", "image/jpeg"), ".jpg")
        self.assertEqual(storage.extension_for("photo", "image/heic"), ".heic")
        self.assertEqual(storage.extension_for("photo.jpg", "image/png"), ".jpg")
        self.assertEqual(storage.extension_for("photo", "application/octet-stream"), ".bin")

    def test_extension_for_documents(self):
        self.assertEqual(storage.extension_for("doc", "application/pdf"), ".pdf")
        self.assertEqual(storage.extension_for("doc", "application/zip"), ".zip")
        self.assertEqual(storage.extension_for("doc", "text/plain"), ".txt")
        self.assertEqual(
            storage.extension_for(
                "doc", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ),
            ".docx",
        )

    def test_generic_names_replaced(self):
        for generic in ("image.jpg", "image.jpeg", "photo.jpg", "IMAGE.JPG"):
            name = storage.meaningful_name(generic)
            self.assertTrue(name.startswith("IMG_"), generic)
            self.assertTrue(name.endswith(".jpg"), generic)
        # Нормальные имена не трогаем.
        self.assertEqual(
            storage.meaningful_name("IMG_20261122_190000.jpg"),
            "IMG_20261122_190000.jpg",
        )


class TestStorage(unittest.TestCase):
    """Приём, очередь, решения пользователя."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "Downloads" / "Фото"
        self.pending = root / "pending"
        self.store = storage.Storage(self.target, self.pending)
        self.store.prepare()
        self.store.set_target(self.target)

    def tearDown(self):
        self._tmp.cleanup()

    def test_upload_lands_in_pending(self):
        item = self.store.save_upload(b"\xff\xd8\xffdata", "IMG_1.jpg", "image/jpeg")
        self.assertEqual(len(self.store.pending_items()), 1)
        self.assertTrue(item.temp_path.is_file())
        self.assertEqual(item.temp_path.read_bytes(), b"\xff\xd8\xffdata")
        # Ничего не должно появиться в папке назначения до подтверждения.
        self.assertEqual(list(self.target.iterdir()), [])

    def test_generic_filename_becomes_meaningful(self):
        item = self.store.save_upload(b"data", "image.jpg", "image/jpeg")
        self.assertTrue(item.original_name.startswith("IMG_"))
        self.assertTrue(item.original_name.endswith(".jpg"))

    def test_no_partial_files_left(self):
        self.store.save_upload(b"12345", "a.jpg", "image/jpeg")
        self.assertEqual(list(self.pending.glob("*.part")), [])

    def test_commit_moves_file(self):
        item = self.store.save_upload(b"payload", "IMG_2.jpg", "image/jpeg")
        result = self.store.commit(item)
        self.assertTrue(result.is_file())
        self.assertEqual(result.read_bytes(), b"payload")
        self.assertEqual(result.parent, self.target)
        self.assertEqual(self.store.status_of(item.file_id), "saved")

    def test_duplicate_names_get_suffix(self):
        first = self.store.save_upload(b"one", "IMG_3.jpg", "image/jpeg")
        self.store.commit(first)
        second = self.store.save_upload(b"two", "IMG_3.jpg", "image/jpeg")
        result = self.store.commit(second)
        self.assertEqual(result.name, "IMG_3_2.jpg")
        self.assertEqual(result.read_bytes(), b"two")

    def test_reject_removes_temp(self):
        item = self.store.save_upload(b"bad", "x.jpg", "image/jpeg")
        temp = item.temp_path
        self.store.reject(item)
        self.assertFalse(temp.exists())
        self.assertEqual(self.store.status_of(item.file_id), "rejected")
        self.assertEqual(list(self.target.iterdir()), [])

    def test_commit_all(self):
        for index in range(3):
            self.store.save_upload(f"data{index}".encode(), f"p{index}.jpg", "image/jpeg")
        saved = self.store.commit_all()
        self.assertEqual(len(saved), 3)
        self.assertEqual(len(list(self.target.iterdir())), 3)
        self.assertEqual(self.store.pending_items(), [])

    def test_empty_upload_rejected(self):
        with self.assertRaises(ValueError):
            self.store.save_upload(b"", "x.jpg", "image/jpeg")

    def test_thumbnail_of_broken_file_returns_none(self):
        item = self.store.save_upload(b"not an image", "broken.jpg", "image/jpeg")
        self.assertIsNone(storage.Storage.make_thumbnail(item.temp_path))

    def test_thumbnail_produces_png(self):
        import io

        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (800, 600), "red").save(buffer, format="JPEG")
        item = self.store.save_upload(buffer.getvalue(), "real.jpg", "image/jpeg")
        thumb = storage.Storage.make_thumbnail(item.temp_path)
        self.assertIsNotNone(thumb)
        with Image.open(io.BytesIO(thumb)) as img:
            self.assertEqual(img.format, "PNG")
            self.assertLessEqual(max(img.size), 320)


class TestToken(unittest.TestCase):
    """Токен доступа."""

    def test_validate_current(self):
        manager = netguard.TokenManager()
        token = manager.current()
        self.assertTrue(manager.validate(token))
        self.assertFalse(manager.validate("wrong"))
        self.assertFalse(manager.validate(""))

    def test_rotate_changes_token(self):
        manager = netguard.TokenManager()
        old = manager.current()
        new = manager.rotate()
        self.assertNotEqual(old, new)
        self.assertFalse(manager.validate(old))
        self.assertTrue(manager.validate(new))

    def test_expired_token_is_replaced(self):
        manager = netguard.TokenManager(ttl=0, length=16)
        first = manager.current()
        time.sleep(0.01)
        self.assertNotEqual(first, manager.current())


class TestRateLimiter(unittest.TestCase):
    """Защита от подбора токена."""

    def test_blocks_after_max_fails(self):
        limiter = netguard.RateLimiter(max_fails=3, ban_seconds=60)
        for _ in range(3):
            limiter.register_fail("10.0.0.5")
        self.assertTrue(limiter.is_blocked("10.0.0.5"))
        self.assertFalse(limiter.is_blocked("10.0.0.6"))

    def test_reset_clears(self):
        limiter = netguard.RateLimiter(max_fails=2, ban_seconds=60)
        limiter.register_fail("10.0.0.5")
        limiter.register_fail("10.0.0.5")
        limiter.reset("10.0.0.5")
        self.assertFalse(limiter.is_blocked("10.0.0.5"))


class TestNetwork(unittest.TestCase):
    """Адреса, подсети, порт."""

    def test_local_addresses_present(self):
        self.assertTrue(netguard.local_ipv4_addresses())

    def test_local_subnet_check(self):
        addresses = netguard.local_ipv4_addresses()
        if addresses:
            self.assertTrue(netguard.is_local_address(addresses[0]))
        self.assertFalse(netguard.is_local_address("8.8.8.8"))
        self.assertFalse(netguard.is_local_address("не адрес"))

    def test_find_free_port(self):
        port = netguard.find_free_port(8765)
        self.assertGreaterEqual(port, 8765)
        self.assertLess(port, 8765 + netguard.PORT_SEARCH_SPAN)


class TestConfig(unittest.TestCase):
    """Настройки."""

    def test_defaults_and_roundtrip(self):
        settings = config.default_settings()
        self.assertIn("port", settings)
        self.assertIn("last_folder", settings)
        # Галочки «разрешить из интернета» больше нет: доступ извне
        # включается только туннелем.
        self.assertNotIn("allow_internet", settings)

    def test_paths_are_user_based(self):
        self.assertTrue(str(config.DOWNLOADS_DIR).startswith(str(Path.home())))


class TestQr(unittest.TestCase):
    """QR-код и имя сети."""

    def test_qr_image_created(self):
        image = qrmake.build_qr_image("http://192.168.1.198:8765/?t=ABCD")
        self.assertGreater(image.width, 50)

    def test_ssid_is_optional(self):
        # Конкретное значение не проверяем: на ПК может не быть Wi-Fi.
        ssid = qrmake.get_ssid()
        self.assertTrue(ssid is None or isinstance(ssid, str))


if __name__ == "__main__":
    unittest.main(verbosity=2)
