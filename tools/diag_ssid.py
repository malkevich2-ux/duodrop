"""Диагностика определения имени Wi-Fi сети.

Показывает, на каком шаге теряется результат: открытие дескриптора,
перечисление интерфейсов, состояние подключения или сам запрос
текущего соединения.

Запуск:
    py tools\\diag_ssid.py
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

WLAN_OPCODE_CURRENT_CONNECTION = 7


class WlanInterfaceInfo(ctypes.Structure):
    _fields_ = [
        ("InterfaceGuid", ctypes.c_byte * 16),
        ("strInterfaceDescription", ctypes.c_wchar * 256),
        ("isState", ctypes.c_uint),
    ]


def main():
    wlanapi = ctypes.WinDLL("wlanapi.dll")
    print("wlanapi.dll загружена")

    wlanapi.WlanOpenHandle.argtypes = [
        wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.POINTER(wintypes.HANDLE), ctypes.POINTER(wintypes.DWORD),
    ]
    wlanapi.WlanEnumInterfaces.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD),
    ]
    wlanapi.WlanQueryInterface.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_int,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(ctypes.c_int),
    ]

    client = wintypes.HANDLE()
    negotiated = wintypes.DWORD()
    code = wlanapi.WlanOpenHandle(2, None, None, ctypes.byref(client), ctypes.byref(negotiated))
    print(f"WlanOpenHandle -> {code}, negotiated={negotiated.value}")
    if code != 0:
        return 1

    interface_list = ctypes.c_void_p()
    count = wintypes.DWORD()
    code = wlanapi.WlanEnumInterfaces(client, ctypes.byref(interface_list), ctypes.byref(count))
    print(f"WlanEnumInterfaces -> {code}, интерфейсов={count.value}")
    if code != 0:
        return 1

    item_size = ctypes.sizeof(WlanInterfaceInfo)
    print(f"размер WLAN_INTERFACE_INFO = {item_size}")
    raw = ctypes.string_at(interface_list, 8 + count.value * item_size)

    for index in range(count.value):
        start = 8 + index * item_size
        info = WlanInterfaceInfo.from_buffer_copy(raw[start : start + item_size])
        print(f"\nинтерфейс {index}: {info.strInterfaceDescription!r} state={info.isState}")

        data = ctypes.c_void_p()
        data_size = wintypes.DWORD()
        value_type = ctypes.c_int()
        code = wlanapi.WlanQueryInterface(
            client, ctypes.byref(info), WLAN_OPCODE_CURRENT_CONNECTION,
            ctypes.byref(data), ctypes.byref(data_size), ctypes.byref(value_type),
        )
        print(f"  WlanQueryInterface(current_connection) -> {code}, size={data_size.value}")
        if code == 0 and data_size.value:
            payload = ctypes.string_at(data, data_size.value)
            print(f"  первые 48 байт: {payload[:48].hex(' ')}")
            ssid_len = int.from_bytes(payload[4:8], "little")
            print(f"  длина SSID={ssid_len}, байты={payload[8:8 + ssid_len]!r}")
        if data:
            wlanapi.WlanFreeMemory(data)

    wlanapi.WlanFreeMemory(interface_list)
    wlanapi.WlanCloseHandle(client, None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
