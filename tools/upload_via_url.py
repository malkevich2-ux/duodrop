"""Отправляет файл на публичный адрес Photodrop — как это сделал бы телефон.

Нужен, чтобы проверить интернет-режим end-to-end без телефона: файл уходит
по multipart-запросу на публичную ссылку (с токеном), а в окне программы
должен появиться в списке «Ожидают подтверждения».

Запуск:
    py tools\\upload_via_url.py <публичная_ссылка> <файл>

Пример:
    py tools\\upload_via_url.py "https://xxx.trycloudflare.com?t=ТОКЕН" фото.jpg
"""

from __future__ import annotations

import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

# Прокси на этом компьютере указывает на несуществующий адрес — обходим его.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def build_multipart(field_name: str, filename: str, content: bytes,
                    content_type: str) -> tuple[bytes, str]:
    """Собирает тело multipart-запроса и его границу."""
    boundary = "----Photodrop" + uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return head + content + tail, boundary


def main() -> int:
    if len(sys.argv) < 3:
        print("Укажите публичную ссылку и файл для отправки")
        return 2

    link = sys.argv[1].strip()
    path = Path(sys.argv[2])
    if not path.is_file():
        print(f"Файл не найден: {path}")
        return 1

    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    body, boundary = build_multipart("file", path.name, path.read_bytes(), content_type)
    # Путь добавляем ДО query-строки, иначе токен из ссылки окажется
    # в неверном месте и сервер ответит «bad_token».
    parts = urllib.parse.urlsplit(link)
    endpoint = urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, parts.path.rstrip("/") + "/api/upload",
         parts.query, parts.fragment)
    )
    request = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "PhotodropTest/1.0",
        },
        method="POST",
    )
    try:
        with OPENER.open(request, timeout=60) as response:
            body_text = response.read().decode("utf-8", "replace")
            print(f"HTTP {response.status}: {body_text}")
            return 0 if response.status == 200 else 1
    except urllib.error.HTTPError as error:
        print(f"HTTP {error.code}: {error.read().decode('utf-8', 'replace')}")
        return 1
    except OSError as error:
        print(f"Ошибка связи: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
