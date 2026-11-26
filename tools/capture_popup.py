"""Снимает всплывающее окно программы (например «О программе»).

Ищет окно процесса, отличное от главного, и снимает его.

Запуск:
    py tools\\capture_popup.py <PID> [путь_к_файлу]
"""

from __future__ import annotations

import ctypes
import importlib.util
import sys
from ctypes import wintypes
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent


def load_smoke_module():
    path = PROJECT / "tools" / "smoke_gui.py"
    spec = importlib.util.spec_from_file_location("smoke_gui", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def find_popup(smoke, pid: int, main_hwnd: int) -> tuple[int, str]:
    """Ищет окно процесса, кроме главного (консольные окна пропускаем)."""
    user32 = ctypes.windll.user32
    found: list[tuple[int, str]] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and hwnd != main_hwnd and user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            title = buffer.value
            # Консольное окно Python тоже принадлежит процессу — не оно.
            if title.startswith("Photodrop"):
                found.append((hwnd, title))
        return True

    user32.EnumWindows(callback_type(callback), 0)
    return found[0] if found else (0, "")


def main() -> int:
    if len(sys.argv) < 2:
        print("Укажите PID процесса")
        return 2
    pid = int(sys.argv[1])
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else PROJECT / "docs" / "screenshot_about.png"

    smoke = load_smoke_module()
    main_hwnd = smoke.find_window_handle(pid)
    hwnd, title = find_popup(smoke, pid, main_hwnd)
    if not hwnd:
        print("Всплывающее окно не найдено")
        return 1

    print(f"окно: {title!r}")
    if not smoke.capture_window_via_printwindow(hwnd, target):
        print("Не удалось снять окно")
        return 1

    from PIL import Image

    with Image.open(target) as image:
        print(f"Снимок сохранён: {target} ({image.width}x{image.height})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
