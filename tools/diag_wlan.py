"""Подбор корректного вызова WlanOpenHandle.

Пробуем разные варианты передачи параметров и смотрим код возврата.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


def variant(label: str, func):
    try:
        code = func()
        print(f"{label}: код={code}")
    except Exception as exc:
        print(f"{label}: исключение {exc!r}")


def main():
    wlanapi = ctypes.WinDLL("wlanapi.dll")

    # 1. Без объявления сигнатур.
    def v1():
        handle = wintypes.HANDLE()
        version = wintypes.DWORD()
        return wlanapi.WlanOpenHandle(2, None, None, ctypes.byref(handle), ctypes.byref(version))

    variant("1 без argtypes", v1)

    # 2. argtypes с указателями на c_void_p.
    def v2():
        wlanapi.WlanOpenHandle.argtypes = [
            wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD),
        ]
        handle = ctypes.c_void_p()
        version = wintypes.DWORD()
        return wlanapi.WlanOpenHandle(2, None, None, ctypes.byref(handle), ctypes.byref(version))

    variant("2 POINTER(c_void_p)", v2)

    # 3. Версия клиента 0.
    def v3():
        handle = ctypes.c_void_p()
        version = wintypes.DWORD()
        return wlanapi.WlanOpenHandle(0, None, None, ctypes.byref(handle), ctypes.byref(version))

    variant("3 версия клиента 0", v3)

    # 4. Через WlanOpenHandle2 (Windows 10+).
    def v4():
        try:
            open2 = wlanapi.WlanOpenHandle2
        except AttributeError:
            return "нет WlanOpenHandle2"
        handle = ctypes.c_void_p()
        version = wintypes.DWORD()
        return open2(2, None, None, ctypes.byref(handle), ctypes.byref(version))

    variant("4 WlanOpenHandle2", v4)

    # 5. Проверка: обёртка WlanApi через COM-подобный вызов с клиентом 2,
    #    но с явными NULL вместо None.
    def v5():
        handle = ctypes.c_void_p()
        version = wintypes.DWORD()
        null = ctypes.c_void_p(0)
        return wlanapi.WlanOpenHandle(2, null, null, ctypes.byref(handle), ctypes.byref(version))

    variant("5 явные NULL", v5)

    return 0


if __name__ == "__main__":
    sys.exit(main())
