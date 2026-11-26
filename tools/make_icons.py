"""Рисует варианты значка программы и сохраняет .ico.

Запуск:
    py tools\\make_icons.py [стиль]   — стиль: qr | phone | monitor
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

import appicon  # noqa: E402


def preview(style: str, target: Path) -> None:
    """Лист-превью: значок в нескольких размерах на светлом фоне."""
    sizes = (128, 64, 32, 16)
    cell = 150
    sheet = Image.new("RGB", (cell * len(sizes), cell + 40), "#eef0f3")
    for index, size in enumerate(sizes):
        icon = appicon.make_icon(size, style)
        sheet.paste(icon, (index * cell + (cell - size) // 2, (cell - size) // 2),
                  icon)
    sheet.save(target)


def main() -> int:
    style = sys.argv[1] if len(sys.argv) > 1 else "qr"
    if style not in appicon.STYLES:
        print(f"Стиль должен быть одним из: {', '.join(appicon.STYLES)}")
        return 2

    docs = PROJECT / "docs"
    for name in appicon.STYLES:
        appicon.make_icon(512, name).save(docs / f"icon_{name}.png")
        preview(name, docs / f"icon_{name}_sizes.png")
    appicon.make_ico(PROJECT / "photodrop.ico", style=style)
    print(f"Значки готовы. В .exe пошёл стиль: {style}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
