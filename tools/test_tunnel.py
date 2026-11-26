"""Проверка туннеля: публичный адрес должен отвечать снаружи.

Поднимает локальный сервер, включает туннель cloudflared и пробует
достучаться до публичного адреса так, как это сделает телефон из
мобильной сети.

Запуск:
    py tools\\test_tunnel.py
"""

from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

import tunnel  # noqa: E402

TOKEN = "TESTTUNNEL123456"


class Handler(BaseHTTPRequestHandler):
    """Простейший сервер: отдаёт 403 без токена и 200 с токеном."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        return

    def do_GET(self):  # noqa: N802
        if "t=TESTTUNNEL123456" in self.path:
            body = json.dumps({"ok": True, "path": self.path}).encode()
            self.send_response(200)
        else:
            body = b'{"error": "bad_token"}'
            self.send_response(403)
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

    print("=" * 60)
    print("Проверка туннеля cloudflared")
    print("=" * 60)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"локальный сервер: 127.0.0.1:{port}")

    executable = tunnel.find_cloudflared()
    if not executable:
        print("cloudflared не найден, качаем (около 55 МБ)…")
        started = time.time()
        try:
            path = tunnel.download_cloudflared(
                lambda done, total: print(
                    f"\r  скачано {done / 1048576:.1f} МБ"
                    + (f" из {total / 1048576:.1f} МБ" if total else ""),
                    end="", flush=True)
            )
        except Exception as exc:
            print(f"\nОШИБКА загрузки: {exc}")
            return 1
        print(f"\n  готово за {time.time() - started:.0f} с: {path}")
        executable = str(path)

    print(f"cloudflared: {executable}")

    url_box: list[str] = []
    logs: list[str] = []

    def on_url(url):
        url_box.append(url)

    def on_log(line):
        logs.append(line)
        if line:
            print(f"  cloudflared: {line[:120]}")

    tunnel_object = tunnel.Tunnel(port, on_url=on_url, on_log=on_log)
    if not tunnel_object.start(executable):
        print("ОШИБКА: туннель не запустился")
        server.shutdown()
        return 1

    print("\nждём публичный адрес (до 60 с)…")
    deadline = time.time() + 60
    while time.time() < deadline and not url_box:
        time.sleep(1)
        print(".", end="", flush=True)
    print()

    if not url_box:
        print("ОШИБКА: публичный адрес не получен. Последние строки cloudflared:")
        for line in logs[-10:]:
            print(f"  {line}")
        tunnel_object.stop()
        server.shutdown()
        return 1

    public = url_box[0]
    print(f"публичный адрес: {public}")

    # Адрес выдаётся сразу, но туннель ещё должен зарегистрироваться
    # на стороне Cloudflare — без этого запросы получают 530.
    print("ждём регистрации туннеля на стороне Cloudflare…")
    deadline = time.time() + 60
    while time.time() < deadline:
        if any("Registered tunnel connection" in line for line in logs):
            print("  туннель зарегистрирован")
            break
        time.sleep(1)
    else:
        print("  регистрация не подтверждена")

    time.sleep(5)

    print("\nпробуем достучаться снаружи (как телефон из мобильной сети)…")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    ok = False
    for attempt in range(1, 7):
        try:
            with opener.open(f"{public}/?t={TOKEN}", timeout=25) as response:
                payload = json.loads(response.read())
                print(f"  попытка {attempt}: HTTP {response.status} → {payload}")
                ok = response.status == 200
                break
        except urllib.error.HTTPError as exc:
            print(f"  попытка {attempt}: HTTP {exc.code} {exc.reason}")
            if exc.code == 403:
                ok = True  # сервер ответил — значит, путь работает
                break
            time.sleep(4)
        except Exception as exc:
            print(f"  попытка {attempt}: ошибка {exc}")
            time.sleep(4)

    tunnel_object.stop()
    server.shutdown()

    print("\n" + "=" * 60)
    if ok:
        print("ТУННЕЛЬ РАБОТАЕТ: публичный адрес отвечает снаружи")
        return 0
    print("ТУННЕЛЬ НЕ РАБОТАЕТ")
    return 1


if __name__ == "__main__":
    sys.exit(main())
