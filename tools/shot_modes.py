"""Снимает окно программы в особых режимах: интернет, «О программе», VPN.

Запуск:
    py tools\\shot_modes.py <internet|about|vpn> [путь_к_файлу]
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from config import SETTINGS_FILE  # noqa: E402


def load(name: str):
    path = PROJECT / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if len(sys.argv) < 2:
        print("Укажите режим: internet | about | vpn")
        return 2
    mode = sys.argv[1]
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else PROJECT / "docs" / f"screenshot_{mode}.png"

    saved_settings = None
    if SETTINGS_FILE.is_file():
        try:
            saved_settings = SETTINGS_FILE.read_bytes()
        except OSError:
            saved_settings = None

    os.environ["PHOTODROP_PORT"] = "8794"
    os.environ.pop("PHOTODROP_TARGET", None)
    os.environ.pop("PHOTODROP_AUTO_TUNNEL", None)

    vpn_proc = None
    if mode == "vpn":
        vpn_proc = subprocess.Popen(
            [sys.executable, str(PROJECT / "tools" / "fake_vpn.py"), "120"]
        )
    elif mode == "internet":
        os.environ["PHOTODROP_AUTO_TUNNEL"] = "1"

    import photodrop

    smoke = load("smoke_gui")
    popup = load("capture_popup")

    app = photodrop.PhotodropApp(firewall_ok=True)
    app.update()
    pid = os.getpid()

    if mode == "internet":
        print("Ждём туннель…")
        deadline = time.time() + 240
        while time.time() < deadline:
            app.update()
            if app.app.tunnel_ready and app.app.tunnel_url:
                break
            time.sleep(0.5)
        app.update()
        time.sleep(1.0)
        app.update()
        print(f"туннель: {app.app.tunnel_url}")
    elif mode == "about":
        app._show_about()
        app.update()
        time.sleep(1.2)
        app.update()
    elif mode == "vpn":
        print("Ждём обнаружения VPN…")
        deadline = time.time() + 90
        while time.time() < deadline:
            app.update()
            if app.vpn_active:
                break
            time.sleep(0.5)
        app.update()
        time.sleep(0.8)
        app.update()
        print(f"VPN: {app.vpn_active}")

    if mode == "about":
        main_hwnd = smoke.find_window_handle(pid)
        hwnd, title = popup.find_popup(smoke, pid, main_hwnd)
        ok = bool(hwnd) and smoke.capture_window_via_printwindow(hwnd, target)
        print(f"окно: {title!r}")
    else:
        ok = smoke.capture_window(target, pid)

    app._on_close()
    if vpn_proc is not None:
        vpn_proc.terminate()
    if saved_settings is not None:
        try:
            SETTINGS_FILE.write_bytes(saved_settings)
        except OSError:
            pass

    if not ok:
        print("Не удалось снять окно")
        return 1

    from PIL import Image

    with Image.open(target) as image:
        print(f"Снимок сохранён: {target} ({image.width}x{image.height})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
