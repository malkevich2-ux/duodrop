"""Снимает скриншот окна Photodrop по PID процесса.

Запуск:
    py tools\\capture_window.py <PID> [путь_к_файлу]
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent


def load_smoke_module():
    """Загружает модуль smoke_gui как библиотеку (без запуска main)."""
    path = PROJECT / "tools" / "smoke_gui.py"
    spec = importlib.util.spec_from_file_location("smoke_gui", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if len(sys.argv) < 2:
        print("Укажите PID процесса Photodrop")
        return 2
    pid = int(sys.argv[1])
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else PROJECT / "docs" / "screenshot.png"

    smoke = load_smoke_module()
    if not smoke.capture_window(target, pid):
        print("Не удалось снять окно")
        return 1

    from PIL import Image

    with Image.open(target) as image:
        print(f"Снимок сохранён: {target} ({image.width}x{image.height})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
