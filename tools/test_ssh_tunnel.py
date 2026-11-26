"""Проверка внешних SSH-туннелей: какой работает из этой сети.

Поднимает локальный сервер и проксирует его наружу разными
сервисами, затем пробует достучаться до полученного публичного адреса
так же, как это сделает телефон из мобильной сети.

Запуск:
    py tools\\test_ssh_tunnel.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

URL_PATTERNS = [
    re.compile(r"https://[a-z0-9.-]+\.pinggy\.io[^\s]*"),
    re.compile(r"https://[a-z0-9.-]+\.free\.pinggy\.link[^\s]*"),
    re.compile(r"http://[a-z0-9.-]+\.free\.pinggy\.link[^\s]*"),
    re.compile(r"https://[a-z0-9.-]+\.lhr\.life[^\s]*"),
    re.compile(r"https://[a-z0-9.-]+\.localhost\.run[^\s]*"),
    re.compile(r"https://[a-z0-9.-]+\.serveo\.net[^\s]*"),
    re.compile(r"https://[a-z0-9.-]+\.loca\.lt[^\s]*"),
]

CANDIDATES = [
    ("pinggy.io (443)", ["-p", "443", "-R0:127.0.0.1:{port}", "a.pinggy.io"]),
    ("pinggy.io (22)", ["-p", "22", "-R0:127.0.0.1:{port}", "a.pinggy.io"]),
    ("localhost.run", ["-R", "80:127.0.0.1:{port}", "nokey@localhost.run"]),
]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        return

    def do_GET(self):  # noqa: N802
        body = json.dumps({"ok": True}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def find_url(text: str) -> str | None:
    for pattern in URL_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(0).rstrip(".,)")
    return None


def try_candidate(name: str, args_template: list[str], port: int) -> tuple[bool, str]:
    """Поднимает туннель и проверяет публичный адрес."""
    args = [part.format(port=port) for part in args_template]
    command = [
        "ssh", "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=NUL",
        "-o", "ServerAliveInterval=30",
        "-o", "ExitOnForwardFailure=yes",
        *args,
    ]
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    output: list[str] = []

    def reader():
        if process.stdout is None:
            return
        for line in process.stdout:
            output.append(line.rstrip())

    threading.Thread(target=reader, daemon=True).start()

    url = None
    deadline = time.time() + 45
    while time.time() < deadline and not url:
        time.sleep(1)
        url = find_url("\n".join(output))
    if not url:
        process.terminate()
        tail = "\n".join(output[-6:])
        return False, f"адрес не получен. Хвост вывода:\n{tail}"

    # Туннель может быть ещё не готов — даём ему 8 секунд.
    time.sleep(8)

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    ok = False
    detail = ""
    for _ in range(3):
        try:
            with opener.open(url, timeout=20) as response:
                payload = response.read(200)
                # Наш сервер отвечает JSON: значит, это действительно он.
                is_ours = b'"ok": true' in payload or b'"ok":true' in payload
                ok = response.status == 200 and is_ours
                detail = f"HTTP {response.status}, наш сервер: {is_ours}"
                break
        except urllib.error.HTTPError as exc:
            detail = f"HTTP {exc.code}"
            time.sleep(2)
        except Exception as exc:
            detail = f"ошибка {exc}"
            time.sleep(2)
    process.terminate()
    return ok, f"{url} → {detail}"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"локальный сервер: 127.0.0.1:{port}\n")

    results = {}
    for name, args in CANDIDATES:
        print(f"--- пробуем {name} ---")
        ok, detail = try_candidate(name, args, port)
        print(f"{'РАБОТАЕТ' if ok else 'не работает'}: {detail}\n")
        results[name] = ok

    server.shutdown()

    print("=" * 60)
    for name, ok in results.items():
        print(f"{name:16} {'РАБОТАЕТ' if ok else 'не работает'}")
    working = [name for name, ok in results.items() if ok]
    print("=" * 60)
    if working:
        print(f"подходит: {', '.join(working)}")
        return 0
    print("ни один внешний туннель не сработал")
    return 1


if __name__ == "__main__":
    sys.exit(main())
