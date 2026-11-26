"""Запускает процесс с именем VPN-клиента — для проверки предупреждения.

Нужен, чтобы убедиться, что окно показывает красное «выключи VPN», когда
детектор видит работающий VPN-клиент. Имя процесса «v2rayn.exe» не
запускает ничего настоящего — это копия интерпретатора, которая просто
живёт несколько секунд.

Запуск:
    py tools\\fake_vpn.py [секунд]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 60

# Копия cmd.exe: он не тянет за собой DLL из каталога Python.
source = Path(sys.executable).parent / ".." / ".." / "System32" / "cmd.exe"
if not source.is_file():
    source = Path(r"C:\Windows\System32\cmd.exe")

# Имя файла уникально на каждый запуск: иначе копия не перезаписывается,
# пока предыдущий экземпляр ещё жив (файл занят Windows).
target = Path(tempfile.gettempdir()) / f"v2rayn-{os.getpid()}.exe"
shutil.copy(source, target)

process = subprocess.Popen(
    [str(target), "/c", f"ping -n {seconds} 127.0.0.1 > nul"],
    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
)
print(f"процесс v2rayn.exe запущен: PID {process.pid}", flush=True)
try:
    process.wait(timeout=seconds + 10)
finally:
    try:
        process.kill()
    except OSError:
        pass
    target.unlink(missing_ok=True)
    print("процесс остановлен, временный файл удалён", flush=True)
