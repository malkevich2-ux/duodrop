"""Тесты отправки с компьютера на телефон.

Проверяем реестр отправки (копии файлов, тексты, автоочистка) и
серверные маршруты /api/outbox, /dl/<id> и /share/<id>.

Запуск из корня проекта:
    py -m unittest discover -s tests -t . -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import netguard
import outbox as outbox_mod
import server
import storage


class TestOutboxFiles(unittest.TestCase):
    """Реестр отправки: копии файлов."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "outbox"
        self.source_dir = Path(self._tmp.name) / "source"
        self.source_dir.mkdir()
        self.box = outbox_mod.Outbox(self.root)
        self.box.prepare()

    def tearDown(self):
        self._tmp.cleanup()

    def _make_file(self, name: str = "счёт.txt", data: bytes = b"\xd0\xb4\xd0\xb0\xd0\xbd\xd0\xbd\xd1\x8b\xd0\xb5") -> Path:
        path = self.source_dir / name
        path.write_bytes(data)
        return path

    def test_add_file_copies_and_keeps_original(self):
        source = self._make_file()
        item = self.box.add_file(source)

        self.assertEqual(item.name, "счёт.txt")
        self.assertEqual(item.size, len("данные".encode("utf-8")))
        self.assertEqual(item.kind, "file")
        self.assertTrue(source.is_file(), "оригинал должен остаться на месте")
        self.assertTrue(Path(item.path).is_file(), "копия должна лежать в outbox")
        self.assertNotEqual(Path(item.path), source)
        self.assertEqual(Path(item.path).read_bytes(), "данные".encode("utf-8"))

    def test_add_missing_file_raises(self):
        with self.assertRaises(ValueError):
            self.box.add_file(self.source_dir / "нет-такого.txt")

    def test_add_file_too_large_rejected(self):
        original = outbox_mod.MAX_OUTBOUND_BYTES
        outbox_mod.MAX_OUTBOUND_BYTES = 10
        try:
            source = self._make_file(data=b"0123456789abcdef")
            with self.assertRaises(ValueError) as ctx:
                self.box.add_file(source)
            self.assertEqual(str(ctx.exception), "too_large")
        finally:
            outbox_mod.MAX_OUTBOUND_BYTES = original

    def test_add_files_reports_errors(self):
        good = self._make_file("a.txt")
        added, errors = self.box.add_files([good, self.source_dir / "нет.txt"])
        self.assertEqual(len(added), 1)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0][1], "not_a_file")

    def test_mark_sent_deletes_copy_keeps_record(self):
        source = self._make_file()
        item = self.box.add_file(source)
        copy = Path(item.path)

        self.assertTrue(self.box.mark_sent(item.file_id))
        self.assertFalse(copy.exists(), "копия должна удаляться после скачивания")
        self.assertTrue(source.is_file(), "оригинал не трогаем")
        self.assertEqual(item.state, "sent")
        self.assertEqual(self.box.items(), [])
        self.assertEqual(len(self.box.history()), 1)

    def test_mark_sent_twice_is_noop(self):
        item = self.box.add_file(self._make_file())
        self.assertTrue(self.box.mark_sent(item.file_id))
        self.assertFalse(self.box.mark_sent(item.file_id))

    def test_share_does_not_delete_copy(self):
        item = self.box.add_file(self._make_file())
        copy = Path(item.path)
        # /share отдаёт байты, но состояние не меняет.
        self.assertEqual(item.state, "ready")
        self.assertTrue(copy.is_file())

    def test_remove_deletes_copy_and_record(self):
        item = self.box.add_file(self._make_file())
        copy = Path(item.path)
        self.assertTrue(self.box.remove(item.file_id))
        self.assertFalse(copy.exists())
        self.assertIsNone(self.box.get(item.file_id))

    def test_clear_history_keeps_waiting(self):
        first = self.box.add_file(self._make_file("a.txt"))
        self.box.mark_sent(first.file_id)
        second = self.box.add_file(self._make_file("b.txt"))

        self.assertEqual(self.box.clear_history(), 1)
        self.assertEqual(len(self.box.items()), 1)
        self.assertEqual(self.box.items()[0].file_id, second.file_id)

    def test_clear_all_removes_everything(self):
        item = self.box.add_file(self._make_file())
        copy = Path(item.path)
        self.assertEqual(self.box.clear_all(), 1)
        self.assertFalse(copy.exists())
        self.assertEqual(self.box.all_items(), [])

    def test_prepare_removes_leftovers(self):
        self.root.mkdir(parents=True, exist_ok=True)
        stale = self.root / "old.bin"
        stale.write_bytes(b"old")
        self.box.prepare()
        self.assertFalse(stale.exists())
        self.assertEqual(self.box.all_items(), [])


class TestOutboxText(unittest.TestCase):
    """Реестр отправки: тексты."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.box = outbox_mod.Outbox(Path(self._tmp.name) / "outbox")
        self.box.prepare()

    def tearDown(self):
        self._tmp.cleanup()

    def test_add_text_keeps_value(self):
        item = self.box.add_text("  Трек-номер RX-99887765  ")
        self.assertEqual(item.text, "Трек-номер RX-99887765")
        self.assertTrue(item.is_text)
        self.assertIsNone(item.path)
        self.assertEqual(item.size, len("Трек-номер RX-99887765".encode("utf-8")))

    def test_add_empty_text_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            self.box.add_text("   ")
        self.assertEqual(str(ctx.exception), "empty_text")

    def test_add_too_large_text_rejected(self):
        original = outbox_mod.MAX_OUTBOUND_TEXT_BYTES
        outbox_mod.MAX_OUTBOUND_TEXT_BYTES = 10
        try:
            with self.assertRaises(ValueError) as ctx:
                self.box.add_text("0123456789abcdef")
            self.assertEqual(str(ctx.exception), "too_large")
        finally:
            outbox_mod.MAX_OUTBOUND_TEXT_BYTES = original

    def test_text_to_dict_carries_value(self):
        item = self.box.add_text("ссылка")
        payload = item.to_dict()
        self.assertEqual(payload["kind"], "text")
        self.assertEqual(payload["text"], "ссылка")


class TestCollectFolder(unittest.TestCase):
    """Сбор файлов из папки-источника."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_collects_files_recursively(self):
        (self.folder / "a.txt").write_text("a")
        (self.folder / "sub").mkdir()
        (self.folder / "sub" / "b.txt").write_text("b")
        found = outbox_mod.collect_folder(self.folder)
        self.assertEqual({p.name for p in found}, {"a.txt", "b.txt"})

    def test_skips_hidden_and_system_files(self):
        (self.folder / "a.txt").write_text("a")
        (self.folder / ".secret").write_text("s")
        (self.folder / "Thumbs.db").write_text("t")
        found = outbox_mod.collect_folder(self.folder)
        self.assertEqual([p.name for p in found], ["a.txt"])

    def test_missing_folder_gives_empty_list(self):
        self.assertEqual(outbox_mod.collect_folder(self.folder / "нет"), [])


class TestOutboxServer(unittest.TestCase):
    """Серверные маршруты отправки."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "target"
        self.target.mkdir()
        self.store = storage.Storage(self.target, Path(self._tmp.name) / "pending")
        self.store.prepare()
        self.tokens = netguard.TokenManager(ttl=600)
        self.limiter = netguard.RateLimiter()
        self.box = outbox_mod.Outbox(Path(self._tmp.name) / "outbox")
        self.box.prepare()
        self.events: list[tuple] = []
        self.app = server.PhotodropServer(
            self.store, self.tokens, self.limiter,
            on_event=lambda kind, payload: self.events.append((kind, payload)),
            outbox=self.box,
        )
        self.port = self.app.start(8797)
        self.token = self.tokens.current()
        self.base = f"http://127.0.0.1:{self.port}"
        self.source = Path(self._tmp.name) / "документ.txt"
        self.source.write_bytes("содержимое".encode("utf-8"))

    def tearDown(self):
        self.app.stop()
        self._tmp.cleanup()

    def _request(self, path: str, token: str | None = None) -> tuple[int, bytes]:
        # Путь кодируем: идентификаторы и кириллические имена в URL
        # должны быть ASCII.
        url = f"{self.base}{urllib.parse.quote(path, safe='/?=&')}"
        if token:
            url += f"&t={token}" if "?" in path else f"?t={token}"
        request = urllib.request.Request(url)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def _wait_event(self, kind: str, timeout: float = 3.0) -> None:
        """Ждёт события сервера: чистка копии идёт в его потоке."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if any(name == kind for name, _ in self.events):
                return
            time.sleep(0.05)
        self.fail(f"событие {kind} не пришло за {timeout} с")

    def test_outbox_lists_items(self):
        self.box.add_file(self.source)
        self.box.add_text("привет")
        status, raw = self._request("/api/outbox", self.token)
        self.assertEqual(status, 200)
        items = json.loads(raw)["items"]
        self.assertEqual(len(items), 2)
        kinds = {item["kind"] for item in items}
        self.assertEqual(kinds, {"file", "text"})

    def test_outbox_requires_token(self):
        status, _ = self._request("/api/outbox")
        self.assertEqual(status, 403)

    def test_download_returns_bytes_and_deletes_copy(self):
        item = self.box.add_file(self.source)
        copy = Path(item.path)
        status, body = self._request(f"/dl/{item.file_id}", self.token)
        self.assertEqual(status, 200)
        self.assertEqual(body, "содержимое".encode("utf-8"))
        # Копию удаляет серверный поток сразу после отдачи файла, поэтому
        # ждём события, а не проверяем мгновенно.
        self._wait_event("outbox_sent")
        self.assertFalse(copy.exists(), "копия должна удаляться после скачивания")
        self.assertTrue(self.source.is_file(), "оригинал остаётся")
        self.assertEqual(self.box.get(item.file_id).state, "sent")
        self.assertIn("outbox_sent", [kind for kind, _ in self.events])

    def test_share_returns_bytes_and_keeps_copy(self):
        item = self.box.add_file(self.source)
        copy = Path(item.path)
        status, body = self._request(f"/share/{item.file_id}", self.token)
        self.assertEqual(status, 200)
        self.assertEqual(body, "содержимое".encode("utf-8"))
        self.assertTrue(copy.is_file(), "при «Поделиться» копия остаётся")
        self.assertEqual(self.box.get(item.file_id).state, "ready")

    def test_download_unknown_id_is_404(self):
        status, _ = self._request("/dl/нетакого", self.token)
        self.assertEqual(status, 404)

    def test_download_text_is_404(self):
        item = self.box.add_text("просто текст")
        status, _ = self._request(f"/dl/{item.file_id}", self.token)
        self.assertEqual(status, 404)

    def test_download_without_token_is_403(self):
        item = self.box.add_file(self.source)
        status, _ = self._request(f"/dl/{item.file_id}")
        self.assertEqual(status, 403)

    def test_content_disposition_keeps_cyrillic_name(self):
        item = self.box.add_file(self.source)
        header = server._content_disposition(item.name)
        self.assertIn("filename*=UTF-8''", header)
        self.assertIn("attachment", header)

    def test_server_without_outbox_returns_empty_list(self):
        self.app.outbox = None
        status, raw = self._request("/api/outbox", self.token)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["items"], [])


if __name__ == "__main__":
    unittest.main()
