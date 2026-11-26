"""Сквозная проверка на своём компьютере.

Поднимает настоящее окно программы, отправляет снимок так, как это
делает телефон, делает скриншот окна и проверяет, что файл оказался
в папке назначения.

Запуск:
    py tools\\smoke_gui.py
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
import ctypes
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageGrab

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

# Чтобы русский текст в консоли не превращался в кракозябры.
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import storage  # noqa: E402
import i18n  # noqa: E402

TOKEN = "TESTTOKEN12345678"
PORT = 8788
TARGET = Path(os.environ.get("TEMP", ".")) / "photodrop_smoke" / "Фото_проверка"
SHOT_DIR = PROJECT / "docs"
SHOT = SHOT_DIR / "screenshot.png"
BOUNDARY = "----photodropSmoke"
# Заголовок окна зависит от выбранного языка — ищем любой из них.
WINDOW_TITLES = {i18n.gui("window_title", lang) for lang in i18n.LANGUAGES}

failures: list[str] = []


def check(condition: bool, message: str):
    """Записывает результат проверки."""
    mark = "OK  " if condition else "СБОЙ"
    print(f"[{mark}] {message}")
    if not condition:
        failures.append(message)


def make_test_photo() -> bytes:
    """Готовит JPEG с EXIF-поворотом — как снимок с телефона."""
    image = Image.new("RGB", (1200, 900), (32, 90, 160))
    exif = image.getexif()
    exif[274] = 6  # Orientation: поворот на 90 градусов
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif, quality=88)
    return buffer.getvalue()


def build_multipart(data: bytes, filename: str):
    body = b"".join([
        f"--{BOUNDARY}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        b"Content-Type: image/jpeg\r\n\r\n",
        data,
        b"\r\n",
        f"--{BOUNDARY}--\r\n".encode(),
    ])
    return body, f"multipart/form-data; boundary={BOUNDARY}"


def build_multipart_many(files: list[tuple[bytes, str]]):
    """Тело сразу с несколькими файлами — как шлёт телефон при отправке пачки."""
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


def request(path: str, data: bytes | None = None, content_type: str = "") -> tuple[int, bytes]:
    url = f"http://127.0.0.1:{PORT}{path}"
    request_obj = urllib.request.Request(url, data=data)
    if data is not None:
        request_obj.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(request_obj, timeout=10) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def wait_for_port(timeout: float = 25.0) -> bool:
    """Ждёт, пока сервер начнёт принимать соединения."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{PORT}/api/heartbeat?t={TOKEN}", timeout=2
            ):
                return True
        except Exception:
            time.sleep(0.4)
    return False


def find_window(pid: int | None = None) -> tuple[int, int, int, int] | None:
    """Ищет окно программы и возвращает его координаты.

    Если задан pid — ищется окно именно этого процесса: при нескольких
    запущенных экземплярах (например, рабочая программа и тестовая)
    иначе можно закрыть чужое окно.
    """
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    target = find_window_handle(pid)
    if not target:
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(target, ctypes.byref(rect)):
        return None
    return rect.left, rect.top, rect.right, rect.bottom


def find_window_handle(pid: int | None = None) -> int:
    """Ищет handle окна программы (по PID, если он задан)."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if buffer.value in WINDOW_TITLES:
                owner = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
                if pid is None or owner.value == pid:
                    found.append(hwnd)
                    return False
        return True

    user32.EnumWindows(callback_type(callback), 0)
    return found[0] if found else 0


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _BitmapInfo(ctypes.Structure):
    _fields_ = [("bmiHeader", _BitmapInfoHeader), ("bmiColors", wintypes.DWORD * 3)]


def capture_window_via_printwindow(hwnd: int, path: Path) -> bool:
    """Снимает окно напрямую, даже если оно перекрыто другим окном."""
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return False
    width = rect.right - rect.left
    height = rect.bottom - rect.top
    if width < 100 or height < 100:
        return False

    window_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    gdi32.SelectObject(mem_dc, bitmap)

    # PW_RENDERFULLCONTENT = 2: рисует и перекрытые части окна.
    rendered = user32.PrintWindow(hwnd, mem_dc, 2)

    info = _BitmapInfo()
    info.bmiHeader.biSize = ctypes.sizeof(_BitmapInfoHeader)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height  # сверху вниз
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    info.bmiHeader.biCompression = 0  # BI_RGB
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem_dc, bitmap, 0, height, buffer, ctypes.byref(info), 0)

    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(hwnd, window_dc)

    if not rendered:
        return False

    image = Image.frombuffer("RGB", (width, height), buffer, "raw", "BGRX", 0, 1)
    # Полностью чёрный кадр означает, что окно не отрисовалось.
    if image.getextrema()[0] == (0, 0):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return True


def capture_window(path: Path, pid: int | None = None) -> bool:
    """Делает скриншот окна программы."""
    import ctypes

    hwnd = find_window_handle(pid)
    if not hwnd:
        return False
    # Сначала поднимаем окно наверх, затем снимаем напрямую.
    ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)
    if capture_window_via_printwindow(hwnd, path):
        return True
    box = find_window(pid)
    if not box:
        return False
    left, top, right, bottom = box
    image = ImageGrab.grab(bbox=(left, top, right, bottom))
    image.save(path)
    return True


def list_window_titles() -> list[str]:
    """Перечисляет заголовки всех видимых окон — для диагностики."""
    import ctypes
    from ctypes import wintypes

    titles: list[str] = []
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            titles.append(buffer.value)
        return True

    user32.EnumWindows(callback_type(callback), 0)
    return titles


def main() -> int:
    print("=" * 60)
    print("Сквозная проверка Photodrop")
    print("=" * 60)

    # Чистим папку назначения от прошлых прогонов.
    if TARGET.exists():
        for item in TARGET.iterdir():
            item.unlink()
    TARGET.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env["PHOTODROP_TOKEN"] = TOKEN
    env["PHOTODROP_PORT"] = str(PORT)
    env["PHOTODROP_TARGET"] = str(TARGET)

    process = subprocess.Popen(
        [sys.executable, "photodrop.py"],
        cwd=str(PROJECT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    try:
        print("\n1. Запуск программы")
        check(wait_for_port(), f"сервер поднялся на порту {PORT}")

        print("\n2. Страница камеры")
        status, body = request(f"/?t={TOKEN}")
        check(status == 200, "страница открылась с токеном")
        check(b"Photodrop" in body, "на странице есть разметка")
        status, _ = request("/?t=WRONGTOKEN")
        check(status == 403, "без правильного токена страница не отдаётся")

        print("\n3. Отправка снимка, как с телефона")
        photo = make_test_photo()
        body, content_type = build_multipart(photo, "IMG_20261122_183000.jpg")
        status, raw = request(f"/api/upload?t={TOKEN}", body, content_type)
        check(status == 200, "файл принят сервером")
        upload = json.loads(raw) if status == 200 else {}
        file_id = upload.get("id", "")

        status, raw = request(f"/api/pending?t={TOKEN}")
        items = json.loads(raw).get("items", [])
        check(len(items) == 1, "файл появился в очереди подтверждения")
        check(not list(TARGET.iterdir()), "в папку назначения пока ничего не записано")

        print("\n4. Превью с учётом EXIF-поворота")
        pending_dir = Path(os.environ.get("APPDATA", "")) / "Photodrop" / "pending"
        # Ищем именно наш файл по идентификатору: в папке могут лежать
        # остатки прошлых прогонов.
        previews = [
            path for path in pending_dir.iterdir()
            if path.is_file() and path.stem == file_id
        ] if pending_dir.is_dir() else []
        check(bool(previews), "временный файл найден")
        if previews:
            data = storage.Storage.make_thumbnail(previews[0])
            check(data is not None, "превью построилось")
            if data:
                with Image.open(io.BytesIO(data)) as thumb:
                    width, height = thumb.size
                check(height > width, f"поворот EXIF учтён (превью {width}x{height}, портрет)")

        print("\n5. Скриншот окна")
        time.sleep(1.5)
        check(capture_window(SHOT, process.pid), f"окно снято: {SHOT}")

        print("\n6. Подтверждение сохранения")
        decision = json.dumps({"id": file_id, "action": "save"}).encode()
        status, raw = request(f"/api/decision?t={TOKEN}", decision, "application/json")
        check(status == 200, "решение принято")
        check(json.loads(raw).get("status") == "saved", "файл помечен как сохранённый")

        time.sleep(0.8)
        saved = list(TARGET.iterdir())
        check(len(saved) == 1, "файл появился в папке назначения")
        if saved:
            check(saved[0].read_bytes() == photo, "содержимое файла не изменилось")

        status, raw = request(f"/api/status?t={TOKEN}&id={file_id}")
        check(json.loads(raw).get("status") == "saved", "телефон увидит статус «сохранено»")

        print("\n7. Пакетная отправка нескольких фото")
        batch = [
            (make_test_photo(), "IMG_20261122_190001.jpg"),
            (make_test_photo(), "IMG_20261122_190002.jpg"),
            (make_test_photo(), "IMG_20261122_190003.jpg"),
        ]
        body, content_type = build_multipart_many(batch)
        status, raw = request(f"/api/upload?t={TOKEN}", body, content_type)
        check(status == 200, "пачка из трёх фото принята одним запросом")
        uploaded = json.loads(raw)
        check(uploaded.get("count") == 3, f"сервер принял {uploaded.get('count')} файла")
        check(len(uploaded.get("ids", [])) == 3, "у каждого файла свой идентификатор")

        status, raw = request(f"/api/pending?t={TOKEN}")
        pending = json.loads(raw).get("items", [])
        check(len(pending) == 3, "в очереди подтверждения три снимка")

        # Ждём, чтобы окно на ПК показало все три (очередь обновляется).
        time.sleep(1.2)
        check(capture_window(SHOT, process.pid), f"окно снято с очередью: {SHOT}")

        decision = json.dumps({"action": "save_all"}).encode()
        status, raw = request(f"/api/decision?t={TOKEN}", decision, "application/json")
        check(json.loads(raw).get("count") == 3, "«Сохранить всё» сохранило три файла")

        time.sleep(0.8)
        saved = sorted(p.name for p in TARGET.iterdir())
        check(len(saved) == 4, f"в папке четыре файла (1 + пачка из 3): {saved}")
        check(
            set(saved) == {
                "IMG_20261122_183000.jpg",
                "IMG_20261122_190001.jpg",
                "IMG_20261122_190002.jpg",
                "IMG_20261122_190003.jpg",
            },
            "сохранились все четыре снимка с исходными именами",
        )

        for file_id_ in uploaded.get("ids", []):
            status, raw = request(f"/api/status?t={TOKEN}&id={file_id_}")
            check(json.loads(raw).get("status") == "saved",
                  "по каждому файлу пачки виден статус «сохранено»")

    finally:
        print("\n8. Завершение")
        import ctypes

        hwnd = find_window_handle(process.pid)
        print(f"   ищем окно программы -> hwnd={hwnd}")
        print(f"   видимые окна: {list_window_titles()}")
        if hwnd:
            ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        try:
            process.wait(timeout=10)
            check(process.returncode == 0, "программа закрылась штатно")
        except subprocess.TimeoutExpired:
            process.terminate()
            check(False, "программа не закрылась по WM_CLOSE")

        output = ""
        if process.stdout:
            output = process.stdout.read()
        if output.strip():
            print("\nВывод программы:")
            print(output[:3000])

    print("\n" + "=" * 60)
    if failures:
        print(f"ПРОВАЛЕНО проверок: {len(failures)}")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
