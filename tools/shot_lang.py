"""Снимает окно программы на нужном языке (тестовый экземпляр).

Запуск:
    py tools\\shot_lang.py <ru|en|zh> [путь_к_файлу] [папка_для_показа]

Папка для показа по умолчанию — настоящая «Загрузки\\Photodrop», чтобы
снимок совпадал с рабочей программой. Настройки пользователя тестовый
экземпляр не портит: их содержимое восстанавливается в конце.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from config import SETTINGS_FILE  # noqa: E402


def load_smoke_module():
    path = PROJECT / "tools" / "smoke_gui.py"
    spec = importlib.util.spec_from_file_location("smoke_gui", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if len(sys.argv) < 2:
        print("Укажите язык: ru | en | zh")
        return 2
    language = sys.argv[1]
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else PROJECT / "docs" / f"screenshot_{language}.png"
    folder = sys.argv[3] if len(sys.argv) > 3 else ""

    # Настройки пользователя на время снимка не трогаем — восстановим их.
    saved_settings = None
    if SETTINGS_FILE.is_file():
        try:
            saved_settings = SETTINGS_FILE.read_bytes()
        except OSError:
            saved_settings = None

    tmp = tempfile.TemporaryDirectory()
    os.environ["PHOTODROP_PORT"] = "8792"
    if folder:
        os.environ["PHOTODROP_TARGET"] = folder
    else:
        os.environ.pop("PHOTODROP_TARGET", None)

    import photodrop

    app = photodrop.PhotodropApp(firewall_ok=True)
    app._set_language(language)
    app.update()
    time.sleep(1.0)
    app.update()

    smoke = load_smoke_module()
    ok = smoke.capture_window(target, app.winfo_id() and _pid_of(app) or 0)
    app._on_close()
    tmp.cleanup()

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


def _pid_of(app) -> int:
    """PID процесса, в котором живёт окно."""
    import os as _os

    return _os.getpid()


if __name__ == "__main__":
    sys.exit(main())
