"""Поддержка HEIC: декодирование и конвертация в JPEG.

HEIC — родной формат снимков iPhone. Старые сайты, госпорталы и 1С его
не принимают, поэтому Photodrop умеет переводить такие файлы в JPEG.

Декодировщик — pillow-heif (есть готовые колеса под Windows и Python 3.11+).
Если модуля нет, программа работает как прежде: HEIC просто не
конвертируется, а превью показывает значок.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

try:  # noqa: BLE001 — модуль может отсутствовать, это не ошибка
    import pillow_heif

    pillow_heif.register_heif_opener()
    AVAILABLE = True
    VERSION = getattr(pillow_heif, "__version__", "?")
except Exception:  # pragma: no cover — зависит от окружения
    pillow_heif = None
    AVAILABLE = False
    VERSION = ""

HEIC_EXTENSIONS = (".heic", ".heif")


def is_heic_name(name: str) -> bool:
    """Похоже ли имя файла на HEIC."""
    return str(name or "").lower().endswith(HEIC_EXTENSIONS)


def to_jpg(source: Path, destination: Path, quality: int = 92) -> bool:
    """Переводит HEIC в JPEG. False — если не получилось."""
    if not AVAILABLE:
        return False
    try:
        with Image.open(source) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGB")
            elif img.mode != "RGB":
                img = img.convert("RGB")
            destination.parent.mkdir(parents=True, exist_ok=True)
            img.save(destination, format="JPEG", quality=quality)
        return True
    except Exception:
        return False


def open_image(source: Path):
    """Открывает картинку любого поддерживаемого формата (включая HEIC)."""
    with Image.open(source) as img:
        return ImageOps.exif_transpose(img).copy()
