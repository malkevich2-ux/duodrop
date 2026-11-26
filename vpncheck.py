"""Определение включённого VPN на компьютере.

Проверяются два признака:

* поднятые сетевые адаптеры, в названии которых есть слово от VPN-клиента
  (WireGuard, Tailscale, OpenVPN TAP, Wintun и т. п.);
* запущенные процессы VPN-клиентов.

Список адаптеров берётся напрямую из IP Helper API
(`GetAdaptersAddresses`), список процессов — из ToolHelp. Это доли
миллисекунды, в отличие от запуска PowerShell (здесь он занимает
больше секунды) — проверку можно выполнять постоянно.

Виртуальные адаптеры VMware, Hyper-V, VirtualBox и Loopback в VPN не
считаются: они не мешают связи с телефоном.
"""

from __future__ import annotations

import ctypes
import struct
from ctypes import wintypes

# Слова, по которым адаптер считается VPN-адаптером.
ADAPTER_MARKERS = (
    "wireguard", "wintun", "tailscale", "zerotier", "openvpn",
    "tunnelbear", "nordvpn", "nordlayer", "expressvpn", "protonvpn",
    "mullvad", "cyberghost", "windscribe", "surfshark", "psiphon",
    "hotspot shield", "hotspotshield", "privatevpn", "adguard vpn",
    "cloudflare warp", "warp", "forticlent", "fortinet", "anyconnect",
    "cisco secure", "pulse secure", "globalprotect", "ivanti",
    "kaspersky vpn", "avast secureline", "avg secure", "lantern",
    "outline", "nekoray", "nekobox", "hiddify", "clash", "mihomo",
    "sing-box", "singbox", "xray", "v2ray", "shadowsocks", "trojan",
    "naiveproxy", "tun2socks", "karing", "shadowrocket", "amnezia",
    "zapret", "goodbyedp", "vpn", "pptp", "l2tp", "ikev2", "sstp",
)

# Процессы: берём только тех клиентов, чей процесс живёт, пока VPN
# включён. У NordVPN, WARP, Tailscale и подобных служба крутится всегда,
# поэтому их ловим по поднятому адаптеру, а не по процессу.
PROCESS_MARKERS = (
    "wireguard", "openvpn", "wg-quick", "v2ray", "v2rayn", "xray",
    "sing-box", "singbox", "nekoray", "nekobox", "hiddify", "clash",
    "mihomo", "shadowsocks", "outline", "amnezia", "karing", "zapret",
    "goodbyedp", "tun2socks", "naiveproxy", "psiphon", "lantern",
    "vpn", "forticlient", "anyconnect", "globalprotect",
)

# Адаптеры, которые не являются VPN, хотя и виртуальные.
NOT_VPN_MARKERS = (
    "vmware", "virtualbox", "hyper-v", "hyperv", "loopback",
    "microsoft hyper-v", "bluetooth", "teredo", "isatap",
    "wi-fi direct",
)

# Службы, которые крутятся всегда, независимо от того, включён VPN или
# нет. Их ловим только по поднятому адаптеру.
ALWAYS_ON_SERVICES = (
    "nordvpn", "nordlayer", "warp", "tailscale", "zerotier", "protonvpn",
    "expressvpn", "mullvad", "cyberghost", "windscribe", "surfshark",
    "hotspot", "kaspersky", "avast", "avg secure", "adguard",
    "forticlent", "fortinet", "anyconnect", "cisco secure",
    "pulse secure", "globalprotect",
)


def _match(text: str, markers: tuple[str, ...]) -> str | None:
    """Ищет признак VPN в строке."""
    lowered = (text or "").lower()
    if not lowered:
        return None
    if any(skip in lowered for skip in NOT_VPN_MARKERS):
        return None
    for marker in markers:
        if marker in lowered:
            return marker
    return None


def _match_process(text: str) -> str | None:
    """Признак VPN по имени процесса.

    Службы, работающие всегда (NordVPN, WARP, Tailscale), игнорируем:
    они не показатели того, что VPN включён.
    """
    lowered = (text or "").lower()
    if any(service in lowered for service in ALWAYS_ON_SERVICES):
        return None
    return _match(lowered, PROCESS_MARKERS)


# ----------------------------------------------------------------------
# Сетевые адаптеры (IP Helper API)
# ----------------------------------------------------------------------
class _AdapterAddresses(ctypes.Structure):
    """IP_ADAPTER_ADDRESSES — заголовок узла списка адаптеров.

    Раскладка полей (64 бита) проверена на этой Windows: описание
    адаптера лежит на смещении 64, «дружественное» имя — на 72.
    """


_AdapterAddresses._fields_ = [
    ("_Alignment", ctypes.c_ulonglong),   # union Length/IfIndex
    ("Next", ctypes.POINTER(_AdapterAddresses)),
    ("AdapterName", ctypes.c_char_p),
    ("FirstUnicastAddress", ctypes.c_void_p),
    ("FirstAnycastAddress", ctypes.c_void_p),
    ("FirstMulticastAddress", ctypes.c_void_p),
    ("FirstDnsServerAddress", ctypes.c_void_p),
    ("DnsSuffix", ctypes.c_wchar_p),
    ("Description", ctypes.c_wchar_p),
    ("FriendlyName", ctypes.c_wchar_p),
    ("PhysicalAddress", ctypes.c_ubyte * 8),
    ("PhysicalAddressLength", wintypes.ULONG),
    ("Flags", wintypes.ULONG),
    ("Mtu", wintypes.ULONG),
    ("IfType", wintypes.DWORD),
    ("OperStatus", ctypes.c_int),
]

IF_OPER_STATUS_UP = 1
MAX_ADAPTERS = 128


def list_up_adapters() -> list[str]:
    """Названия поднятых сетевых адаптеров (описание и имя)."""
    try:
        iphlpapi = ctypes.WinDLL("iphlpapi.dll")
    except OSError:
        return []

    size = wintypes.ULONG(0)
    iphlpapi.GetAdaptersAddresses(2, 0, None, None, ctypes.byref(size))
    if not size.value:
        return []
    try:
        buffer = ctypes.create_string_buffer(size.value)
        result = iphlpapi.GetAdaptersAddresses(
            2, 0, None, ctypes.cast(buffer, ctypes.c_void_p), ctypes.byref(size)
        )
    except (OSError, ValueError, MemoryError):
        return []
    if result != 0:
        return []

    names: list[str] = []
    try:
        node = ctypes.cast(buffer, ctypes.POINTER(_AdapterAddresses)).contents
    except ValueError:
        return []

    for _ in range(MAX_ADAPTERS):
        try:
            status = node.OperStatus
            description = node.Description or ""
            friendly = node.FriendlyName or ""
        except (ValueError, MemoryError):
            break
        if status == IF_OPER_STATUS_UP:
            if description:
                names.append(description)
            if friendly and friendly != description:
                names.append(friendly)
        try:
            following = node.Next
        except ValueError:
            break
        if not following:
            break
        node = following.contents
    return names


# ----------------------------------------------------------------------
# Процессы (ToolHelp)
# ----------------------------------------------------------------------
class _ProcessEntry32(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def list_process_names() -> list[str]:
    """Имена запущенных процессов (без пути и расширения)."""
    try:
        kernel32 = ctypes.WinDLL("kernel32.dll")
    except OSError:
        return []

    snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    invalid = ctypes.c_void_p(-1).value
    if not snapshot or snapshot == invalid:
        return []

    names: list[str] = []
    try:
        entry = _ProcessEntry32()
        entry.dwSize = ctypes.sizeof(_ProcessEntry32)
        if kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            while True:
                names.append(entry.szExeFile)
                if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                    break
    except OSError:
        pass
    finally:
        kernel32.CloseHandle(snapshot)
    return names


# ----------------------------------------------------------------------
# Итоговая проверка
# ----------------------------------------------------------------------
def vpn_state() -> tuple[bool, str]:
    """Включён ли VPN. Возвращает (да/нет, что именно нашли)."""
    for name in list_up_adapters():
        marker = _match(name, ADAPTER_MARKERS)
        if marker:
            return True, name

    for name in list_process_names():
        lowered = name.lower()
        if not lowered.endswith(".exe"):
            lowered += ".exe"
        marker = _match_process(lowered)
        if marker:
            return True, name
    return False, ""
