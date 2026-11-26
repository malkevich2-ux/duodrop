"""Генерация QR-кода и определение имени Wi-Fi сети.

QR строится библиотекой qrcode, имя сети берётся напрямую из
wlanapi.dll: оболочка netsh на Windows 11 требует включённую
геолокацию и отдаёт «Access is denied», а прямой вызов Win32 API
работает без неё. Если достать SSID не удалось, программа просто
покажет вместо него IP-адрес.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import socket
import struct
import subprocess
from ctypes import wintypes

import qrcode
from qrcode.constants import ERROR_CORRECT_M

# Идентификаторы операций WLAN API.
WLAN_OPCODE_CURRENT_CONNECTION = 7


def build_qr_image(url: str, box_size: int = 8, border: int = 3):
    """Строит изображение QR-кода по адресу страницы."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(url)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB")


# ----------------------------------------------------------------------
# Имя текущей Wi-Fi сети
# ----------------------------------------------------------------------
class _WlanInterfaceInfo(ctypes.Structure):
    """WLAN_INTERFACE_INFO: GUID + описание + состояние."""

    _fields_ = [
        ("InterfaceGuid", ctypes.c_byte * 16),
        ("strInterfaceDescription", ctypes.c_wchar * 256),
        ("isState", ctypes.c_uint),
    ]


def _decode_ssid_from_connection(buffer: bytes) -> str | None:
    """Достаёт SSID из буфера WLAN_CONNECTION_ATTRIBUTES.

    Смещение 4 — длина SSID, смещение 8 — сами байты имени.
    """
    if len(buffer) < 40:
        return None
    ssid_len = struct.unpack_from("<I", buffer, 4)[0]
    if ssid_len == 0 or ssid_len > 32 or len(buffer) < 8 + ssid_len:
        return None
    raw = buffer[8 : 8 + ssid_len]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace")


def _ssid_via_wlanapi() -> str | None:
    """Достаёт SSID прямым вызовом wlanapi.dll (без геолокации)."""
    try:
        wlanapi = ctypes.WinDLL("wlanapi.dll")
    except (OSError, AttributeError):
        return None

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
    wlanapi.WlanFreeMemory.argtypes = [ctypes.c_void_p]
    wlanapi.WlanCloseHandle.argtypes = [wintypes.HANDLE, ctypes.c_void_p]

    client = wintypes.HANDLE()
    negotiated = wintypes.DWORD()
    if wlanapi.WlanOpenHandle(2, None, None, ctypes.byref(client), ctypes.byref(negotiated)) != 0:
        return None

    try:
        interface_list = ctypes.c_void_p()
        count = wintypes.DWORD()
        if wlanapi.WlanEnumInterfaces(client, ctypes.byref(interface_list), ctypes.byref(count)) != 0:
            return None
        try:
            # Список интерфейсов: два DWORD-заголовка, затем сами интерфейсы.
            item_size = ctypes.sizeof(_WlanInterfaceInfo)
            total_size = 8 + count.value * item_size
            raw = ctypes.string_at(interface_list, total_size)

            for index in range(count.value):
                start = 8 + index * item_size
                info = _WlanInterfaceInfo.from_buffer_copy(raw[start : start + item_size])
                if info.isState != 1:  # wlan_interface_state_connected
                    continue

                data = ctypes.c_void_p()
                data_size = wintypes.DWORD()
                value_type = ctypes.c_int()
                result = wlanapi.WlanQueryInterface(
                    client,
                    ctypes.byref(info),
                    WLAN_OPCODE_CURRENT_CONNECTION,
                    ctypes.byref(data),
                    ctypes.byref(data_size),
                    ctypes.byref(value_type),
                )
                if result != 0 or not data or data_size.value <= 0:
                    if data:
                        wlanapi.WlanFreeMemory(data)
                    continue
                payload = ctypes.string_at(data, data_size.value)
                wlanapi.WlanFreeMemory(data)
                ssid = _decode_ssid_from_connection(payload)
                if ssid:
                    return ssid
        finally:
            wlanapi.WlanFreeMemory(interface_list)
    except Exception:
        return None
    finally:
        wlanapi.WlanCloseHandle(client, None)
    return None


def _ssid_via_netsh() -> str | None:
    """Запасной способ: разбор вывода netsh wlan show interfaces."""
    try:
        result = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in result.stdout.splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            continue
        # Ищем именно строку «SSID», а не «BSSID» — там лежит MAC-адрес.
        if key.strip().lower() == "ssid":
            value = value.strip()
            if value:
                return value
    return None


def get_ssid() -> str | None:
    """Имя текущей Wi-Fi сети или None, если определить не удалось."""
    return _ssid_via_wlanapi() or _ssid_via_netsh()


# ----------------------------------------------------------------------
# Адреса
# ----------------------------------------------------------------------
def get_local_ipv4() -> list[str]:
    """Все IPv4-адреса, кроме служебных и loopback."""
    addresses: set[str] = set()
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            address = info[4][0]
            if not address.startswith("127.") and not address.startswith("169.254."):
                addresses.add(address)
    except OSError:
        pass
    return sorted(addresses)
