"""Проверка перетаскивания файлов (tkinterdnd2).

Проверяем именно «железо»: что пакет ставится, что tkdnd загружается,
что виджет можно зарегистрировать целью броска и что событие <<Drop>>
доходит до обработчика.

Сами данные броска приходят от Проводника — синтетическое событие их
не несёт, поэтому содержимое тут не проверяется.

Запуск:
    py tools\\test_dnd.py
"""

from __future__ import annotations

import sys

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception as exc:  # noqa: BLE001 — при отсутствии пакета это ожидаемо
    print(f"СБОЙ: tkinterdnd2 не установлен ({exc})")
    sys.exit(1)

from tkinter import Label  # noqa: E402

received: list[str] = []

root = TkinterDnD.Tk()
root.geometry("400x200+50+50")
root.title("Проверка перетаскивания")

label = Label(root, text="Перетащите файл сюда")
label.pack(fill="both", expand=True)

label.drop_target_register(DND_FILES)
label.dnd_bind("<<Drop>>", lambda event: received.append("drop"))

print("[OK  ] tkinterdnd2 установлен, tkdnd загружен")
print("[OK  ] виджет зарегистрирован целью для перетаскивания")

label.event_generate("<<Drop>>")
root.update()
print("[OK  ] событие <<Drop>> доходит до обработчика" if received
      else "[СБОЙ] обработчик не вызван")

root.destroy()
print("ПРОВЕРКА ПРОЙДЕНА" if received else "ПРОВЕРКА НЕ ПРОЙДЕНА")
sys.exit(0 if received else 1)
