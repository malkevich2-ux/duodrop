"""Снимает вкладку «На телефон» с примерами отправки.

Запуск:
    py tools\\shot_send.py [файл_снимка]
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

from config import SETTINGS_FILE  # noqa: E402


def main() -> int:
    target = (
        Path(sys.argv[1]) if len(sys.argv) > 1
        else PROJECT / "docs" / "screenshot_send.png"
    )

    saved = None
    if SETTINGS_FILE.is_file():
        try:
            saved = SETTINGS_FILE.read_bytes()
        except OSError:
            saved = None

    os.environ["PHOTODROP_PORT"] = "8791"
    os.environ.pop("PHOTODROP_TARGET", None)

    import photodrop

    app = photodrop.PhotodropApp(firewall_ok=True)
    app.update()
    time.sleep(0.6)
    app.update()

    tmp = tempfile.TemporaryDirectory()
    folder = Path(tmp.name)
    samples = {
        "Счёт_2026-11.pdf": b"%PDF-1.7 demo",
        "Фото_документы.jpg": b"\xff\xd8\xff\xe0 demo jpeg",
        "Схема_проекта.png": b"\x89PNG demo",
    }
    files = []
    for name, data in samples.items():
        path = folder / name
        path.write_bytes(data)
        files.append(path)
    app._send_paths(files)
    app.outbox.add_text("Трек-номер: RX-99887765")
    app.outbox.add_text("https://boosty.to/malkevich/donate")
    app._refresh_send_tree()

    app._select_tab("tab_send")
    app.update()
    time.sleep(0.5)
    app.update()

    import importlib.util

    path = PROJECT / "tools" / "smoke_gui.py"
    spec = importlib.util.spec_from_file_location("smoke_gui", path)
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    ok = smoke.capture_window(target, os.getpid())

    app._on_close()
    tmp.cleanup()

    if saved is not None:
        try:
            SETTINGS_FILE.write_bytes(saved)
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
