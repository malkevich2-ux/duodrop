"""Сквозная проверка интернет-режима: туннель + настоящая программа.

Запускает Photodrop с включённым туннелем, дожидается публичного
адреса и проверяет, что снаружи (как из мобильной сети телефона)
отдаётся страница программы и принимается файл.

Запуск:
    py tools\\test_gui_tunnel.py
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

TOKEN = "TESTGUITUNNEL1234"
PORT = 8790
BOUNDARY = "----photodropGuiTunnel"
failures: list[str] = []


def check(condition: bool, message: str):
    mark = "OK  " if condition else "СБОЙ"
    print(f"[{mark}] {message}")
    if not condition:
        failures.append(message)


def request(url: str, data: bytes | None = None, content_type: str = "") -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=data)
    if data is not None:
        req.add_header("Content-Type", content_type)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except Exception as exc:
        return 0, f"ОШИБКА: {exc}".encode()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    print("=" * 60)
    print("Проверка интернет-режима Photodrop")
    print("=" * 60)

    env = dict(os.environ)
    env["PHOTODROP_TOKEN"] = TOKEN
    env["PHOTODROP_PORT"] = str(PORT)
    env["PHOTODROP_AUTO_TUNNEL"] = "1"

    process = subprocess.Popen(
        [sys.executable, "photodrop.py"],
        cwd=str(PROJECT), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )

    try:
        print("\n1. Ждём локальный сервер")
        base = f"http://127.0.0.1:{PORT}"
        public = ""
        deadline = time.time() + 90
        while time.time() < deadline:
            try:
                status, raw = request(f"{base}/api/tunnel?t={TOKEN}")
                if status == 200:
                    data = json.loads(raw)
                    if data.get("ready") and data.get("url"):
                        public = data["url"]
                        break
            except Exception:
                pass
            time.sleep(2)
        check(bool(public), f"туннель поднялся: {public or 'нет'}")
        if not public:
            return 1

        print("\n2. Проверяем страницу снаружи (как телефон из мобильной сети)")
        # DNS-запись поддомена появляется не сразу после регистрации
        # туннеля, поэтому ждём и сбрасываем кэш Windows.
        time.sleep(5)
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True, timeout=30)

        status = 0
        body = b""
        for attempt in range(1, 11):
            try:
                status, body = request(f"{public}/?t={TOKEN}")
                break
            except Exception as exc:
                print(f"  попытка {attempt}: {str(exc)[:60]}")
                time.sleep(3)
        check(status == 200, f"страница отдалась: HTTP {status}")
        check(b"Photodrop" in body, "в ответе страница программы")
        check(TOKEN.encode() in body, "токен подставлен в страницу")

        print("\n3. Отправляем файл через публичный адрес")
        payload = b"\xff\xd8\xff" + b"photo-through-internet" * 100
        multipart = b"".join([
            f"--{BOUNDARY}\r\n".encode(),
            b'Content-Disposition: form-data; name="file"; filename="IMG_internet.jpg"\r\n',
            b"Content-Type: image/jpeg\r\n\r\n",
            payload,
            b"\r\n",
            f"--{BOUNDARY}--\r\n".encode(),
        ])
        status, raw = request(
            f"{public}/api/upload?t={TOKEN}", multipart,
            f"multipart/form-data; boundary={BOUNDARY}",
        )
        check(status == 200, f"файл принят через интернет: HTTP {status}")
        data = json.loads(raw) if status == 200 else {}
        file_id = data.get("id", "")

        print("\n4. Проверяем, что файл виден в очереди программы")
        status, raw = request(f"{base}/api/pending?t={TOKEN}")
        items = json.loads(raw).get("items", [])
        check(any(item.get("id") == file_id for item in items),
              "файл появился в очереди подтверждения на ПК")

        print("\n5. Подтверждаем сохранение")
        decision = json.dumps({"id": file_id, "action": "save"}).encode()
        status, raw = request(f"{base}/api/decision?t={TOKEN}", decision, "application/json")
        check(json.loads(raw).get("status") == "saved", "файл сохранён")

        status, raw = request(f"{public}/api/status?t={TOKEN}&id={file_id}")
        check(json.loads(raw).get("status") == "saved",
              "телефон снаружи видит статус «сохранено»")

        print("\n6. Закрываем программу")
    finally:
        try:
            process.terminate()
            process.wait(timeout=10)
        except Exception:
            pass
        output = ""
        if process.stdout:
            try:
                output = process.stdout.read() or ""
            except Exception:
                output = ""
        if output.strip():
            tail = output.strip().splitlines()[-12:]
            print("\nвывод программы (хвост):")
            for line in tail:
                print(f"  {line}")

    print("\n" + "=" * 60)
    if failures:
        print(f"ПРОВАЛЕНО проверок: {len(failures)}")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("ИНТЕРНЕТ-РЕЖИМ РАБОТАЕТ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
