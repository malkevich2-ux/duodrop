"""Переключает язык в окне DuoDrop (по PID процесса).

Кликает по списку языка и листает его стрелками, пока заголовок окна
не станет нужным. Так проверяется настоящий переключатель, а не подмена
текста в коде.

Запуск:
    py tools\\lang_switch.py <PID> <ru|en|zh> <смещение_X> <смещение_Y>
"""

from __future__ import annotations

import ctypes
import importlib.util
import sys
import time
from ctypes import wintypes
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent

VK_DOWN = 0x28
VK_UP = 0x26
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B

EXPECTED = {
    "ru": "DuoDrop — файлы с телефона и на телефон",
    "en": "DuoDrop — files to and from your phone",
    "zh": "DuoDrop — 手机与电脑互传文件",
}


def load_smoke_module():
    path = PROJECT / "tools" / "smoke_gui.py"
    spec = importlib.util.spec_from_file_location("smoke_gui", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def press(user32, key: int):
    """Нажимает и отпускает клавишу."""
    user32.keybd_event(key, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(key, 0, 0x0002, 0)  # KEYEVENTF_KEYUP
    time.sleep(0.25)


def window_title(hwnd: int) -> str:
    """Читает заголовок окна."""
    length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    ctypes.windll.user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def main() -> int:
    if len(sys.argv) < 5:
        print("Укажите PID, язык (ru|en|zh) и координаты списка внутри окна")
        return 2

    pid = int(sys.argv[1])
    language = sys.argv[2]
    offset_x = int(sys.argv[3])
    offset_y = int(sys.argv[4])

    smoke = load_smoke_module()
    hwnd = smoke.find_window_handle(pid)
    if not hwnd:
        print("Окно не найдено")
        return 1

    user32 = ctypes.windll.user32
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.5)

    # Открываем список языков и закрываем его: дальше стрелки меняют
    # выбранный язык напрямую.
    user32.SetCursorPos(rect.left + offset_x, rect.top + offset_y)
    time.sleep(0.2)
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.4)
    press(user32, VK_ESCAPE)

    wanted = EXPECTED[language]
    for _ in range(8):
        if window_title(hwnd) == wanted:
            print(f"язык переключён: {language}")
            print(f"заголовок окна: {window_title(hwnd)}")
            return 0
        press(user32, VK_DOWN)
        current = window_title(hwnd)
        print(f"  текущий заголовок: {current}")
        if current == wanted:
            print(f"язык переключён: {language}")
            return 0

    print(f"Не удалось переключить язык на {language}")
    print(f"заголовок окна: {window_title(hwnd)}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
