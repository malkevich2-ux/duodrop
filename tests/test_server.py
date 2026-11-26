"""Тесты HTTP-слоя: приём файла, статусы, решения, защита.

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

import netguard
import server
import storage

BOUNDARY = "----photodropTestBoundary"


def build_multipart(data: bytes, filename: str = "IMG_1.jpg", mime: str = "image/jpeg"):
    """Собирает тело multipart/form-data вручную."""
    parts = [
        f"--{BOUNDARY}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        f"Content-Type: {mime}\r\n\r\n".encode(),
        data,
        b"\r\n",
        f"--{BOUNDARY}--\r\n".encode(),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={BOUNDARY}"


def build_multipart_many(files: list[tuple[bytes, str]]):
    """Собирает тело с несколькими файлами в одном запросе."""
    parts = []
    for data, filename in files:
        parts.append(f"--{BOUNDARY}\r\n".encode())
        parts.append(
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode()
        )
        parts.append(b"Content-Type: image/jpeg\r\n\r\n")
        parts.append(data)
        parts.append(b"\r\n")
    parts.append(f"--{BOUNDARY}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={BOUNDARY}"


class TestMultipart(unittest.TestCase):
    """Разбор multipart вручную."""

    def test_parses_file_field(self):
        body, content_type = build_multipart(b"\xff\xd8binary\x00data", "photo.jpg")
        fields = server.parse_multipart(body, content_type)
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0]["name"], "file")
        self.assertEqual(fields[0]["filename"], "photo.jpg")
        self.assertEqual(fields[0]["data"], b"\xff\xd8binary\x00data")
        self.assertEqual(fields[0]["content_type"], "image/jpeg")

    def test_parses_several_files(self):
        body, content_type = build_multipart_many([
            (b"first", "a.jpg"), (b"second", "b.jpg"), (b"third", "c.jpg"),
        ])
        fields = server.parse_multipart(body, content_type)
        self.assertEqual(len(fields), 3)
        self.assertEqual([f["filename"] for f in fields], ["a.jpg", "b.jpg", "c.jpg"])
        self.assertEqual(fields[1]["data"], b"second")

    def test_handles_cyrillic_filename(self):
        body, content_type = build_multipart(b"data", "фото.jpg")
        fields = server.parse_multipart(body, content_type)
        self.assertEqual(fields[0]["filename"], "фото.jpg")

    def test_missing_boundary_raises(self):
        with self.assertRaises(ValueError):
            server.parse_multipart(b"data", "multipart/form-data")


class TestServer(unittest.TestCase):
    """Приём файлов и решения пользователя через HTTP."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "Downloads" / "Фото_тест"
        self.store = storage.Storage(self.target, root / "pending")
        self.store.prepare()
        self.store.set_target(self.target)

        self.tokens = netguard.TokenManager()
        self.limiter = netguard.RateLimiter()
        self.events = []
        self.app = server.PhotodropServer(
            self.store, self.tokens, self.limiter,
            on_event=lambda kind, payload: self.events.append((kind, payload)),
        )
        self.port = self.app.start(8799)
        self.token = self.tokens.current()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.app.stop()
        self._tmp.cleanup()

    # ------------------------------------------------------------------
    def _request(self, path: str, data: bytes | None = None, token: str | None = None,
                 content_type: str = "") -> tuple[int, bytes]:
        url = f"{self.base}{path}"
        if token:
            url += f"&t={token}" if "?" in path else f"?t={token}"
        request = urllib.request.Request(url, data=data)
        if data is not None:
            request.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def _upload(self, payload: bytes = b"\xff\xd8jpeg-data", filename: str = "IMG_1.jpg") -> dict:
        body, content_type = build_multipart(payload, filename)
        status, raw = self._request("/api/upload", body, self.token, content_type)
        self.assertEqual(status, 200, raw)
        return json.loads(raw)

    def _upload_many(self, files: list[tuple[bytes, str]]) -> dict:
        body, content_type = build_multipart_many(files)
        status, raw = self._request("/api/upload", body, self.token, content_type)
        self.assertEqual(status, 200, raw)
        return json.loads(raw)

    # ------------------------------------------------------------------
    def test_index_requires_token(self):
        status, _ = self._request("/")
        self.assertEqual(status, 403)

    def test_index_served_with_token(self):
        status, body = self._request("/", token=self.token)
        self.assertEqual(status, 200)
        self.assertIn(b"Photodrop", body)
        self.assertIn(self.token.encode(), body)

    def test_bad_token_rejected(self):
        status, _ = self._request("/", token="WRONGTOKEN")
        self.assertEqual(status, 403)

    def test_upload_then_status_pending(self):
        result = self._upload()
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["count"], 1)
        status, body = self._request(f"/api/status?id={result['id']}", token=self.token)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "pending")
        self.assertEqual(len(self.store.pending_items()), 1)

    def test_upload_document_keeps_original_name(self):
        # Не фото: имя файла должно сохраниться как есть.
        body, content_type = build_multipart(b"%PDF-1.7 test", "Счёт_2026-11.pdf", "application/pdf")
        status, raw = self._request("/api/upload", body, self.token, content_type)
        self.assertEqual(status, 200, raw)
        file_id = json.loads(raw)["id"]

        decision = {"id": file_id, "action": "save"}
        status, raw = self._request(
            "/api/decision", json.dumps(decision).encode(), self.token, "application/json"
        )
        self.assertEqual(json.loads(raw)["status"], "saved")
        saved = list(self.target.iterdir())
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].name, "Счёт_2026-11.pdf")
        self.assertEqual(saved[0].read_bytes(), b"%PDF-1.7 test")

    def test_document_has_no_thumbnail_but_is_queued(self):
        body, content_type = build_multipart(b"%PDF-1.7", "Договор.pdf", "application/pdf")
        status, raw = self._request("/api/upload", body, self.token, content_type)
        file_id = json.loads(raw)["id"]
        item = self.store.get(file_id)
        self.assertIsNotNone(item)
        # Превью у документа не строится, но это не ошибка.
        self.assertIsNone(storage.Storage.make_thumbnail(item.temp_path))
        status, raw = self._request(f"/api/pending?t={self.token}")
        self.assertEqual(len(json.loads(raw)["items"]), 1)

    def test_text_endpoint_creates_queue_item(self):
        payload = {"text": "Пароль: 12345\nСсылка: https://example.com"}
        status, raw = self._request(
            "/api/text", json.dumps(payload).encode(), self.token, "application/json"
        )
        self.assertEqual(status, 200, raw)
        result = json.loads(raw)
        self.assertEqual(result["status"], "pending")

        item = self.store.get(result["id"])
        self.assertIsNotNone(item)
        self.assertTrue(item.is_text)
        self.assertIn("example.com", item.text)
        self.assertEqual(len(self.store.pending_items()), 1)

    def test_text_endpoint_rejects_empty(self):
        status, raw = self._request(
            "/api/text", json.dumps({"text": "  "}).encode(), self.token, "application/json"
        )
        self.assertEqual(status, 400)
        self.assertEqual(self.store.pending_items(), [])

    def test_text_endpoint_requires_token(self):
        payload = {"text": "без токена"}
        status, _ = self._request("/api/text", json.dumps(payload).encode(),
                                  None, "application/json")
        self.assertEqual(status, 403)

    def test_saved_text_lands_as_file(self):
        payload = {"text": "Трек-номер: ABC-123"}
        status, raw = self._request(
            "/api/text", json.dumps(payload).encode(), self.token, "application/json"
        )
        file_id = json.loads(raw)["id"]
        status, raw = self._request(
            "/api/decision", json.dumps({"id": file_id, "action": "save"}).encode(),
            self.token, "application/json",
        )
        self.assertEqual(json.loads(raw)["status"], "saved")
        saved = list(self.target.iterdir())
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].suffix, ".txt")
        self.assertEqual(saved[0].read_text(encoding="utf-8"), "Трек-номер: ABC-123")

    def test_upload_batch_of_three(self):
        result = self._upload_many([
            (b"one", "a.jpg"), (b"two", "b.jpg"), (b"three", "c.jpg"),
        ])
        self.assertEqual(result["count"], 3)
        self.assertEqual(len(result["ids"]), 3)
        self.assertEqual(len(self.store.pending_items()), 3)

        # Все три лежат в очереди и ждут подтверждения.
        status, raw = self._request(f"/api/pending?t={self.token}")
        self.assertEqual(len(json.loads(raw)["items"]), 3)
        self.assertEqual(list(self.target.iterdir()), [])

        # Сохраняем пачку одним действием.
        status, raw = self._request(
            "/api/decision", json.dumps({"action": "save_all"}).encode(),
            self.token, "application/json",
        )
        self.assertEqual(json.loads(raw)["count"], 3)
        saved = sorted(p.name for p in self.target.iterdir())
        self.assertEqual(saved, ["a.jpg", "b.jpg", "c.jpg"])

    def test_batch_status_tracked_per_file(self):
        result = self._upload_many([(b"one", "a.jpg"), (b"two", "b.jpg")])
        first, second = result["ids"]

        status, raw = self._request(f"/api/decision?t={self.token}",
                                    json.dumps({"id": first, "action": "save"}).encode(),
                                    self.token, "application/json")
        self.assertEqual(json.loads(raw)["status"], "saved")

        status, raw = self._request(f"/api/status?t={self.token}&id={first}")
        self.assertEqual(json.loads(raw)["status"], "saved")
        status, raw = self._request(f"/api/status?t={self.token}&id={second}")
        self.assertEqual(json.loads(raw)["status"], "pending")

    def test_save_moves_file_to_target(self):
        result = self._upload(b"photo-bytes")
        decision = {"id": result["id"], "action": "save"}
        status, body = self._request(
            "/api/decision", json.dumps(decision).encode(), self.token, "application/json"
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "saved")
        saved = list(self.target.iterdir())
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].read_bytes(), b"photo-bytes")
        self.assertEqual(self.store.pending_items(), [])

    def test_reject_removes_file(self):
        result = self._upload()
        decision = {"id": result["id"], "action": "reject"}
        status, body = self._request(
            "/api/decision", json.dumps(decision).encode(), self.token, "application/json"
        )
        self.assertEqual(json.loads(body)["status"], "rejected")
        self.assertEqual(list(self.target.iterdir()), [])

    def test_save_all(self):
        for index in range(3):
            self._upload(f"file{index}".encode(), f"p{index}.jpg")
        decision = {"action": "save_all"}
        status, body = self._request(
            "/api/decision", json.dumps(decision).encode(), self.token, "application/json"
        )
        self.assertEqual(json.loads(body)["count"], 3)
        self.assertEqual(len(list(self.target.iterdir())), 3)

    def test_heartbeat_reports_folder(self):
        status, body = self._request("/api/heartbeat", token=self.token)
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["folder"], "Фото_тест")

    def test_event_emitted_for_new_file(self):
        self._upload()
        kinds = [kind for kind, _ in self.events]
        self.assertIn("new_file", kinds)

    def test_empty_upload_rejected(self):
        status, _ = self._request("/api/upload", b"", self.token, "multipart/form-data")
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
