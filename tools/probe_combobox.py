"""Проверка поведения ttk.Combobox: стреляет ли событие при var.set().

Запуск:
    py tools\\probe_combobox.py
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

fired: list[str] = []

root = tk.Tk()
root.title("probe")
var = tk.StringVar(value="Русский")
box = ttk.Combobox(
    root,
    textvariable=var,
    state="readonly",
    values=["Русский", "English", "中文"],
    width=10,
)
box.pack()
box.bind("<<ComboboxSelected>>", lambda _event: fired.append(var.get()))

root.update()

# 1. Программная установка значения.
var.set("English")
root.update()
print("после var.set('English'):", fired)

# 2. Выбор через combobox.current().
box.current(2)
root.update()
print("после current(2):", fired)

# 3. Нажатие стрелкой при фокусе на списке.
box.focus_force()
box.event_generate("<Down>")
root.update()
print("после <Down>:", fired)

root.destroy()
