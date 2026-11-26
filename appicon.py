"""Иконка приложения Photodrop.

Значок рисуется кодом, а не берётся из картинки: так он остаётся
резким в любом размере (от 16 пикселей в списке файлов до 512 в
проводнике) и не зависит от внешних файлов при сборке .exe.

Смысл значка: телефон отдаёт снимок компьютеру — в одном взгляде
понятно, что приложение делает.
"""

from __future__ import annotations

from PIL import Image, ImageDraw

ACCENT = "#2f6fd0"   # акцент программы
WHITE = "#ffffff"
SHADOW = "#1d4f9c"

# Стили значка: пробуются все три, в .exe идёт тот, что лучше читается.
STYLES = ("qr", "phone", "monitor")

# Выбранный стиль: телефон с двумя снимками. Он понятнее QR-знака —
# сразу видно, что приложение принимает фотографии с телефона, — и
# остаётся читаемым в мелких размерах (32 и 16 пикселей).
STYLE = "phone"


def _rounded(draw: ImageDraw.ImageDraw, box, radius, **kwargs):
    draw.rounded_rectangle(box, radius=radius, **kwargs)


def _draw_qr(draw: ImageDraw.ImageDraw, s: int) -> None:
    """Крупный белый QR-знак: три «угла» и несколько точек."""
    grid = 21
    field = s * 0.62
    left = (s - field) / 2
    top = (s - field) / 2
    module = field / grid

    def cell(x: int, y: int) -> tuple:
        return (
            left + x * module,
            top + y * module,
            left + (x + 1) * module,
            top + (y + 1) * module,
        )

    def area(x: int, y: int, size: int) -> tuple:
        """Квадрат из модулей — так рисуются «угла» QR-кода."""
        return (
            left + x * module,
            top + y * module,
            left + (x + size) * module,
            top + (y + size) * module,
        )

    # Три «угла» QR — по ним код узнаётся с одного взгляда.
    for ox, oy in ((0, 0), (grid - 7, 0), (0, grid - 7)):
        _rounded(draw, area(ox, oy, 7), module * 0.7, fill=WHITE)
        _rounded(draw, area(ox + 1, oy + 1, 5), module * 0.6, fill=ACCENT)
        _rounded(draw, area(ox + 2, oy + 2, 3), module * 0.5, fill=WHITE)

    # Точки данных — как в настоящем QR: сгенерированы детерминированно
    # и только в свободных от «углов» зонах, чтобы не спорить с ними.
    import random

    rng = random.Random(20261126)
    for y in range(grid):
        for x in range(grid):
            in_finder = (
                (x < 8 and y < 8)
                or (x > grid - 9 and y < 8)
                or (x < 8 and y > grid - 9)
            )
            if in_finder:
                continue
            if rng.random() < 0.46:
                _rounded(draw, cell(x, y), module * 0.34, fill=WHITE)


def _draw_phone(draw: ImageDraw.ImageDraw, s: int) -> None:
    """Телефон слева, снимки уходят вправо — на компьютер."""
    phone_w = s * 0.30
    phone_h = s * 0.56
    phone_x = s * 0.13
    phone_y = (s - phone_h) / 2
    stroke = max(2, int(s * 0.045))

    _rounded(draw, (phone_x, phone_y, phone_x + phone_w, phone_y + phone_h),
             s * 0.07, outline=WHITE, width=stroke)
    # «Домашний экран» внутри телефона.
    _rounded(draw, (phone_x + stroke * 1.6, phone_y + stroke * 1.6,
                    phone_x + phone_w - stroke * 1.6, phone_y + phone_h - stroke * 1.6),
             s * 0.03, fill=WHITE)
    # Камера сверху.
    draw.ellipse((phone_x + phone_w / 2 - stroke * 0.6, phone_y + stroke * 0.5,
                  phone_x + phone_w / 2 + stroke * 0.6, phone_y + stroke * 1.7),
                 fill=WHITE)

    # Два снимка справа, как будто летят с телефона.
    for index, (dx, dy, scale) in enumerate(((0.50, 0.26, 1.0), (0.62, 0.52, 0.86))):
        w = s * 0.30 * scale
        h = s * 0.26 * scale
        x = s * dx
        y = s * dy
        _rounded(draw, (x, y, x + w, y + h), s * 0.04, fill=WHITE)
        # Пейзаж внутри снимка.
        _rounded(draw, (x + w * 0.12, y + h * 0.14, x + w * 0.88, y + h * 0.86),
                 s * 0.015, fill=ACCENT)
        draw.ellipse((x + w * 0.2, y + h * 0.26, x + w * 0.42, y + h * 0.48),
                     fill=WHITE)
        draw.polygon(
            [
                (x + w * 0.12, y + h * 0.86),
                (x + w * 0.46, y + h * 0.46),
                (x + w * 0.7, y + h * 0.86),
            ],
            fill=WHITE,
        )


def _draw_monitor(draw: ImageDraw.ImageDraw, s: int) -> None:
    """Телефон сверху, стрелка вниз, компьютер снизу."""
    phone_w = s * 0.22
    phone_h = s * 0.32
    phone_x = (s - phone_w) / 2
    phone_y = s * 0.11
    stroke = max(2, int(s * 0.04))
    _rounded(draw, (phone_x, phone_y, phone_x + phone_w, phone_y + phone_h),
             s * 0.055, outline=WHITE, width=stroke)
    draw.ellipse((phone_x + phone_w / 2 - stroke * 0.5, phone_y + stroke * 0.5,
                  phone_x + phone_w / 2 + stroke * 0.5, phone_y + stroke * 1.6),
                 fill=WHITE)

    # Стрелка вниз.
    arrow_top = phone_y + phone_h + s * 0.05
    arrow_bottom = s * 0.56
    mid = s / 2
    draw.line((mid, arrow_top, mid, arrow_bottom - s * 0.05),
              fill=WHITE, width=stroke)
    draw.polygon(
        [
            (mid - s * 0.07, arrow_bottom - s * 0.09),
            (mid + s * 0.07, arrow_bottom - s * 0.09),
            (mid, arrow_bottom),
        ],
        fill=WHITE,
    )

    # Монитор.
    mon_x = s * 0.18
    mon_y = s * 0.60
    mon_w = s * 0.64
    mon_h = s * 0.26
    _rounded(draw, (mon_x, mon_y, mon_x + mon_w, mon_y + mon_h),
             s * 0.045, fill=WHITE)
    _rounded(draw, (mon_x + s * 0.05, mon_y + s * 0.04,
                    mon_x + mon_w - s * 0.05, mon_y + mon_h - s * 0.05),
             s * 0.02, fill=ACCENT)
    # Снимок на экране.
    _rounded(draw, (mon_x + s * 0.13, mon_y + s * 0.09,
                    mon_x + mon_w - s * 0.13, mon_y + mon_h - s * 0.10),
             s * 0.02, fill=WHITE)
    draw.ellipse((mon_x + s * 0.18, mon_y + s * 0.12,
                  mon_x + s * 0.26, mon_y + s * 0.20), fill=ACCENT)
    draw.polygon(
        [
            (mon_x + s * 0.14, mon_y + mon_h - s * 0.11),
            (mon_x + s * 0.30, mon_y + s * 0.16),
            (mon_x + s * 0.44, mon_y + mon_h - s * 0.11),
        ],
        fill=ACCENT,
    )
    # Подставка монитора.
    draw.rectangle((s / 2 - s * 0.045, mon_y + mon_h, s / 2 + s * 0.045, s * 0.92),
                   fill=WHITE)


def make_icon(size: int = 512, style: str = "qr") -> Image.Image:
    """Значок программы указанного размера (PNG с прозрачностью)."""
    scale = 4
    s = size * scale
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Скруглённый синий квадрат — «плитка» приложения.
    _rounded(draw, (0, 0, s - 1, s - 1), s * 0.22, fill=ACCENT)

    if style == "phone":
        _draw_phone(draw, s)
    elif style == "monitor":
        _draw_monitor(draw, s)
    else:
        _draw_qr(draw, s)

    return image.resize((size, size), Image.LANCZOS)


def make_ico(path, sizes=(16, 24, 32, 48, 64, 128, 256), style: str = "qr") -> None:
    """Сохраняет значок в .ico со всеми нужными размерами.

    Собираем файл вручную: Pillow умеет положить в .ico только одно
    изображение и растянуть его, а нам нужна чёткая картинка каждого
    размера. Формат простой: заголовок, таблица записей и сами PNG.
    """
    import struct

    images = [make_icon(size, style) for size in sizes]
    payloads = []
    for image in images:
        from io import BytesIO

        buffer = BytesIO()
        image.save(buffer, format="PNG")
        payloads.append(buffer.getvalue())

    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = []
    for size, data in zip(sizes, payloads):
        dimension = 0 if size >= 256 else size
        entries.append(struct.pack(
            "<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(data), offset
        ))
        offset += len(data)

    with open(path, "wb") as handle:
        handle.write(header)
        for entry in entries:
            handle.write(entry)
        for data in payloads:
            handle.write(data)
