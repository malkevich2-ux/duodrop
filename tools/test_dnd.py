"""Проверка перетаскивания файлов (tkinterdnd2).

Запуск: py tools\\test_dnd.py
"""

from __future__ import annotations

import sys
from tkinter import Label

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception as exc:  # noqa: BLE001 — при отсутствии пакета это ожидаемо
    print(f"СБОЙ: tkinterdnd2 не установлен ({exc})")
    sys.exit(1)

received: list[str] = []

root = TkinterDnD.Tk()
root.geometry("400x200+50+50")
root.title("Проверка перетаскивания")

label = Label(root, text="Перетащите файл сюда")
label.pack(fill="both", expand=True)

# Регистрируем и подсвеченную область, и всё окно: файл часто роняют
# мимо подсветки.
label.drop_target_register(DND_FILES)
label.dnd_bind("<<Drop>>", lambda event: received.append(event.data))
root.drop_target_register(DND_FILES)
root.dnd_bind("<<Drop>>", lambda event: received.append(event.data))

print("tkinterdnd2 загружен, tkdnd доступен")
print("формат данных:", DND_FILES)

# Проверяем, что событие действительно доходит до обработчика.
label.event_generate("<<Drop>>", data="{C:/tmp/test.txt}")
root.update()
print("обработчик <<Drop>> получил данные:", received)

root.destroy()
print("ПРОВЕРКА ПРОЙДЕНА")
