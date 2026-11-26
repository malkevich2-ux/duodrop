"""Кликает по координате внутри окна Photodrop (по PID процесса).

Нужно для проверки интернет-режима на уже запущенной у пользователя
программе: кнопки Tkinter не являются отдельными окнами Windows,
поэтому кликаем настоящей мышью по экранным координатам.

PostMessage до Tk доходит плохо (событие не маршрутизируется в виджет),
поэтому окно сначала активируется, а затем кликает настоящая мышь.

Запуск:
    py tools\\click_window.py <PID> <X> <Y> [popup]

X, Y — координаты внутри окна (как на снимке окна).
"""

from __future__ import annotations

import ctypes
import importlib.util
import sys
import time
from ctypes import wintypes
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent


def load_smoke_module():
    path = PROJECT / "tools" / "smoke_gui.py"
    spec = importlib.util.spec_from_file_location("smoke_gui", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_capture_popup_module():
    path = PROJECT / "tools" / "capture_popup.py"
    spec = importlib.util.spec_from_file_location("capture_popup", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def activate(hwnd: int) -> None:
    """Делает окно активным.

    SetForegroundWindow из фонового процесса игнорируется, поэтому
    присоединяем поток ввода к потоку окна.
    """
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    current = kernel32.GetCurrentThreadId()
    target = user32.GetWindowThreadProcessId(hwnd, None)
    user32.AttachThreadInput(current, target, True)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    user32.SetFocus(hwnd)
    user32.AttachThreadInput(current, target, False)

    # Если окно всё ещё не наверху (Windows не даёт перехватить фокус),
    # делаем его самым верхним. Topmost держится до конца клика —
    # снимем в restore_topmost().
    set_topmost(hwnd, True)
    time.sleep(0.5)


def set_topmost(hwnd: int, on: bool) -> None:
    """Временно ставит окно поверх других (или снимает это)."""
    user32 = ctypes.windll.user32
    flags = 0x0001 | 0x0002 | 0x0040  # NOSIZE | NOMOVE | SHOWWINDOW
    insert_after = -1 if on else -2  # HWND_TOPMOST / HWND_NOTOPMOST
    user32.SetWindowPos(hwnd, insert_after, 0, 0, 0, 0, flags)
    time.sleep(0.3)


def post_click(hwnd: int, screen_x: int, screen_y: int) -> bool:
    """Шлёт окну сообщение о нажатии (без движения курсора)."""
    user32 = ctypes.windll.user32
    point = wintypes.POINT(screen_x, screen_y)
    user32.ScreenToClient(hwnd, ctypes.byref(point))
    lparam = (point.y << 16) | (point.x & 0xFFFF)
    user32.PostMessageW(hwnd, 0x0201, 0x0001, lparam)  # WM_LBUTTONDOWN
    time.sleep(0.08)
    user32.PostMessageW(hwnd, 0x0202, 0x0000, lparam)  # WM_LBUTTONUP
    time.sleep(0.3)
    return True


def main() -> int:
    if len(sys.argv) < 4:
        print("Укажите PID и координаты X, Y внутри окна")
        return 2

    pid = int(sys.argv[1])
    offset_x = int(sys.argv[2])
    offset_y = int(sys.argv[3])
    target = sys.argv[4] if len(sys.argv) > 4 else "main"

    smoke = load_smoke_module()
    hwnd = smoke.find_window_handle(pid)
    if target == "popup":
        popup = load_capture_popup_module()
        hwnd, title = popup.find_popup(smoke, pid, hwnd)
        if not hwnd:
            print("Всплывающее окно не найдено")
            return 1
        print(f"всплывающее окно: {title!r}")
    if not hwnd:
        print("Окно не найдено")
        return 1

    user32 = ctypes.windll.user32
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        print("Не удалось получить размеры окна")
        return 1

    screen_x = rect.left + offset_x
    screen_y = rect.top + offset_y

    # Сначала поднимаем окно: пока оно не наверху, точка может попасть
    # в чужое окно (браузер, проводник) и клик ушёл бы не туда.
    activate(hwnd)

    # Безопасность: кликаем только если в этой точке действительно наше
    # окно — иначе можно попасть в чужое приложение пользователя.
    user32 = ctypes.windll.user32
    top = user32.WindowFromPoint(wintypes.POINT(screen_x, screen_y))
    owner = wintypes.DWORD()
    user32.GetWindowThreadProcessId(top, ctypes.byref(owner))
    if owner.value != pid:
        # Окно перекрыто чужим (браузер, проводник). Мышь сюда бить нельзя
        # — это чужое приложение, и его окно может быть запущено с
        # повышенными правами, тогда наше окно не поднять поверх него.
        # Поэтому на секунду сворачиваем чужое окно, делаем клик и
        # возвращаем окно как было.
        if top:
            u = ctypes.windll.user32
            u.ShowWindow(top, 6)  # SW_MINIMIZE
            time.sleep(0.5)
            activate(hwnd)
            new_top = u.WindowFromPoint(wintypes.POINT(screen_x, screen_y))
            new_owner = wintypes.DWORD()
            u.GetWindowThreadProcessId(new_top, ctypes.byref(new_owner))
            if new_owner.value == pid:
                u.SetCursorPos(screen_x, screen_y)
                time.sleep(0.2)
                u.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
                time.sleep(0.08)
                u.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
                time.sleep(0.4)
                set_topmost(hwnd, False)
                u.ShowWindow(top, 9)  # SW_RESTORE
                print(f"клик выполнен (чужое окно PID {owner.value} было свёрнуто на секунду)")
                return 0
            u.ShowWindow(top, 9)  # SW_RESTORE
        print(f"Точка ({screen_x},{screen_y}) принадлежит чужому окну (PID {owner.value}) — клик отменён")
        set_topmost(hwnd, False)
        return 1

    user32.SetCursorPos(screen_x, screen_y)
    time.sleep(0.3)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(0.08)
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
    time.sleep(0.4)
    set_topmost(hwnd, False)

    print(f"окно: {rect.left},{rect.top} — {rect.right},{rect.bottom}")
    print(f"клик по экрану: {screen_x},{screen_y}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
