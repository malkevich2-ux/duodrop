"""Буфер обмена Windows: текст, картинка, файл.

Работа идёт напрямую через WinAPI (ctypes) — без pywin32, чтобы не
тянуть лишнюю зависимость в сборку .exe.

Поддерживаются три формата:
  * CF_UNICODETEXT — текст (пароль, ссылка, трек-номер);
  * CF_DIB — картинка, чтобы Ctrl+V работал в Word, Telegram, Photoshop;
  * CF_HDROP — сам файл, чтобы его можно было вставить в папку.

Содержимое буфера переживает закрытие программы: системный буфер
принадлежит Windows, а не окну Tk.
"""

from __future__ import annotations

import ctypes
import os
import struct
import time
from ctypes import wintypes
from pathlib import Path

IS_WINDOWS = os.name == "nt"

CF_TEXT = 1
CF_BITMAP = 2
CF_DIB = 8
CF_UNICODETEXT = 13
CF_HDROP = 15

GMEM_MOVEABLE = 0x0002
GMEM_ZEROINIT = 0x0040

# Структура DROPFILES: смещение файлов, точка, два флага.
_DROPFILE_HEADER = struct.Struct("<IiiHHHH")

if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    # Прототипы обязательны: иначе 64-битный HGLOBAL обрежется до 32 бит
    # и программа упадёт с ACCESS_VIOLATION.
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_bool
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_bool
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.CloseClipboard.restype = ctypes.c_bool
    user32.CloseClipboard.argtypes = []
    user32.EmptyClipboard.restype = ctypes.c_bool
    user32.EmptyClipboard.argtypes = []
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.GetClipboardData.argtypes = [ctypes.c_uint]
else:  # pragma: no cover — программа рассчитана на Windows
    user32 = kernel32 = None


class ClipboardError(RuntimeError):
    """Не удалось положить данные в буфер обмена."""


def _require_windows():
    if not IS_WINDOWS:
        raise ClipboardError("Буфер обмена доступен только в Windows")


def _global_alloc(size: int) -> int:
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, size)
    if not handle:
        raise ClipboardError(ctypes.get_last_error())
    return handle


def _write_memory(handle: int, payload: bytes) -> None:
    """Копирует данные в выделенный глобальный блок памяти."""
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        raise ClipboardError(ctypes.get_last_error())
    try:
        ctypes.memmove(pointer, payload, len(payload))
    finally:
        kernel32.GlobalUnlock(handle)


def _open_clipboard(retries: int = 5) -> int:
    """Открывает буфер обмена с повторами.

    Буфер Windows в каждый момент держит кто-то один: если сейчас им
    владеет другая программа, OpenClipboard вернёт ошибку. Несколько
    попыток с паузой обычно решают дело.
    """
    _require_windows()
    for attempt in range(retries):
        if user32.OpenClipboard(None):
            return attempt
        time.sleep(0.05 * (attempt + 1))
    raise ClipboardError(ctypes.get_last_error())


def _set_bytes(fmt: int, payload: bytes) -> None:
    _require_windows()
    handle = _global_alloc(len(payload))
    try:
        _write_memory(handle, payload)
    except Exception:
        kernel32.GlobalFree(handle)
        raise
    try:
        _open_clipboard()
    except Exception:
        kernel32.GlobalFree(handle)
        raise
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(fmt, handle):
            kernel32.GlobalFree(handle)
            raise ClipboardError(ctypes.get_last_error())
    finally:
        user32.CloseClipboard()


def _set_text(value: str) -> None:
    _require_windows()
    buffer = ctypes.create_unicode_buffer(value)
    size = ctypes.sizeof(buffer)
    handle = _global_alloc(size)
    try:
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            raise ClipboardError(ctypes.get_last_error())
        try:
            ctypes.memmove(pointer, buffer, size)
        finally:
            kernel32.GlobalUnlock(handle)
    except Exception:
        kernel32.GlobalFree(handle)
        raise
    try:
        _open_clipboard()
    except Exception:
        kernel32.GlobalFree(handle)
        raise
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            raise ClipboardError(ctypes.get_last_error())
    finally:
        user32.CloseClipboard()


def copy_text(text: str) -> bool:
    """Кладёт текст в буфер обмена."""
    if not IS_WINDOWS:
        return False
    if text is None:
        return False
    _set_text(str(text))
    return True


def _dib_payload(image) -> bytes:
    """Собирает DIB для CF_DIB: заголовок + строки снизу вверх, BGR."""
    if image.mode != "RGB":
        image = image.convert("RGB")
    width, height = image.size
    stride = width * 3
    raw = image.tobytes("raw", "BGR")
    rows = b"".join(
        raw[y * stride:(y + 1) * stride] for y in range(height - 1, -1, -1)
    )
    header = struct.pack(
        "<IiiHHIIiiII",
        40,             # biSize
        width,          # biWidth
        height,         # biHeight
        1,              # biPlanes
        24,             # biBitCount
        0,              # biCompression (BI_RGB)
        len(rows),      # biSizeImage
        0, 0, 0, 0,     # разрешение и палитра
    )
    return header + rows


def copy_image(image) -> bool:
    """Кладёт картинку (объект PIL) в буфер обмена как CF_DIB."""
    if not IS_WINDOWS:
        return False
    _set_bytes(CF_DIB, _dib_payload(image))
    return True


def copy_image_file(path) -> bool:
    """Кладёт картинку из файла в буфер обмена.

    HEIC тоже подходит — его умеет открыть pillow-heif.
    """
    if not IS_WINDOWS:
        return False
    from PIL import Image, ImageOps

    with Image.open(Path(path)) as img:
        img = ImageOps.exif_transpose(img)
        payload = _dib_payload(img.convert("RGB"))
    _set_bytes(CF_DIB, payload)
    return True


def copy_files(paths) -> bool:
    """Кладёт файлы в буфер обмена (CF_HDROP) — их можно вставить в папку."""
    if not IS_WINDOWS:
        return False
    items = [str(p) for p in paths if p]
    if not items:
        return False
    text = "".join(item + "\0" for item in items) + "\0"
    payload = _DROPFILE_HEADER.pack(0, 0, 0, 0, 0, 1) + text.encode("utf-16-le")
    _set_bytes(CF_HDROP, payload)
    return True


def read_text() -> str:
    """Читает текст из буфера — нужно для проверок."""
    _require_windows()
    _open_clipboard()
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            return ctypes.c_wchar_p(pointer).value or ""
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def has_image() -> bool:
    """Есть ли в буфере картинка."""
    if not IS_WINDOWS:
        return False
    _open_clipboard()
    try:
        return bool(user32.GetClipboardData(CF_DIB))
    finally:
        user32.CloseClipboard()
