"""Проверка туннеля tunnelmole (npm) — гостевой режим без регистрации.

Поднимает локальный сервер, запускает tunnelmole через npx и пробует
достучаться до полученного публичного адреса снаружи.

Запуск:
    py tools\\test_tunnelmole.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

URL_PATTERN = re.compile(r"https://[a-z0-9.-]+\.tunnelmole\.net[^\s]*")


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


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"локальный сервер: 127.0.0.1:{port}")

    print("запускаем tunnelmole (node + cli.js)…")
    cli = (
        Path(os.environ.get("APPDATA", "")) / "Photodrop" / "tools"
        / "node_modules" / "tunnelmole" / "dist" / "bin" / "tunnelmole.js"
    )
    if not cli.is_file():
        print(f"ОШИБКА: не найден {cli}")
        server.shutdown()
        return 1

    process = subprocess.Popen(
        ["node", str(cli), "start", str(port)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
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
    deadline = time.time() + 120
    while time.time() < deadline and not url:
        time.sleep(1)
        url = URL_PATTERN.search("\n".join(output))
        if not url and len(output) % 10 == 0:
            print(".", end="", flush=True)
    print()

    if not url:
        print("АДРЕС НЕ ПОЛУЧЕН. Вывод tunnelmole:")
        for line in output[-15:]:
            print(f"  {line}")
        process.terminate()
        server.shutdown()
        return 1

    url = url.group(0).rstrip(".,)")
    print(f"публичный адрес: {url}")
    time.sleep(5)

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    ok = False
    for attempt in range(1, 4):
        try:
            with opener.open(url, timeout=25) as response:
                payload = response.read(200)
                is_ours = b'"ok"' in payload
                print(f"  попытка {attempt}: HTTP {response.status}, наш сервер: {is_ours}")
                ok = response.status == 200 and is_ours
                break
        except urllib.error.HTTPError as exc:
            body = exc.read(200)
            print(f"  попытка {attempt}: HTTP {exc.code} {body[:120]!r}")
            time.sleep(3)
        except Exception as exc:
            print(f"  попытка {attempt}: ошибка {exc}")
            time.sleep(3)

    process.terminate()
    server.shutdown()

    print("\n" + "=" * 60)
    if ok:
        print("TUNNELMOLE РАБОТАЕТ")
        return 0
    print("TUNNELMOLE НЕ РАБОТАЕТ")
    return 1


if __name__ == "__main__":
    sys.exit(main())
