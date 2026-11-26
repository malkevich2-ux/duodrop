"""Тесты определения VPN.

Запуск из корня проекта:
    py -m unittest discover -s tests -t . -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import vpncheck


class TestMarkers(unittest.TestCase):
    """Слова-признаки VPN."""

    def test_adapter_markers(self):
        for name in (
            "WireGuard Tunnel",
            "Tailscale Tunnel",
            "OpenVPN TAP Adapter",
            "NordVPN Virtual Adapter",
            "Cloudflare WARP Adapter",
            "ZeroTier One",
        ):
            self.assertIsNotNone(vpncheck._match(name, vpncheck.ADAPTER_MARKERS), name)

    def test_process_markers(self):
        for name in ("v2rayn.exe", "sing-box.exe", "hiddify.exe", "clash-verge.exe"):
            self.assertIsNotNone(vpncheck._match(name, vpncheck.PROCESS_MARKERS), name)

    def test_ordinary_adapters_are_not_vpn(self):
        for name in (
            "Intel(R) Dual Band Wireless-AC 8265",
            "Беспроводная сеть",
            "Software Loopback Interface 1",
            "Loopback Pseudo-Interface 1",
            "Microsoft Wi-Fi Direct Virtual Adapter #2",
            "VMware Virtual Ethernet Adapter for VMnet8",
            "Realtek PCIe GbE Family Controller",
        ):
            self.assertIsNone(vpncheck._match(name, vpncheck.ADAPTER_MARKERS), name)

    def test_ordinary_processes_are_not_vpn(self):
        for name in ("explorer.exe", "python.exe", "chrome.exe", "svchost.exe"):
            self.assertIsNone(vpncheck._match(name, vpncheck.PROCESS_MARKERS), name)

    def test_always_on_services_only_by_adapter(self):
        # NordVPN, WARP и Tailscale держат службу постоянно — по процессу
        # их ловить нельзя, только по поднятому адаптеру.
        for name in ("nordvpn.exe", "warp-svc.exe", "tailscaled.exe"):
            self.assertIsNone(vpncheck._match_process(name), name)
            self.assertIsNotNone(vpncheck._match(name, vpncheck.ADAPTER_MARKERS), name)


class TestLiveState(unittest.TestCase):
    """Проверка на живой системе."""

    def test_adapters_listed(self):
        adapters = vpncheck.list_up_adapters()
        # На ПК есть хоть один поднятый адаптер (Wi-Fi или Ethernet).
        self.assertIsInstance(adapters, list)

    def test_processes_listed(self):
        processes = vpncheck.list_process_names()
        self.assertGreater(len(processes), 10)

    def test_state_is_tuple(self):
        active, detail = vpncheck.vpn_state()
        self.assertIsInstance(active, bool)
        self.assertIsInstance(detail, str)
        if active:
            self.assertTrue(detail)

    def test_check_is_fast(self):
        import time

        start = time.perf_counter()
        vpncheck.vpn_state()
        elapsed = time.perf_counter() - start
        # Проверка идёт в потоке интерфейса — она обязана быть быстрой.
        self.assertLess(elapsed, 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
