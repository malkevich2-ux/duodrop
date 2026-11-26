"""Проверка внешних туннелей на npm: tunnelmole и localtunnel.

Поднимает локальный сервер, запускает туннель и пробует достучаться
до публичного адреса снаружи — как это сделает телефон из мобильной
сети.

Запуск:
    py tools\\test_npm_tunnel.py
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

TOOLS = Path(os.environ.get("APPDATA", "")) / "Photodrop" / "tools" / "node_modules"

CANDIDATES = [
    (
        "tunnelmole",
        TOOLS / "tunnelmole" / "dist" / "bin" / "tunnelmole.js",
        [],
        re.compile(r"https://[a-z0-9.-]+\.tunnelmole\.net[^\s]*"),
    ),
    (
        "localtunnel",
        TOOLS / "localtunnel" / "bin" / "lt.js",
        ["--port", "{port}"],
        re.compile(r"https://[a-z0-9.-]+\.loca\.lt[^\s]*"),
    ),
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


def try_tunnel(name: str, script: Path, extra: list[str], pattern, port: int):
    if not script.is_file():
        return False, f"нет файла {script}"

    args = ["node", str(script), *[part.format(port=port) for part in extra], str(port)]
    process = subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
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
    deadline = time.time() + 60
    while time.time() < deadline and not url:
        time.sleep(1)
        match = pattern.search("\n".join(output))
        if match:
            url = match.group(0).rstrip(".,)")

    if not url:
        process.terminate()
        tail = "\n".join(output[-8:])
        return False, f"адрес не получен:\n{tail}"

    time.sleep(6)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    ok = False
    detail = ""
    for _ in range(3):
        try:
            with opener.open(url, timeout=25) as response:
                payload = response.read(300)
                is_ours = b'"ok"' in payload
                ok = response.status == 200 and is_ours
                detail = f"HTTP {response.status}, наш сервер: {is_ours}"
                break
        except urllib.error.HTTPError as exc:
            body = exc.read(200)
            detail = f"HTTP {exc.code} {body[:100]!r}"
            time.sleep(3)
        except Exception as exc:
            detail = f"ошибка {exc}"
            time.sleep(3)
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
    for name, script, extra, pattern in CANDIDATES:
        print(f"--- {name} ---")
        ok, detail = try_tunnel(name, script, extra, pattern, port)
        print(f"{'РАБОТАЕТ' if ok else 'не работает'}: {detail}\n")
        results[name] = ok

    server.shutdown()
    print("=" * 60)
    for name, ok in results.items():
        print(f"{name:14} {'РАБОТАЕТ' if ok else 'не работает'}")
    print("=" * 60)
    return 0 if any(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
