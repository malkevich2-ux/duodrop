"""Доступ из интернета: программа сама поднимает туннель.

Задача: телефон и компьютер в разных сетях, а роутер настраивать
нельзя (роутер клиента, чужой Wi-Fi, мобильный интернет).

Решение: компьютер сам выходит в интернет через туннель cloudflared
и получает публичный HTTPS-адрес вида https://xxxx.trycloudflare.com.
Телефон открывает этот адрес — и он работает из любой сети, где есть
интернет. Роутер при этом не участвует вообще: соединение наружу
устанавливает сам компьютер.

Туннель живёт, пока запущена программа. Защита — токен в ссылке и
обязательное подтверждение файла на компьютере.
"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from config import LEGACY_TOOLS_DIR, TOOLS_DIR

CLOUDFLARED_NAME = "cloudflared.exe"
DOWNLOAD_URL = (
    "https://github.com/cloudflare/cloudflared/releases/latest/download/"
    "cloudflared-windows-amd64.exe"
)

# Адрес, который cloudflared выдаёт для быстрого туннеля.
URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def tool_path() -> Path:
    """Куда класть cloudflared."""
    return TOOLS_DIR / CLOUDFLARED_NAME


def legacy_tool_path() -> Path:
    """Где лежит cloudflared от прежней версии программы."""
    return LEGACY_TOOLS_DIR / CLOUDFLARED_NAME


def find_cloudflared() -> str | None:
    """Ищет cloudflared: в папке программы, в PATH, рядом с интерпретатором."""
    candidates = [
        tool_path(),
        legacy_tool_path(),
        Path(sys.executable).parent / CLOUDFLARED_NAME,
        Path.cwd() / CLOUDFLARED_NAME,
        Path(sys.executable).parent / "cloudflared",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("cloudflared")
    return found


def download_cloudflared(progress=None) -> Path:
    """Скачивает cloudflared в папку программы.

    progress(downloaded_bytes, total_bytes) — вызывается по ходу загрузки.
    """
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    target = tool_path()
    temp = target.with_suffix(".part")

    # Прямое соединение: системный прокси на этом ПК может быть мёртв.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        DOWNLOAD_URL, headers={"User-Agent": "DuoDrop"}
    )
    with opener.open(request, timeout=60) as response:
        total = int(response.headers.get("Content-Length") or 0)
        downloaded = 0
        with temp.open("wb") as fh:
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                downloaded += len(chunk)
                if progress:
                    progress(downloaded, total)

    temp.replace(target)
    return target


class Tunnel:
    """Туннель cloudflared к локальному серверу программы."""

    def __init__(self, port: int, on_url=None, on_log=None, on_ready=None, on_exit=None):
        self.port = port
        self.on_url = on_url
        self.on_log = on_log
        self.on_ready = on_ready
        self.on_exit = on_exit
        self._process: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._url = ""
        self._ready = False
        self._dns_ready = False
        self._stopping = False

    @property
    def url(self) -> str:
        """Публичный адрес, если туннель поднялся."""
        return self._url

    @property
    def ready(self) -> bool:
        """Готов ли адрес к работе.

        Cloudflare регистрирует туннель сразу, но DNS-запись для его
        поддомена появляется примерно через минуту. Пока её нет, запрос
        к адресу падает с «не удалось разрешить имя». Поэтому готовым
        адрес считается только после успешного резолва.
        """
        return self._dns_ready

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    @staticmethod
    def _clean_env() -> dict:
        """Окружение для cloudflared без системного прокси.

        На этом ПК в переменных окружения прописан прокси
        127.0.0.1:10809, который не работает. Go-программы (cloudflared)
        уважают эти переменные и тогда не могут подключиться к Cloudflare
        вообще — соединение уходит в мёртвый прокси.
        """
        env = dict(os.environ)
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            env.pop(name, None)
        env["NO_PROXY"] = "*"
        env["no_proxy"] = "*"
        return env

    def start(self, executable: str | None = None) -> bool:
        """Запускает туннель. Возвращает False, если нечего запускать."""
        if self.running:
            return True
        exe = executable or find_cloudflared()
        if not exe:
            return False

        self._stopping = False
        try:
            self._process = subprocess.Popen(
                [
                    exe, "tunnel", "--no-autoupdate",
                    # QUIC/UDP до Cloudflare заблокирован, работает только HTTP/2
                    "--protocol", "http2",
                    "--url", f"http://127.0.0.1:{self.port}",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=self._clean_env(),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            self._process = None
            return False

        self._thread = threading.Thread(target=self._reader, daemon=True, name="duodrop-tunnel")
        self._thread.start()
        return True

    def _reader(self):
        """Читает вывод cloudflared и вылавливает публичный адрес."""
        process = self._process
        if process is None or process.stdout is None:
            return
        for line in process.stdout:
            if self._stopping:
                break
            if self.on_log:
                self.on_log(line.strip())
            match = URL_PATTERN.search(line)
            if match and not self._url:
                self._url = match.group(0)
                if self.on_url:
                    self.on_url(self._url)
                threading.Thread(
                    target=self._wait_dns, args=(self._url,), daemon=True,
                    name="duodrop-tunnel-dns",
                ).start()
            if "Registered tunnel connection" in line and not self._ready:
                self._ready = True
        # cloudflared завершился сам — значит, туннеля больше нет.
        if not self._stopping and self.on_exit:
            self.on_exit()

    def _wait_dns(self, url: str):
        """Ждёт, пока поддомен туннеля начнёт резолвиться.

        Обычно это занимает около минуты: Cloudflare создаёт DNS-запись
        не сразу после регистрации туннеля.
        """
        host = url.replace("https://", "").split("/")[0]
        deadline = time.time() + 240
        while time.time() < deadline and not self._stopping:
            try:
                socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
            except OSError:
                time.sleep(5)
                continue
            self._dns_ready = True
            if self.on_ready:
                self.on_ready(url)
            return

    def stop(self):
        """Останавливает туннель."""
        self._stopping = True
        process = self._process
        self._process = None
        self._url = ""
        self._ready = False
        self._dns_ready = False
        if process is None:
            return
        try:
            process.terminate()
            process.wait(timeout=5)
        except (OSError, subprocess.SubprocessError):
            try:
                process.kill()
            except OSError:
                pass


def is_error_line(line: str) -> bool:
    """Настоящая ли это ошибка, а не безобидное предупреждение.

    cloudflared пишет уровнями: INF — обычные сообщения, WRN —
    предупреждения, ERR — ошибки. Проверки «есть ли слово failed» здесь
    недостаточно: при проверке связи UDP/QUIC он пишет «QUIC connection
    failed», хотя туннель прекрасно работает по HTTP/2. Поэтому ошибкой
    считаем только уровень ERR и заведомо фатальные сообщения.
    """
    text = (line or "").strip()
    if not text:
        return False
    lowered = text.lower()
    if " err " in f" {lowered} " or "level=error" in lowered:
        return True
    fatal_markers = (
        "tunnel registration failed",
        "failed to start",
        "could not start",
        "unable to start",
        "fatal:",
    )
    return any(marker in lowered for marker in fatal_markers)


def public_url(url: str, token: str, lang: str = "") -> str:
    """Готовит публичную ссылку с токеном и языком страницы."""
    if not url:
        return ""
    separator = "&" if "?" in url else "?"
    link = f"{url}{separator}t={token}"
    if lang:
        link += f"&lang={lang}"
    return link
