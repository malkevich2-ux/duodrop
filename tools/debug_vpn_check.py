"""Отладка проверки VPN внутри окна программы.

Запуск:
    py tools\\debug_vpn_check.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

tmp = tempfile.TemporaryDirectory()
os.environ["PHOTODROP_PORT"] = "8793"
os.environ["PHOTODROP_TARGET"] = str(Path(tmp.name) / "Photodrop_debug")

import photodrop  # noqa: E402
import vpncheck  # noqa: E402

app = photodrop.PhotodropApp(firewall_ok=True)
app.update()

print("процессы с v2ray:", [n for n in vpncheck.list_process_names() if "v2ray" in n.lower()])
try:
    print("vpn_state напрямую:", vpncheck.vpn_state())
except Exception:
    traceback.print_exc()

print("вызов _check_vpn:")
try:
    app._check_vpn()
except Exception:
    traceback.print_exc()
print("  vpn_active =", app.vpn_active)
print("  надпись     =", repr(app.vpn_label.cget("text")))

app._on_close()
tmp.cleanup()
