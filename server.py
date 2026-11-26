"""HTTP-сервер приёма фото.

Свой разбор multipart: модуль cgi удалён из Python 3.13, а тянуть
для этого зависимость не хочется.

Запросы не логируются — в логах иначе светил бы токен доступа.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import netguard
import webui
import i18n
from config import MAX_UPLOAD_BYTES


def parse_multipart(body: bytes, content_type: str) -> list[dict]:
    """Разбирает тело multipart/form-data.

    Возвращает список полей: {"name", "filename", "content_type", "data"}.
    Список, а не словарь, — один запрос может нести несколько файлов
    с одинаковым именем поля ("file").
    """
    boundary = None
    for chunk in content_type.split(";")[1:]:
        key, _, value = chunk.strip().partition("=")
        if key.strip().lower() == "boundary":
            boundary = value.strip().strip('"')
    if not boundary:
        raise ValueError("Не найдена граница multipart")

    delimiter = b"--" + boundary.encode("latin-1")
    fields: list[dict] = []

    for raw in body.split(delimiter)[1:]:
        if raw[:2] == b"--":  # конец тела
            break
        raw = raw.lstrip(b"\r\n")
        header_blob, separator, data = raw.partition(b"\r\n\r\n")
        if not separator:
            continue
        if data.endswith(b"\r\n"):
            data = data[:-2]

        name = None
        filename = None
        part_type = ""
        for line in header_blob.decode("utf-8", "replace").split("\r\n"):
            if ":" not in line:
                continue
            header, _, value = line.partition(":")
            header = header.strip().lower()
            value = value.strip()
            if header == "content-type":
                part_type = value
            elif header == "content-disposition":
                for piece in value.split(";"):
                    pkey, _, pvalue = piece.strip().partition("=")
                    pkey = pkey.strip().lower()
                    pvalue = pvalue.strip().strip('"')
                    if pkey == "name":
                        name = pvalue
                    elif pkey == "filename":
                        filename = pvalue
        if name is None:
            continue
        fields.append({
            "name": name,
            "filename": filename or "",
            "content_type": part_type,
            "data": data,
        })
    return fields


def _content_disposition(name: str) -> str:
    """Заголовок имени файла.

    Кириллическое имя браузер поймёт только в кодировке UTF-8 (RFC 5987),
    поэтому рядом кладём и ASCII-вариант для старых клиентов.
    """
    ascii_name = name.encode("ascii", "replace").decode("ascii").replace('"', "_")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"


class _Handler(BaseHTTPRequestHandler):
    """Обработчик запросов от телефона."""

    protocol_version = "HTTP/1.1"
    server_version = "Photodrop"

    def log_message(self, fmt, *args):  # noqa: D401 — токен не должен попасть в лог
        """Подавляем логирование запросов."""
        return

    # ------------------------------------------------------------------
    # Вспомогательное
    # ------------------------------------------------------------------
    @property
    def app(self):
        return self.server.photodrop

    def _send(self, code: int, body: bytes = b"", content_type: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(code, body)

    def _query(self) -> dict:
        parsed = urlparse(self.path)
        return parse_qs(parsed.query)

    def _authorized(self) -> bool:
        """Проверка токена, подсети и лимита попыток."""
        app = self.app
        client_ip = self.client_address[0]

        if app.limiter.is_blocked(client_ip):
            self._send_json(403, {"error": "too_many_attempts"})
            return False

        token = (self._query().get("t") or [""])[0]
        if not app.token_manager.validate(token):
            app.limiter.register_fail(client_ip)
            self._send_json(403, {"error": "bad_token"})
            return False

        # Через туннель запросы приходят извне — тогда фильтр по подсети
        # не применяется, но токен остаётся обязательным.
        if not (app.allow_internet or app.tunnel_active) \
                and not netguard.is_local_address(client_ip):
            self._send_json(403, {"error": "not_local_network"})
            return False

        app.limiter.reset(client_ip)
        app.note_activity(client_ip)
        # Запрос прошёл — значит, туннель (если он есть) жив. Программа
        # этим пользуется, чтобы вернуть зелёный статус после тревожного
        # сообщения cloudflared.
        app.notify("activity", client_ip)
        return True

    # ------------------------------------------------------------------
    # GET
    # ------------------------------------------------------------------
    def do_GET(self):  # noqa: N802 — имя задано базовым классом
        path = urlparse(self.path).path
        if path == "/favicon.ico":
            self._send(204)
            return
        if not self._authorized():
            return

        if path == "/":
            token = self.app.token_manager.current()
            # Язык страницы: из ссылки, иначе — как в окне программы.
            requested = (self._query().get("lang") or [""])[0]
            lang = requested if requested in i18n.LANGUAGES else self.app.language
            page = webui.render_index(token, self.app.storage.target_dir.name, lang)
            self._send(200, page, "text/html; charset=utf-8")
            return

        if path == "/api/heartbeat":
            self._send_json(200, {
                "ok": True,
                "folder": self.app.storage.target_dir.name,
                "pending": len(self.app.storage.pending_items()),
                "server_time": int(time.time()),
            })
            return

        if path == "/api/status":
            file_id = (self._query().get("id") or [""])[0]
            status = self.app.storage.status_of(file_id)
            payload = {"id": file_id, "status": status}
            if status == "saved":
                item = self.app.storage.get(file_id)
                if item and item.final_path:
                    payload["path"] = str(item.final_path)
            self._send_json(200, payload)
            return

        if path == "/api/pending":
            items = [item.to_dict() for item in self.app.storage.pending_items()]
            self._send_json(200, {"items": items})
            return

        if path == "/api/tunnel":
            # Состояние внешнего туннеля — для проверок и диагностики.
            self._send_json(200, {
                "active": self.app.tunnel_active,
                "ready": self.app.tunnel_ready,
                "url": self.app.tunnel_url,
            })
            return

        if path == "/api/outbox":
            # Что компьютер хочет отдать телефону.
            if self.app.outbox is None:
                self._send_json(200, {"items": []})
                return
            items = [item.to_dict() for item in self.app.outbox.items()]
            self._send_json(200, {"items": items})
            return

        if path.startswith("/dl/") or path.startswith("/share/"):
            # /dl — обычное скачивание, копия удаляется после отдачи;
            # /share — отдача для «Поделиться»: копия остаётся, потому
            # что пользователь может отменить отправку в мессенджер.
            self._handle_download(path, delete_after=path.startswith("/dl/"))
            return

        self._send_json(404, {"error": "not_found"})

    # ------------------------------------------------------------------
    # POST
    # ------------------------------------------------------------------
    def do_POST(self):  # noqa: N802
        path = urlparse(self.path).path
        if not self._authorized():
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self._send_json(400, {"error": "empty_body"})
            return
        if length > MAX_UPLOAD_BYTES:
            self._send_json(413, {"error": "too_large"})
            return

        body = self.rfile.read(length)

        if path == "/api/upload":
            self._handle_upload(body)
            return

        if path == "/api/text":
            self._handle_text(body)
            return

        if path == "/api/decision":
            self._handle_decision(body)
            return

        self._send_json(404, {"error": "not_found"})

    def _handle_text(self, body: bytes):
        """Приём текста или ссылки с телефона."""
        try:
            payload = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "bad_json"})
            return

        try:
            item = self.app.storage.save_text(payload.get("text") or "")
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        self.app.notify("new_file", item)
        self._send_json(200, {"id": item.file_id, "status": "pending"})

    def _handle_download(self, path: str, delete_after: bool):
        """Отдаёт файл телефону.

        Отдаём только то, что реально лежит в outbox: путь из запроса
        не используется, иначе по ссылке можно было бы вытащить любой
        файл с диска.
        """
        file_id = path.split("/", 2)[-1]
        if self.app.outbox is None:
            self._send_json(404, {"error": "not_found"})
            return
        item = self.app.outbox.get(file_id)
        if item is None or item.is_text or item.state != "ready" or item.path is None:
            self._send_json(404, {"error": "not_found"})
            return

        source = Path(item.path)
        if not source.is_file():
            self._send_json(404, {"error": "not_found"})
            return

        size = source.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(size))
        self.send_header("Content-Disposition", _content_disposition(item.name))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        sent = 0
        try:
            with source.open("rb") as fh:
                while True:
                    chunk = fh.read(64 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    sent += len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Тефон отвалился посреди загрузки — копию не удаляем.
            return
        if sent < size:
            # Файл не дочитан: считать его отправленным нельзя.
            return

        if delete_after:
            self.app.outbox.mark_sent(item.file_id)
            self.app.notify("outbox_sent", item)

    def _handle_upload(self, body: bytes):
        try:
            fields = parse_multipart(body, self.headers.get("Content-Type", ""))
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        # Файлов в запросе может быть несколько — принимаем пачкой.
        uploads = [f for f in fields if f.get("filename")]
        if not uploads:
            self._send_json(400, {"error": "no_file"})
            return

        ids: list[str] = []
        for field in uploads:
            try:
                item = self.app.storage.save_upload(
                    field["data"], field["filename"], field.get("content_type", "")
                )
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            ids.append(item.file_id)
            self.app.notify("new_file", item)

        self._send_json(200, {
            "ids": ids,
            "id": ids[0],
            "count": len(ids),
            "status": "pending",
        })

    def _handle_decision(self, body: bytes):
        try:
            payload = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "bad_json"})
            return

        action = (payload.get("action") or "").lower()
        file_id = payload.get("id") or ""
        result = self.app.apply_decision(file_id, action)
        self._send_json(200, result)


class _Server(ThreadingHTTPServer):
    """Сервер, который не шумит трассировками из-за разрыва соединения.

    Телефон (или проверка) может закрыть соединение на середине ответа —
    это обычное дело, а не поломка. Такие случаи молча пропускаем,
    остальные ошибки показываем как раньше.
    """

    daemon_threads = True

    def handle_error(self, request, client_address):
        error = sys.exc_info()[1]
        if isinstance(error, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


class PhotodropServer:
    """Сервер приёма фото: принимает файлы, хранит решения, шлёт события."""

    def __init__(self, storage, token_manager, limiter, allow_internet: bool = False,
                 on_event=None, outbox=None):
        self.storage = storage
        self.token_manager = token_manager
        self.limiter = limiter
        self.allow_internet = allow_internet
        self.outbox = outbox
        self.tunnel_active = False
        self.tunnel_url = ""
        self.tunnel_ready = False
        self.language = i18n.DEFAULT_LANGUAGE
        self.on_event = on_event
        self.port = 0
        # Переводить ли .heic в .jpg при сохранении — переключатель в окне.
        self.convert_heic = False
        self._httpd: ThreadingHTTPServer | None = None
        self._last_seen: float = 0.0
        self._clients: set[str] = set()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Запуск
    # ------------------------------------------------------------------
    def start(self, preferred_port: int) -> int:
        """Поднимает сервер и возвращает фактический порт."""
        port = netguard.find_free_port(preferred_port)
        httpd = _Server(("0.0.0.0", port), _Handler)
        httpd.daemon_threads = True
        httpd.photodrop = self
        thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="photodrop-http")
        thread.start()
        self._httpd = httpd
        self.port = port
        return port

    def stop(self):
        """Останавливает сервер."""
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    # ------------------------------------------------------------------
    # Состояние
    # ------------------------------------------------------------------
    def note_activity(self, client_ip: str):
        """Отмечает активность телефона."""
        with self._lock:
            self._last_seen = time.time()
            self._clients.add(client_ip)

    def phone_connected(self) -> bool:
        """Был ли телефон на связи в последние 15 секунд."""
        with self._lock:
            if not self._last_seen:
                return False
            return (time.time() - self._last_seen) < 15

    def notify(self, kind: str, payload=None):
        """Передаёт событие подписчику (GUI)."""
        if self.on_event:
            try:
                self.on_event(kind, payload)
            except Exception:
                # Ошибка подписчика не должна ронять сервер.
                pass

    def apply_decision(self, file_id: str, action: str) -> dict:
        """Применяет решение пользователя к файлу."""
        if action == "save_all":
            saved = self.storage.commit_all(self.convert_heic)
            self.notify("saved", saved)
            return {"status": "saved", "count": len(saved)}
        if action == "reject_all":
            self.storage.reject_all()
            self.notify("saved", [])
            return {"status": "rejected"}

        item = self.storage.get(file_id)
        if item is None:
            return {"status": "unknown"}

        if action == "save":
            path = self.storage.commit(item, self.convert_heic)
            self.notify("saved", [path])
            return {"status": "saved", "path": str(path)}
        if action == "reject":
            self.storage.reject(item)
            self.notify("saved", [])
            return {"status": "rejected"}

        return {"status": "unknown"}

    def url_for(self, ip_address: str) -> str:
        """Адрес страницы для конкретного IP."""
        return f"http://{ip_address}:{self.port}/"
