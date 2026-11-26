"""Живая проверка работающей программы через публичный адрес туннеля.

Отправляет файл снаружи (как телефон из мобильной сети), проверяет, что
он появился в очереди подтверждения на ПК, и отклоняет его — мусор не остаётся.

Запуск:
    py tools\\verify_live.py <хост> <токен> [локальный_порт]
"""

from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.request

from PIL import Image

BOUNDARY = "----pdVerify"


def request(opener, url, data=None, content_type=""):
    req = urllib.request.Request(url, data=data)
    if data is not None:
        req.add_header("Content-Type", content_type)
    try:
        with opener.open(req, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def main() -> int:
    if len(sys.argv) < 3:
        print("Укажите хост туннеля и токен")
        return 2

    host = sys.argv[1]
    token = sys.argv[2]
    port = sys.argv[3] if len(sys.argv) > 3 else "8767"

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    image = Image.new("RGB", (900, 600), (20, 120, 90))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    photo = buffer.getvalue()

    body = b"".join([
        f"--{BOUNDARY}\r\n".encode(),
        b'Content-Disposition: form-data; name="file"; filename="IMG_20261122_233000.jpg"\r\n',
        b"Content-Type: image/jpeg\r\n\r\n",
        photo,
        b"\r\n",
        f"--{BOUNDARY}--\r\n".encode(),
    ])

    status, raw = request(
        opener,
        f"https://{host}/api/upload?t={token}",
        body,
        f"multipart/form-data; boundary={BOUNDARY}",
    )
    upload = json.loads(raw) if status == 200 else {}
    file_id = upload.get("id", "")
    print(f"загрузка снаружи: HTTP {status} | id: {file_id}")

    status, raw = request(opener, f"http://127.0.0.1:{port}/api/pending?t={token}")
    items = json.loads(raw).get("items", [])
    print(f"в очереди на ПК: {len(items)} | файл виден: "
          f"{any(item.get('id') == file_id for item in items)}")

    status, raw = request(
        opener,
        f"http://127.0.0.1:{port}/api/decision?t={token}",
        json.dumps({"id": file_id, "action": "reject"}).encode(),
        "application/json",
    )
    print(f"отклонение: HTTP {status} | {json.loads(raw).get('status')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
