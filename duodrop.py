"""DuoDrop — приём фото с телефона на компьютер.

Запуск:
    py duodrop.py

Окно показывает QR-код со страницей приёма. Телефон открывает её,
снимает фото штатной камерой и отправляет файл. На компьютере файл
появляется в очереди: пользователь смотрит превью и решает — сохранить
в папку или отклонить.
"""

from __future__ import annotations

import io
import os
import queue
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from PIL import Image, ImageTk

import clipboard
import heic
import netguard
import outbox as outbox_mod
import qrmake
import server
import storage
import firewall
import tunnel
import vpncheck
import i18n
import config
import appicon
from config import (
    APPDATA_DIR,
    DEFAULT_FOLDER_NAME,
    DEFAULT_PORT,
    DOWNLOADS_DIR,
    OUTBOX_DIR,
    TOKEN_TTL_SECONDS,
    VERSION,
    ensure_app_dirs,
    load_settings,
    save_settings,
)

PENDING_DIR = APPDATA_DIR / "pending"

# Перетаскивание файлов в окно: работает, если установлен tkinterdnd2.
# Без него программа работает как прежде — файлы выбираются диалогом.
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    HAS_DND = True
    _AppBase = TkinterDnD.Tk
except Exception:  # noqa: BLE001 — пакета может не быть, это не поломка
    DND_FILES = None
    HAS_DND = False
    _AppBase = tk.Tk

# Размер QR-кода — одинаковый для обоих режимов.
QR_SIZE = 160

# На вкладке «На телефон» код помельче: там он лежит рядом с
# кнопками, и место в окне дороже.
QR_SIZE_SEND = 140

# Страница поддержки: показывается в окне «О программе» кликабельной
# строкой и подставляется в текст просьбы о донате по умолчанию.
DONATE_URL = "https://boosty.to/malkevich/donate"


# Оформление окна: плоский современный стиль — без объёмных рамок,
# серых «утюгов» и прочих следов классического Windows.
BG = "#f4f5f7"        # фон окна
CARD = "#ffffff"      # фон карточек
BORDER = "#e3e6ea"    # тонкая рамка карточек
TEXT = "#1f2328"      # основной текст
MUTED = "#6b7280"     # второстепенный текст
ACCENT = "#2f6fd0"    # акцентный цвет
SOFT = "#f7f8fa"      # подложка схемы


def _rounded_rect(canvas, x1, y1, x2, y2, radius=8, **kwargs):
    """Прямоугольник со скруглёнными углами.

    В tk нет готовых скруглений, но гладкий многоугольник (smooth=True)
    даёт нужный вид.
    """
    radius = max(1, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1,
        x2, y1 + radius, x2, y2 - radius, x2, y2,
        x2 - radius, y2, x1 + radius, y2, x1, y2,
        x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class DuoDropApp(_AppBase):
    """Главное окно программы."""

    def __init__(self, firewall_ok: bool = True):
        super().__init__()
        self.title("DuoDrop — файлы с телефона и на телефон")
        self._set_window_icon()
        # Размер с запасом: нижняя подпись не должна обрезаться. Положение
        # задано явно, чтобы окно целиком помещалось над панелью задач.
        self.geometry("680x930+40+20")
        self.minsize(660, 660)
        self.firewall_ok = firewall_ok

        self.settings = load_settings()
        self.language = i18n.normalize(self.settings.get("lang"))
        self.tokens = netguard.TokenManager(ttl=TOKEN_TTL_SECONDS)
        self.limiter = netguard.RateLimiter()
        self.events: queue.Queue = queue.Queue()
        # Недавние папки назначения — для быстрого выбора.
        self.recent_folders: list[str] = [
            str(p) for p in (self.settings.get("recent_folders") or []) if p
        ]
        # Переводить ли .heic в .jpg при сохранении.
        self.convert_heic = bool(self.settings.get("heic_to_jpg", True))
        # Папка-источник для отправки на телефон.
        self.send_folder = str(self.settings.get("send_folder") or "")

        ensure_app_dirs()
        self.target_dir = self._resolve_target_dir()
        self.store = storage.Storage(self.target_dir, PENDING_DIR)
        self.store.prepare()
        self.store.set_target(self.target_dir)

        # Реестр отправки на телефон: копии файлов и тексты.
        self.outbox = outbox_mod.Outbox(OUTBOX_DIR)
        self.outbox.prepare()

        self.app = server.DuoDropServer(
            self.store,
            self.tokens,
            self.limiter,
            on_event=self._on_server_event,
            outbox=self.outbox,
        )
        self.app.language = self.language
        self.app.convert_heic = self.convert_heic

        self.port = self.app.start(int(os.environ.get("DUODROP_PORT") or self.settings.get("port") or DEFAULT_PORT))

        self.current_ip = ""
        self.current_ssid = ""
        self.current_token = ""
        self.qr_photo = None
        self.thumb_photo = None
        self.thumb_ids: dict[str, object] = {}
        # Открытые окна с присланным текстом — по одному на элемент очереди.
        self.text_windows: dict[str, tk.Toplevel] = {}
        # Открытые окна с присланным текстом — по одному на элемент очереди.
        self.text_windows: dict[str, tk.Toplevel] = {}
        # Полная публичная ссылка — для буфера обмена (в надписи она
        # показана с мягкими переносами).
        self.tunnel_link_full = ""
        self.tunnel = None
        self.tunnel_photo = None
        self.tunnel_qr_visible = False
        self.about_window = None
        self.vpn_active = False
        self._last_vpn_check = 0.0
        # Идентификатор отложенного опроса — чтобы отменить его при закрытии.
        self._tick_id = None
        # Сколько раз туннель переподнимали после обрыва.
        self._tunnel_retries = 0
        # Отложенное переподключение туннеля — отменяется при закрытии.
        self._reconnect_id = None
        # Режим подключения: "local" (общая сеть) или "internet" (туннель).
        self.access_mode = "local"

        # Тексты хранятся ключами: при смене языка подписи просто
        # перезапрашиваются по ключу, а не пересобираются вручную.
        self.status_key = "status_starting"
        self.status_color = "#555555"
        self.tunnel_status_key = "access_local_state"
        self.tunnel_status_color = "#555555"

        # Сначала интерфейс: переменные окна нужны для сохранения настроек.
        self._build_ui()
        self._apply_language()
        self._save_settings()
        self.after(300, self._tick)
        # Зоны перетаскивания подписываются после появления окна: до
        # этого у виджетов нет настоящих окон Windows.
        self.after(400, self._register_drop_targets)
        # Автостарт туннеля — для проверок и для запуска «в один клик».
        if os.environ.get("DUODROP_AUTO_TUNNEL"):
            self.after(1500, self._start_tunnel)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------
    # Построение интерфейса
    # ------------------------------------------------------------------
    def _set_window_icon(self):
        """Иконка в заголовке окна — та же, что у файла .exe."""
        try:
            self._icon_photo = ImageTk.PhotoImage(appicon.make_icon(64, appicon.STYLE))
            self.iconphoto(True, self._icon_photo)
        except Exception:
            pass

    def _setup_styles(self, style):
        """Собирает единый стиль: карточки, плоские кнопки, акцент."""
        style.configure(".", background=BG, foreground=TEXT, font=("Segoe UI", 9))
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Card.TFrame", background=CARD)
        style.configure("Card.TLabel", background=CARD, foreground=TEXT)
        style.configure("Card.TCombobox", fieldbackground=CARD, background=CARD,
                        foreground=TEXT)
        style.configure("Line.TFrame", background=BORDER)
        style.configure("Muted.TLabel", background=BG, foreground=MUTED)
        style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED)
        style.configure("Title.TLabel", background=BG, foreground=TEXT,
                        font=("Segoe UI", 17, "bold"))
        style.configure("Section.TLabel", background=CARD, foreground=TEXT,
                        font=("Segoe UI", 10, "bold"))
        style.configure("Big.TLabel", background=CARD, foreground=TEXT,
                        font=("Segoe UI", 12, "bold"))
        # Заголовок в отдельном окне («О программе»): фон белый.
        style.configure("AboutTitle.TLabel", background=CARD, foreground=TEXT,
                        font=("Segoe UI", 16, "bold"))
        # Ссылка в окне «О программе»: синяя, как в вебе.
        style.configure("Link.TLabel", background=CARD, foreground=ACCENT,
                        font=("Segoe UI", 9, "underline"))

        # Кнопки: плоские. Вторичные — светло-серые (на белой карточке
        # их видно без рамки), акцентная — синяя.
        style.configure("TButton", background="#f2f4f7", foreground=TEXT,
                        bordercolor="#dde1e7", lightcolor="#f2f4f7",
                        darkcolor="#f2f4f7", relief="flat", borderwidth=1,
                        focusthickness=0, focuscolor="#f2f4f7",
                        padding=(14, 8), font=("Segoe UI", 9))
        style.map("TButton",
                  background=[("pressed", "#e4e7ec"), ("active", "#eceef2")],
                  lightcolor=[("active", "#eceef2")],
                  darkcolor=[("active", "#eceef2")])
        # Кнопка в шапке окна: белым по серому фону.
        style.configure("Top.TButton", background=CARD, foreground=TEXT,
                        bordercolor="#e0e4ea", lightcolor=CARD, darkcolor=CARD,
                        relief="flat", borderwidth=1, focusthickness=0,
                        focuscolor=CARD, padding=(14, 7), font=("Segoe UI", 9))
        style.map("Top.TButton",
                  background=[("pressed", "#eef0f3"), ("active", "#f7f8fa")])
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff",
                        bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT,
                        focuscolor=ACCENT, font=("Segoe UI", 9, "bold"))
        style.map("Accent.TButton",
                  background=[("pressed", "#2559ae"), ("active", ACCENT)])

        # Карточки с заголовком.
        style.configure("TLabelframe", background=CARD, bordercolor=BORDER,
                        lightcolor=CARD, darkcolor=CARD, relief="flat", borderwidth=1)
        style.configure("TLabelframe.Label", background=CARD, foreground=MUTED,
                        font=("Segoe UI", 9))

        # Поле языка.
        style.configure("TCombobox", background=CARD, fieldbackground=CARD,
                        foreground=TEXT, bordercolor="#d8dce2", lightcolor=CARD,
                        darkcolor=CARD, arrowsize=14, padding=(6, 5))
        style.map("TCombobox", fieldbackground=[("readonly", CARD)],
                  bordercolor=[("focus", ACCENT)])

        # Вкладки нарисованы своей полосой — стили ttk.Notebook не нужны.
        style.configure("TFrame", background=BG)

        # Список файлов.
        style.configure("Treeview", background=CARD, fieldbackground=CARD,
                        foreground=TEXT, bordercolor=CARD, lightcolor=CARD,
                        darkcolor=CARD, rowheight=28, borderwidth=0, relief="flat",
                        focuscolor=CARD)
        style.map("Treeview", background=[("selected", "#e8f0fe")],
                  foreground=[("selected", TEXT)])
        style.configure("Treeview.Heading", background=BG, foreground=MUTED,
                        relief="flat", borderwidth=0, padding=(8, 7),
                        font=("Segoe UI", 9))
        style.map("Treeview.Heading", background=[("active", BG)])

        # Полоса прокрутки — тонкая, в тон карточки.
        style.configure("Vertical.TScrollbar", background="#e4e7ec", troughcolor=CARD,
                        bordercolor=CARD, arrowcolor="#9aa2ad", relief="flat",
                        borderwidth=0, arrowsize=12)

    def _build_ui(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        self._setup_styles(style)
        self.configure(background=BG)

        header = ttk.Frame(self, padding=(16, 14, 16, 6))
        header.pack(fill="x")
        ttk.Label(header, text="DuoDrop", style="Title.TLabel").pack(side="left")
        self.status_label = ttk.Label(header, text="", style="Muted.TLabel")
        self.status_label.pack(side="right")

        # Переключатель языка: окно и страница телефона переводятся вместе.
        self.lang_var = tk.StringVar(value=i18n.LANGUAGE_NAMES[self.language])
        self.lang_box = ttk.Combobox(
            header,
            textvariable=self.lang_var,
            state="readonly",
            values=[i18n.LANGUAGE_NAMES[code] for code in i18n.LANGUAGES],
            width=10,
        )
        self.lang_box.pack(side="right", padx=(8, 14))
        self.lang_box.bind("<<ComboboxSelected>>", self._on_language_selected)

        # Кнопка «О программе»: описание, версия и просьба о донате.
        self.about_button = ttk.Button(
            header, text="", command=self._show_about, style="Top.TButton"
        )
        self.about_button.pack(side="right", padx=(0, 8))

        # --- Вкладки: «Приём» и «На телефон» -------------------------
        # Собственная полоса вкладок вместо ttk.Notebook: тема clam
        # рисует на вкладках объёмную рамку, а окно сделано в плоском
        # стиле — выглядело бы чужеродно.
        self.tab_bar = tk.Frame(self, bg=BG)
        self.tab_bar.pack(fill="x", padx=16, pady=(0, 2))
        self.tab_pages: dict[str, tk.Widget] = {}
        self.tab_labels: dict[str, tk.Label] = {}
        self.current_tab = "tab_receive"
        for key in ("tab_receive", "tab_send"):
            label = tk.Label(
                self.tab_bar, text="", bg=BG, fg=MUTED,
                font=("Segoe UI", 10), cursor="hand2", padx=16, pady=7,
            )
            label.pack(side="left")
            label.bind("<Button-1>", lambda _event, k=key: self._select_tab(k))
            self.tab_labels[key] = label

        self.tab_container = tk.Frame(self, bg=BG)
        self.tab_container.pack(fill="both", expand=True, padx=10, pady=(0, 4))
        self.tab_receive = ttk.Frame(
            self.tab_container, style="TFrame", padding=(6, 6, 6, 0)
        )
        self.tab_send = ttk.Frame(
            self.tab_container, style="TFrame", padding=(6, 6, 6, 0)
        )
        self.tab_pages["tab_receive"] = self.tab_receive
        self.tab_pages["tab_send"] = self.tab_send

        # --- QR-код: один на оба режима ---------------------------
        # Пока туннель выключен — QR локального адреса, когда включён —
        # публичного. Два QR рядом смотрелись бы неопрятно.
        qr_frame = ttk.Frame(self.tab_receive, padding=(10, 0, 10, 0))
        qr_frame.pack(fill="x")

        local_box = ttk.Frame(qr_frame, style="Card.TFrame", padding=12)
        # Левая колонка занимает ровно столько места, сколько нужно её
        # содержимому: иначе QR уезжает в центр и картинка выглядит
        # «поплывшей».
        local_box.pack(side="left", fill="y")

        remote_box = ttk.Frame(qr_frame, style="Card.TFrame", padding=12)
        remote_box.pack(side="left", fill="both", expand=True, padx=(10, 0))

        self.qr_label = ttk.Label(local_box, anchor="center", style="Card.TLabel")
        self.qr_label.pack()
        self.url_label = ttk.Label(
            local_box, anchor="center", style="Card.TLabel",
            font=("Consolas", 9), foreground=MUTED,
        )
        self.url_label.pack(pady=(6, 0))
        self.network_label = ttk.Label(
            local_box, anchor="center", style="CardMuted.TLabel", wraplength=280
        )
        self.network_label.pack(pady=(2, 0))
        # Разделитель и короткая подсказка: карточка не выглядит пустой,
        # а пользователь сразу видит, что делать с кодом.
        ttk.Frame(local_box, style="Line.TFrame", height=1).pack(
            fill="x", pady=(10, 0)
        )
        self.qr_hint_title = ttk.Label(
            local_box, anchor="center", style="Card.TLabel", wraplength=240
        )
        self.qr_hint_title.pack(pady=(8, 0))
        # Место под красное предупреждение о VPN зарезервировано: окно
        # не меняет высоту, когда предупреждение появляется.
        self.vpn_box = ttk.Frame(local_box, style="Card.TFrame", height=30)
        self.vpn_box.pack(fill="x", pady=(6, 0))
        self.vpn_box.pack_propagate(False)
        self.vpn_label = ttk.Label(
            self.vpn_box, anchor="center", style="Card.TLabel", foreground="#b91c1c",
            font=("Segoe UI", 10, "bold"), wraplength=280,
        )
        self.vpn_label.pack(anchor="center")

        self.remote_title = ttk.Label(remote_box, text="", style="Section.TLabel")
        self.remote_title.pack(anchor="w")

        # Переключатель: локальная сеть или доступ через интернет.
        # Это два сегмента в одном «пилюле» — нарисованы вручную, чтобы
        # выглядеть как современный переключатель, а не как две кнопки.
        self.switch_canvas = tk.Canvas(
            remote_box, width=360, height=36, background=CARD, bd=0, highlightthickness=0,
            cursor="hand2",
        )
        self.switch_canvas.pack(fill="x", pady=(10, 0))
        self.switch_canvas.bind("<Button-1>", self._on_switch_click)
        self.switch_canvas.bind("<Configure>", lambda _event: self._draw_switcher())

        self.tunnel_status = ttk.Label(remote_box, text="", style="CardMuted.TLabel")
        self.tunnel_status.pack(anchor="w", pady=(8, 0))

        # Публичная ссылка на туннель (она же копируется по клику) и
        # подсказка под ней. Место зарезервировано заранее, чтобы окно
        # не меняло высоту, когда туннель поднимается.
        self.link_box = ttk.Frame(remote_box, style="Card.TFrame", height=48)
        self.link_box.pack(fill="x", pady=(8, 0))
        self.link_box.pack_propagate(False)
        # Пояснение о режиме — пока нет публичной ссылки. Ширина переноса
        # меньше ширины карточки: иначе английский текст вылезает за край.
        self.mode_note = ttk.Label(
            self.link_box, anchor="w", style="CardMuted.TLabel",
            font=("Segoe UI", 8), wraplength=290,
        )
        self.mode_note.pack(anchor="w")
        self.tunnel_link = ttk.Label(
            self.link_box, anchor="w", style="Card.TLabel", foreground=ACCENT,
            font=("Consolas", 7), cursor="hand2",
        )
        self.tunnel_link.pack(anchor="w")
        self.tunnel_link.bind("<Button-1>", self._copy_tunnel_link)
        self.tunnel_link_hint = ttk.Label(
            self.link_box, anchor="w", style="CardMuted.TLabel", font=("Segoe UI", 7)
        )
        self.tunnel_link_hint.pack(anchor="w")

        # Мини-карта: как телефон связан с компьютером сейчас.
        self.map_canvas = tk.Canvas(
            remote_box, width=360, height=140, background=CARD, bd=0, highlightthickness=0,
        )
        self.map_canvas.pack(fill="x", pady=(8, 0))
        # При изменении размера окна схему рисуем заново.
        self.map_canvas.bind("<Configure>", lambda _event: self._draw_access_map())

        self.firewall_label = ttk.Label(
            qr_frame, anchor="center", foreground="#b45309", wraplength=620
        )
        self.firewall_label.pack(pady=(8, 0))

        # --- Папка назначения ---------------------------------------
        self.folder_frame = ttk.LabelFrame(self.tab_receive, text="", padding=12)
        self.folder_frame.pack(fill="x", padx=10, pady=(12, 0))
        row = ttk.Frame(self.folder_frame, style="Card.TFrame")
        row.pack(fill="x")
        # Выпадающий список: текущая папка и несколько недавних.
        self.folder_combo = ttk.Combobox(
            row, state="readonly", style="Card.TCombobox", width=32
        )
        self.folder_combo.pack(side="left", fill="x", expand=True)
        self.folder_combo.bind("<<ComboboxSelected>>", self._on_recent_folder)
        self.open_folder_button = ttk.Button(row, text="", command=self._open_target_folder)
        self.open_folder_button.pack(side="right", padx=(8, 0))
        self.change_folder_button = ttk.Button(row, text="", command=self._choose_folder)
        self.change_folder_button.pack(side="right")

        # --- Очередь -------------------------------------------------
        self.queue_frame = ttk.LabelFrame(self.tab_receive, text="", padding=12)
        self.queue_frame.pack(fill="both", expand=True, padx=10, pady=10)

        body = ttk.Frame(self.queue_frame, style="Card.TFrame")
        body.pack(fill="both", expand=True)

        list_frame = ttk.Frame(body, style="Card.TFrame")
        list_frame.pack(side="left", fill="both", expand=True)

        columns = ("name", "size")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=6)
        self.tree.heading("name", text="")
        self.tree.heading("size", text="")
        self.tree.column("name", width=280, anchor="w")
        self.tree.column("size", width=70, anchor="e")
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", self._on_double_click)

        preview_frame = ttk.Frame(body, style="Card.TFrame", width=150)
        preview_frame.pack(side="right", fill="y", padx=(10, 0))
        preview_frame.pack_propagate(False)
        self.preview_label = ttk.Label(
            preview_frame, anchor="center", text="—", width=18, style="Card.TLabel"
        )
        self.preview_label.pack(pady=(8, 0))
        self.preview_name = ttk.Label(
            preview_frame, anchor="center", style="CardMuted.TLabel", wraplength=140
        )
        self.preview_name.pack(pady=(4, 0))

        buttons = ttk.Frame(self.queue_frame, style="Card.TFrame")
        buttons.pack(fill="x", pady=(12, 0))
        # Один ряд: главное действие слева, «всё» — справа.
        self.save_button = ttk.Button(
            buttons, text="", command=self._save_selected, style="Accent.TButton"
        )
        self.save_button.pack(side="left")
        self.reject_button = ttk.Button(buttons, text="", command=self._reject_selected)
        self.reject_button.pack(side="left", padx=(8, 0))
        self.copy_button = ttk.Button(buttons, text="", command=self._copy_selected)
        self.copy_button.pack(side="left", padx=(8, 0))
        self.reject_all_button = ttk.Button(buttons, text="", command=self._reject_all)
        self.reject_all_button.pack(side="right")
        self.save_all_button = ttk.Button(buttons, text="", command=self._save_all)
        self.save_all_button.pack(side="right", padx=(0, 8))

        # Отдельный ряд: переключатель конвертации HEIC и пояснение к нему.
        options = ttk.Frame(self.queue_frame, style="Card.TFrame")
        options.pack(fill="x", pady=(8, 0))
        self.heic_check = ttk.Checkbutton(options, text="", command=self._toggle_heic)
        self.heic_check.pack(side="left")
        self.heic_hint = ttk.Label(options, text="", style="CardMuted.TLabel")
        self.heic_hint.pack(side="left", padx=(10, 0))

        self.bottom_hint = ttk.Label(
            self.tab_receive,
            text="",
            style="Muted.TLabel",
            padding=(10, 0, 10, 12),
        )
        self.bottom_hint.pack(fill="x")

        # --- Вкладка «На телефон» ------------------------------------
        self._build_send_tab()

        # Показываем первую вкладку.
        self._select_tab("tab_receive")

    def _select_tab(self, key: str):
        """Переключает вкладку."""
        if key not in self.tab_pages:
            return
        for name, page in self.tab_pages.items():
            if name == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        self.current_tab = key
        self._refresh_tab_labels()
        if key == "tab_send":
            # Вкладка только что показана — переподписываем зоны
            # перетаскивания на её настоящих окнах.
            self._register_drop_targets()

    def _refresh_tab_labels(self):
        """Подсвечивает выбранную вкладку синим."""
        for key, label in self.tab_labels.items():
            active = key == self.current_tab
            label.configure(
                fg=ACCENT if active else MUTED,
                font=("Segoe UI", 10, "bold") if active else ("Segoe UI", 10),
            )

    # ------------------------------------------------------------------
    # Язык интерфейса
    # ------------------------------------------------------------------
    def _apply_language(self):
        """Переводит окно на выбранный язык."""
        lang = self.language
        self.title(i18n.gui("window_title", lang))
        self._set_status(self.status_key, self.status_color)
        self._set_tunnel_status(self.tunnel_status_key, self.tunnel_status_color)
        self.remote_title.configure(text=i18n.gui("access_title", lang))
        self.qr_hint_title.configure(text=i18n.gui("qr_hint_title", lang))
        self._update_mode_note()
        self._draw_switcher()
        self._draw_access_map()
        self.about_button.configure(text=i18n.gui("about_button", lang))
        self.folder_frame.configure(text=i18n.gui("folder_frame", lang))
        self.open_folder_button.configure(text=i18n.gui("open_folder", lang))
        self.change_folder_button.configure(text=i18n.gui("change_folder", lang))
        self.copy_button.configure(text=i18n.gui("btn_copy", lang))
        self.heic_check.configure(text=i18n.gui("heic_jpg", lang))
        self.heic_check.state(["selected"] if self.convert_heic else ["!selected"])
        self._update_heic_hint()
        self._refresh_folder_combo()
        self.queue_frame.configure(text=i18n.gui("queue_frame", lang))
        self.tree.heading("name", text=i18n.gui("col_file", lang))
        self.tree.heading("size", text=i18n.gui("col_size", lang))
        self.save_button.configure(text=i18n.gui("btn_save", lang))
        self.reject_button.configure(text=i18n.gui("btn_reject", lang))
        self.save_all_button.configure(text=i18n.gui("btn_save_all", lang))
        self.reject_all_button.configure(text=i18n.gui("btn_reject_all", lang))
        self.bottom_hint.configure(text=i18n.gui("bottom_hint", lang))
        self._apply_send_language()
        self._update_vpn_label()
        self._refresh_qr()
        self._apply_about_language()

    def _apply_send_language(self):
        """Переводит вкладку «На телефон»."""
        lang = self.language
        self.tab_labels["tab_receive"].configure(text=i18n.gui("tab_receive", lang))
        self.tab_labels["tab_send"].configure(text=i18n.gui("tab_send", lang))
        self.send_frame.configure(text=i18n.gui("send_frame", lang))
        self.send_qr_frame.configure(text=i18n.gui("send_qr_frame", lang))
        self.send_qr_title.configure(text=i18n.gui("send_qr_title", lang))
        self.send_qr_hint.configure(text=i18n.gui("send_qr_hint", lang))
        self.send_queue_frame.configure(text=i18n.gui("send_queue_frame", lang))
        self.add_files_button.configure(text=i18n.gui("btn_add_files", lang))
        self.choose_folder_button.configure(text=i18n.gui("btn_choose_folder", lang))
        self.send_folder_button.configure(text=i18n.gui("btn_send_folder", lang))
        self.send_text_label.configure(text=i18n.gui("send_text_label", lang))
        self.send_text_button.configure(text=i18n.gui("btn_send_text_pc", lang))
        self.send_clipboard_button.configure(
            text=i18n.gui("btn_send_clipboard", lang)
        )
        self.remove_button.configure(text=i18n.gui("btn_remove", lang))
        self.clear_sent_button.configure(text=i18n.gui("btn_clear_sent", lang))
        self.send_hint_label.configure(text=i18n.gui("send_hint", lang))
        self.send_tree.heading("name", text=i18n.gui("col_name", lang))
        self.send_tree.heading("size", text=i18n.gui("col_size", lang))
        self.send_tree.heading("state", text=i18n.gui("col_state", lang))
        self.drop_hint.configure(
            text=i18n.gui(
                "send_drop_hint" if HAS_DND else "send_drop_hint_no_dnd", lang
            )
        )
        self._refresh_source_label()
        self._refresh_send_tree()

    def _on_language_selected(self, _event=None):
        """Пользователь выбрал язык в списке."""
        name = self.lang_var.get()
        for code in i18n.LANGUAGES:
            if i18n.LANGUAGE_NAMES[code] == name:
                self._set_language(code)
                return

    def _set_language(self, code: str):
        """Меняет язык окна и страницы телефона."""
        self.language = i18n.normalize(code)
        self.app.language = self.language
        self.lang_var.set(i18n.LANGUAGE_NAMES[self.language])
        self._apply_language()
        self._save_settings()

    def _set_status(self, key: str, color: str = "#555555", **kwargs):
        """Статус в правом верхнем углу — по ключу перевода."""
        self.status_key = key
        self.status_color = color
        self.status_label.configure(
            text=i18n.gui(key, self.language).format(**kwargs), foreground=color
        )

    def _set_tunnel_status(self, key: str, color: str = "#555555", **kwargs):
        """Состояние туннеля — по ключу перевода."""
        self.tunnel_status_key = key
        self.tunnel_status_color = color
        self.tunnel_status.configure(
            text=i18n.gui(key, self.language).format(**kwargs), foreground=color
        )

    def _on_switch_click(self, event):
        """Клик по одному из сегментов переключателя."""
        width = self.switch_canvas.winfo_width()
        if width <= 1:
            return
        mode = "local" if event.x < width / 2 else "internet"
        self._set_access_mode(mode)

    def _draw_switcher(self):
        """Рисует переключатель: активный сегмент залит акцентным цветом."""
        canvas = self.switch_canvas
        canvas.delete("all")
        width = canvas.winfo_width()
        if width < 100:
            width = 380
        height = 34
        half = width / 2
        lang = self.language
        for index, (mode, key) in enumerate(
            (("local", "access_local"), ("internet", "access_internet"))
        ):
            x1 = 1 if index == 0 else half + 2
            x2 = half - 2 if index == 0 else width - 1
            if mode == self.access_mode:
                _rounded_rect(canvas, x1, 2, x2, height - 2, 9,
                              fill=ACCENT, outline=ACCENT)
                color = "#ffffff"
                font = ("Segoe UI", 9, "bold")
            else:
                _rounded_rect(canvas, x1, 2, x2, height - 2, 9,
                              fill="#f2f4f7", outline="#e3e6ea")
                color = "#4b5563"
                font = ("Segoe UI", 9)
            canvas.create_text((x1 + x2) / 2, height / 2,
                               text=i18n.gui(key, lang), fill=color, font=font)

    def _set_access_mode(self, mode: str):
        """Переключает способ подключения телефона.

        «Локально» — телефон и компьютер в одной сети. «Через интернет» —
        поднимается туннель, и телефон приходит по публичной ссылке.
        """
        if mode == self.access_mode:
            return
        if mode == "internet":
            self._tunnel_retries = 0
            self._start_tunnel()
        else:
            self._stop_tunnel()

    def _draw_access_map(self):
        """Рисует мини-карту подключения.

        Локально: телефон — роутер — компьютер. Через интернет: телефон —
        интернет — компьютер, причём последний участок идёт через туннель.
        """
        canvas = self.map_canvas
        canvas.delete("all")
        lang = self.language
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width < 200:
            width = 380
        if height < 60:
            height = 120

        # Подложка схемы — мягкая вставка внутри карточки.
        _rounded_rect(canvas, 0, 0, width, height, 12, fill=SOFT, outline="")

        # Цвет линии: зелёный — связь работает, оранжевый — ещё поднимается.
        if self.access_mode == "internet" and not self.app.tunnel_ready:
            line_color = "#b45309"
        else:
            line_color = "#1a7f37"

        box_color = "#ffffff"
        edge_color = "#d8dce2"
        text_color = "#1f2328"
        # Размеры узлов и их положение — по высоте холста, чтобы схема
        # занимала всю подложку, а не висела в углу.
        box_h = 42
        top = height * 0.46 - box_h / 2
        mid_y = top + box_h / 2
        symbol_y = top - 10
        caption_y = height - 16
        # Узлы не соприкасаются: между ними должны быть видны линии связи.
        margin = 12
        gap = 30

        node_w = max(84, (width - 2 * margin - 2 * gap) / 3)
        phone_x = (margin, margin + node_w)
        pc_x = (width - margin - node_w, width - margin)
        middle = (phone_x[1] + pc_x[0]) / 2
        mid_x = (middle - node_w / 2, middle + node_w / 2)

        # Линии связи.
        canvas.create_line(phone_x[1], mid_y, mid_x[0], mid_y, fill=line_color, width=2)
        canvas.create_line(mid_x[1], mid_y, pc_x[0], mid_y, fill=line_color, width=2)

        if self.access_mode == "internet":
            # Облако вместо роутера. Силуэт рисуется в два прохода:
            # сначала чуть крупнее и цветом рамки, потом белым поверх —
            # получается тонкий контур без лишних линий внутри.
            cloud_top = mid_y - 24
            body_top = mid_y - 12
            body_bottom = mid_y + 16
            body_half = node_w / 2 - 4
            bumps = (
                (-body_half * 0.55, 14, 16, 13),
                (0, 12, 21, 16),
                (body_half * 0.55, 14, 16, 13),
            )

            def draw_cloud(pad: int, color: str):
                for dx, cy, rx, ry in bumps:
                    canvas.create_oval(
                        middle + dx - rx - pad, cloud_top + cy - ry - pad,
                        middle + dx + rx + pad, cloud_top + cy + ry + pad,
                        fill=color, outline=color,
                    )
                canvas.create_rectangle(
                    middle - body_half - pad, body_top - pad,
                    middle + body_half + pad, body_bottom + pad,
                    fill=color, outline=color,
                )

            draw_cloud(2, edge_color)
            draw_cloud(0, box_color)
            canvas.create_text(
                middle, (body_top + body_bottom) / 2,
                text=i18n.gui("map_internet", lang),
                fill=text_color, font=("Segoe UI", 9),
            )
            left_caption = i18n.gui("map_phone_net", lang)
            right_caption = i18n.gui("map_tunnel", lang)
        else:
            # Роутер: знак Wi-Fi над блоком. Дуги в Tk рисуются
            # непредсказуемо, поэтому знак собран из штрихов.
            for half, rise in ((24, 13), (15, 8), (7, 4)):
                canvas.create_line(
                    middle - half, symbol_y, middle, symbol_y - rise,
                    fill="#9aa2ad", width=2, capstyle="round",
                )
                canvas.create_line(
                    middle, symbol_y - rise, middle + half, symbol_y,
                    fill="#9aa2ad", width=2, capstyle="round",
                )
            canvas.create_oval(middle - 2, symbol_y - 1, middle + 2, symbol_y + 3,
                                fill="#9aa2ad", outline="#9aa2ad")
            _rounded_rect(canvas, mid_x[0], top, mid_x[1], top + box_h, 10,
                          fill=box_color, outline=edge_color, width=1)
            canvas.create_text(
                middle, mid_y, text=i18n.gui("map_router", lang),
                fill=text_color, font=("Segoe UI", 9),
            )
            left_caption = i18n.gui("map_wifi", lang)
            right_caption = i18n.gui("map_wifi", lang)

        # Телефон и компьютер.
        for box, label in ((phone_x, "map_phone"), (pc_x, "map_pc")):
            _rounded_rect(canvas, box[0], top, box[1], top + box_h, 10,
                          fill=box_color, outline=edge_color, width=1)
            canvas.create_text(
                (box[0] + box[1]) / 2, mid_y, text=i18n.gui(label, lang),
                fill=text_color, font=("Segoe UI", 9),
            )

        # Подписи под линиями.
        canvas.create_text((phone_x[1] + mid_x[0]) / 2, caption_y, text=left_caption,
                           fill="#6b7280", font=("Segoe UI", 8))
        canvas.create_text((mid_x[1] + pc_x[0]) / 2, caption_y, text=right_caption,
                           fill="#6b7280", font=("Segoe UI", 8))

    def _set_tunnel_qr_visible(self, visible: bool):
        """Заглушка совмещена с основным QR — отдельного места нет."""
        self.tunnel_qr_visible = visible

    def _update_network_label(self):
        """Подпись под QR: имя сети и адрес."""
        ip = self.current_ip or "—"
        if self.current_ssid:
            name = f"Wi-Fi: {self.current_ssid}"
        else:
            # Windows 11 скрывает имя сети, пока не включена геолокация.
            name = i18n.gui("wifi_hidden", self.language)
        self.network_label.configure(text=f"{name}   •   IP: {ip}")

    def _update_firewall_label(self):
        """Предупреждение о брандмауэре — только если он реально мешает."""
        if self.firewall_ok:
            self.firewall_label.configure(text="")
        else:
            self.firewall_label.configure(
                text=i18n.gui("firewall_warning", self.language)
            )

    def _update_mode_note(self):
        """Пояснение о режиме — пока нет публичной ссылки.

        Когда туннель поднят, вместо пояснения показывается адрес
        (его можно скопировать кликом).
        """
        if self.app.tunnel_ready and self.app.tunnel_url:
            self.mode_note.configure(text="")
            return
        key = "mode_note_internet" if self.access_mode == "internet" else "mode_note_local"
        self.mode_note.configure(text=i18n.gui(key, self.language))

    def _update_vpn_label(self):
        """Красное предупреждение, если на компьютере включён VPN."""
        if self.vpn_active:
            self.vpn_label.configure(
                text=i18n.gui("vpn_warning", self.language), foreground="#b91c1c"
            )
        else:
            self.vpn_label.configure(text="")

    def _check_vpn(self):
        """Проверяет, включён ли VPN. Проверка лёгкая, но не нужна
        каждый кадр — поэтому не чаще раза в несколько секунд."""
        now = time.monotonic()
        if now - self._last_vpn_check < 3:
            return
        self._last_vpn_check = now
        try:
            active, _detail = vpncheck.vpn_state()
        except Exception:
            return
        if active != self.vpn_active:
            self.vpn_active = active
            self._update_vpn_label()

    # ------------------------------------------------------------------
    # Настройки
    # ------------------------------------------------------------------
    def _resolve_target_dir(self) -> Path:
        """Папка назначения: сохранённая пользователем или обычная."""
        override = os.environ.get("DUODROP_TARGET", "").strip()
        if override:
            return Path(override)
        saved = str(self.settings.get("last_folder") or "").strip()
        if saved:
            folder = Path(saved)
            if folder.is_dir():
                return folder
        return DOWNLOADS_DIR / DEFAULT_FOLDER_NAME

    def _save_settings(self):
        # В тестовом режиме (заданы порт или папка) настройки не трогаем:
        # иначе прогон тестов испортит настройки рабочей программы.
        if os.environ.get("DUODROP_PORT") or os.environ.get("DUODROP_TARGET"):
            return
        self.settings["port"] = self.port
        self.settings["last_folder"] = str(self.target_dir)
        self.settings["recent_folders"] = list(self.recent_folders)
        self.settings["heic_to_jpg"] = self.convert_heic
        self.settings["send_folder"] = self.send_folder
        self.settings["lang"] = self.language
        try:
            save_settings(self.settings)
        except OSError:
            pass

    # ------------------------------------------------------------------
    # QR и адрес
    # ------------------------------------------------------------------
    def _show_qr_photo(self, photo, photo_send=None):
        """Показывает QR-код в обеих вкладках.

        photo — большой код (вкладка «Приём»), photo_send — помельче
        (вкладка «На телефон»). None, если код построить не удалось:
        тогда в обеих вкладках показывается подсказка.
        """
        if photo is None:
            for label in (self.qr_label, self.qr_label_send):
                label.configure(
                    image="", text=i18n.gui("qr_unavailable", self.language)
                )
            return
        self.qr_label.configure(image=photo, text="")
        self.qr_label_send.configure(
            image=photo_send if photo_send is not None else photo, text=""
        )

    def _refresh_qr(self):
        """Перерисовывает QR: публичный, если включён туннель, иначе локальный."""
        if self.app.tunnel_ready and self.app.tunnel_url:
            self._show_tunnel_url(self.app.tunnel_url)
            return

        addresses = netguard.local_ipv4_addresses()
        ip = addresses[0] if addresses else "127.0.0.1"
        self.current_ip = ip
        token = self.tokens.current()
        self.current_token = token

        # Язык кодируем прямо в ссылке: телефон откроет страницу
        # сразу на нужном языке.
        url = f"http://{ip}:{self.port}/?t={token}&lang={self.language}"
        try:
            image = qrmake.build_qr_image(url, box_size=7, border=3)
            image = image.resize((QR_SIZE, QR_SIZE), Image.NEAREST)
            self.qr_photo = ImageTk.PhotoImage(image)
            small = image.resize((QR_SIZE_SEND, QR_SIZE_SEND), Image.NEAREST)
            self.qr_photo_send = ImageTk.PhotoImage(small)
            self._show_qr_photo(self.qr_photo, self.qr_photo_send)
        except Exception:
            self._show_qr_photo(None)

        self.url_label.configure(text=f"{ip}:{self.port}")
        self.send_qr_caption.configure(text=f"{ip}:{self.port}")
        self.tunnel_link.configure(text="")
        self.tunnel_link_hint.configure(text="")
        self.tunnel_link_full = ""
        self._update_mode_note()
        self.current_ssid = qrmake.get_ssid() or ""
        self._update_network_label()
        self._update_firewall_label()

    # ------------------------------------------------------------------
    # Цикл обновления
    # ------------------------------------------------------------------
    def _tick(self):
        """Периодическое обновление: очередь, QR, статус связи."""
        self._drain_events()
        self._refresh_tree()
        self._update_status()
        self._check_vpn()

        # QR перерисовывается, если сменился токен или адрес.
        if self.tokens.current() != self.current_token or (
            netguard.local_ipv4_addresses() and netguard.local_ipv4_addresses()[0] != self.current_ip
        ):
            self._refresh_qr()

        self._tick_id = self.after(1000, self._tick)

    def _drain_events(self):
        """Забирает события сервера (приход файла)."""
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "new_file":
                    self._refresh_tree()
                    # Новый снимок сразу выделяем и показываем превью.
                    try:
                        self.tree.selection_set(payload.file_id)
                        self.tree.focus(payload.file_id)
                        self.tree.see(payload.file_id)
                        self._on_select()
                    except tk.TclError:
                        pass
                    self._set_status(
                        "status_new_text" if getattr(payload, "is_text", False)
                        else "status_new_photo"
                    )
                elif kind == "tunnel_log":
                    if tunnel.is_error_line(payload):
                        self._set_tunnel_status("tunnel_error", "#b91c1c")
                elif kind == "tunnel_exit":
                    # Туннель умер — публичная ссылка больше не работает,
                    # возвращаем локальный режим и честный статус.
                    was_internet = self.access_mode == "internet"
                    self.access_mode = "local"
                    self.app.tunnel_ready = False
                    self.app.tunnel_url = ""
                    self.app.tunnel_active = False
                    self.tunnel = None
                    self._draw_switcher()
                    self._draw_access_map()
                    self.tunnel_link.configure(text="")
                    self.tunnel_link_hint.configure(text="")
                    self.tunnel_link_full = ""
                    self._update_mode_note()
                    # Возвращаем локальный QR: публичный адрес уже мёртв.
                    self._refresh_qr()
                    self._set_tunnel_status("tunnel_error", "#b91c1c")
                    if was_internet:
                        # Обрыв связи (или сеть моргнула) — поднимаем
                        # туннель заново, cloudflared сам этого не умеет.
                        self._schedule_reconnect()
                elif kind == "activity":
                    # Запрос от телефона прошёл — туннель живой, даже если
                    # cloudflared напугал предупреждением.
                    if self.tunnel_status_key == "tunnel_error" and self.app.tunnel_ready:
                        self._set_tunnel_status("tunnel_working", "#1a7f37")
                elif kind == "outbox_sent":
                    # Тефон скачал файл — копия уже удалена.
                    self._refresh_send_tree()
                    self._set_status("status_file_taken", "#1a7f37")
        except queue.Empty:
            pass

    def _update_status(self):
        if self.app.phone_connected():
            self._set_status("status_phone_online", "#1a7f37")
        else:
            self._set_status("status_waiting", "#555555")

    # ------------------------------------------------------------------
    # Очередь файлов
    # ------------------------------------------------------------------
    def _refresh_tree(self):
        """Перерисовывает список файлов, ждущих решения."""
        items = self.store.pending_items()
        existing = set(self.tree.get_children())
        wanted = {item.file_id for item in items}

        for file_id in existing - wanted:
            self.tree.delete(file_id)

        for item in items:
            if item.is_text:
                title = "📝 " + (item.title_line() or i18n.gui("text_hint", self.language))
                size = f"{len(item.text)} {i18n.gui('chars', self.language)}"
            else:
                title = item.original_name
                size = self._human_size(item.size)
            if self.tree.exists(item.file_id):
                self.tree.item(item.file_id, values=(title, size))
            else:
                self.tree.insert("", "end", iid=item.file_id, values=(title, size))

        # Если выбранный файл только что удалили (сохранили или отклонили),
        # превью надо убрать — иначе в правой колонке висит старый снимок.
        selection = self.tree.selection()
        if not selection or not self.tree.exists(selection[0]):
            self._clear_preview()

    def _human_size(self, size: int) -> str:
        if size < 1024:
            return f"{size} {i18n.gui('size_b', self.language)}"
        if size < 1024 * 1024:
            return f"{size / 1024:.0f} {i18n.gui('size_kb', self.language)}"
        return f"{size / (1024 * 1024):.1f} {i18n.gui('size_mb', self.language)}"

    def _on_select(self, _event=None):
        """Показывает превью выбранного файла."""
        selection = self.tree.selection()
        if not selection:
            # Файл могли удалить из списка — старое превью не должно висеть.
            self._clear_preview()
            return
        file_id = selection[0]
        item = self.store.get(file_id)
        if item is None:
            self._clear_preview()
            return

        if item.is_text:
            # Текст открывают в отдельном окне — там его можно править.
            self.preview_label.configure(image="", text="📝")
            self.preview_name.configure(text=i18n.gui("text_hint", self.language))
            return

        thumb = self.thumb_ids.get(file_id)
        if thumb is None:
            data = storage.Storage.make_thumbnail(item.temp_path, max_size=150)
            if data is None:
                # Не картинка — показываем значок по расширению.
                extension = Path(item.original_name).suffix.lstrip(".").upper()
                self.preview_label.configure(
                    image="", text=extension[:4] if extension else "📄"
                )
                self.preview_name.configure(text=item.original_name)
                return
            image = Image.open(io.BytesIO(data))
            # Вписываем превью в колонку, сохраняя пропорции.
            image.thumbnail((140, 140))
            thumb = ImageTk.PhotoImage(image)
            self.thumb_ids[file_id] = thumb

        self.thumb_photo = thumb
        self.preview_label.configure(image=thumb, text="")
        self.preview_name.configure(text=item.original_name)

    def _clear_preview(self):
        """Убирает превью из правой колонки."""
        self.preview_label.configure(image="", text="")
        self.preview_name.configure(text="")

    def _on_double_click(self, _event=None):
        """Двойной щелчок по тексту открывает окно с правкой."""
        selection = self.tree.selection()
        if not selection:
            return
        item = self.store.get(selection[0])
        if item is not None and item.is_text:
            self._open_text_window(item.file_id)

    # ------------------------------------------------------------------
    # Решения пользователя
    # ------------------------------------------------------------------
    def _save_selected(self):
        selection = self.tree.selection()
        if not selection:
            return
        for file_id in selection:
            self.app.apply_decision(file_id, "save")
        self._refresh_tree()

    def _reject_selected(self):
        selection = self.tree.selection()
        if not selection:
            return
        for file_id in selection:
            self.app.apply_decision(file_id, "reject")
        self._refresh_tree()

    def _save_all(self):
        if not self.store.pending_items():
            return
        self.app.apply_decision("", "save_all")
        self._refresh_tree()
        self._set_status("status_saved_all", "#1a7f37")

    def _reject_all(self):
        if not self.store.pending_items():
            return
        self.app.apply_decision("", "reject_all")
        self._refresh_tree()

    # ------------------------------------------------------------------
    # Копирование в буфер обмена
    # ------------------------------------------------------------------
    @staticmethod
    def _is_image(name: str) -> bool:
        """Похоже ли имя файла на картинку."""
        return Path(name or "").suffix.lower() in (
            ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".heif", ".tif",
            ".tiff",
        )

    def _copy_selected(self):
        """Кладёт выбранное в буфер обмена.

        Картинка — как изображение (Ctrl+V работает в Word, Telegram,
        Photoshop), текст — как текст, прочий файл — как сам файл.
        """
        selection = self.tree.selection()
        if not selection:
            return
        item = self.store.get(selection[0])
        if item is None:
            return

        if item.is_text:
            ok = clipboard.copy_text(item.text)
            key = "text_copied" if ok else "copy_failed"
        else:
            path = item.temp_path
            if path is None or not path.exists():
                self._set_status("copy_failed", "#b45309")
                return
            if self._is_image(item.original_name):
                ok = clipboard.copy_image_file(path)
                key = "image_copied" if ok else "copy_failed"
            else:
                ok = clipboard.copy_files([path])
                key = "file_copied" if ok else "copy_failed"

        self._set_status(key, "#1a7f37" if ok else "#b45309")

    # ------------------------------------------------------------------
    # Папка назначения
    # ------------------------------------------------------------------
    def _refresh_folder_combo(self):
        """Обновляет список папок: текущая и недавние."""
        current = str(self.target_dir)
        values = [current]
        for path in self.recent_folders:
            if path not in values:
                values.append(path)
        try:
            self.folder_combo.configure(values=values)
            self.folder_combo.set(current)
        except tk.TclError:
            pass

    def _on_recent_folder(self, _event=None):
        """Пользователь выбрал папку из списка."""
        chosen = self.folder_combo.get()
        if chosen and chosen != str(self.target_dir):
            self._set_target_folder(Path(chosen))

    def _remember_folder(self, folder: Path):
        """Запоминает папку в списке недавних."""
        path = str(folder)
        self.recent_folders = [path] + [p for p in self.recent_folders if p != path]
        del self.recent_folders[config.RECENT_FOLDERS_LIMIT:]

    def _choose_folder(self):
        """Диалог выбора папки назначения."""
        chosen = filedialog.askdirectory(
            title=i18n.gui("dialog_folder_title", self.language),
            initialdir=str(self.target_dir),
            mustexist=False,
        )
        if chosen:
            self._set_target_folder(Path(chosen))

    def _set_target_folder(self, folder: Path):
        """Меняет папку назначения."""
        folder = Path(folder)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(
                i18n.gui("dialog_folder_error_title", self.language), str(exc), parent=self
            )
            return
        self.target_dir = folder
        self.store.set_target(folder)
        self.settings["last_folder"] = str(folder)
        self._remember_folder(folder)
        self._refresh_folder_combo()
        self._save_settings()
        self._set_status("folder_changed", "#1a7f37")

    # ------------------------------------------------------------------
    # Конвертация HEIC
    # ------------------------------------------------------------------
    def _toggle_heic(self):
        """Переключатель «HEIC → JPG»."""
        self.convert_heic = "selected" in self.heic_check.state()
        self.app.convert_heic = self.convert_heic
        self.settings["heic_to_jpg"] = self.convert_heic
        self._update_heic_hint()
        self._save_settings()

    def _update_heic_hint(self):
        """Пояснение под переключателем."""
        key = "heic_on_hint" if self.convert_heic else "heic_off_hint"
        self.heic_hint.configure(text=i18n.gui(key, self.language))

    # ------------------------------------------------------------------
    # Текст с телефона
    # ------------------------------------------------------------------
    def _open_text_window(self, file_id: str):
        """Открывает присланный текст в отдельном окне — с правкой."""
        item = self.store.get(file_id)
        if item is None or not item.is_text:
            return

        existing = self.text_windows.get(file_id)
        if existing is not None:
            try:
                existing.deiconify()
                existing.lift()
                existing.focus_force()
                return
            except tk.TclError:
                self.text_windows.pop(file_id, None)

        lang = self.language
        win = tk.Toplevel(self)
        win.title(i18n.gui("text_window_title", lang))
        win.geometry("620x520+90+90")
        win.minsize(420, 320)
        win.transient(self)

        head = ttk.Frame(win, style="Card.TFrame")
        head.pack(fill="x", padx=14, pady=(14, 4))
        ttk.Label(
            head,
            text=i18n.gui("text_window_hint", lang),
            style="CardMuted.TLabel",
            wraplength=580,
        ).pack(fill="x")

        area = ttk.Frame(win, style="Card.TFrame")
        area.pack(fill="both", expand=True, padx=14, pady=6)
        editor = ScrolledText(area, wrap="word", font=("Consolas", 11), undo=True)
        editor.pack(fill="both", expand=True)
        editor.insert("1.0", item.text)

        buttons = ttk.Frame(win, style="Card.TFrame")
        buttons.pack(fill="x", padx=14, pady=(6, 14))
        copy_button = ttk.Button(buttons, text="", style="Accent.TButton")
        copy_button.pack(side="left")
        save_button = ttk.Button(buttons, text="")
        save_button.pack(side="left", padx=(8, 0))
        close_button = ttk.Button(buttons, text="")
        close_button.pack(side="right")

        def current_text() -> str:
            return editor.get("1.0", "end-1c").rstrip("\n")

        def keep_edit():
            """Правка остаётся в очереди даже без сохранения."""
            item.text = current_text()

        def do_copy():
            keep_edit()
            ok = clipboard.copy_text(item.text)
            self._set_status("text_copied" if ok else "copy_failed",
                             "#1a7f37" if ok else "#b45309")
            self._refresh_tree()

        def do_save():
            keep_edit()
            try:
                self.store.commit(item, self.convert_heic)
            except OSError as exc:
                messagebox.showerror(
                    i18n.gui("dialog_folder_error_title", lang), str(exc), parent=win
                )
                return
            self._set_status("text_saved", "#1a7f37")
            self._close_text_window(file_id)

        def do_close():
            keep_edit()
            self._close_text_window(file_id)

        copy_button.configure(text=i18n.gui("btn_copy_text", lang), command=do_copy)
        save_button.configure(text=i18n.gui("btn_save_text", lang), command=do_save)
        close_button.configure(text=i18n.gui("about_close", lang), command=do_close)
        win.protocol("WM_DELETE_WINDOW", do_close)

        self.text_windows[file_id] = win

    def _close_text_window(self, file_id: str):
        """Закрывает окно текста и убирает его из списка."""
        win = self.text_windows.pop(file_id, None)
        if win is not None:
            try:
                win.destroy()
            except tk.TclError:
                pass
        self._refresh_tree()

    # ------------------------------------------------------------------
    # Отправка на телефон
    # ------------------------------------------------------------------
    def _build_send_tab(self):
        """Вкладка «На телефон»: файлы, папка-источник, текст и буфер."""
        frame = self.tab_send

        # --- QR-код ----------------------------------------------------
        # Тот же код, что во вкладке «Приём»: телефон открывает эту же
        # страницу, а на ней карточка «С компьютера» с отправленным.
        # Поэтому код нужен в обеих вкладках.
        self.send_qr_frame = ttk.LabelFrame(frame, text="", padding=8)
        self.send_qr_frame.pack(fill="x")

        qr_row = ttk.Frame(self.send_qr_frame, style="Card.TFrame")
        qr_row.pack(fill="x")

        self.qr_label_send = ttk.Label(qr_row, anchor="center", style="Card.TLabel")
        self.qr_label_send.pack(side="left")

        qr_text = ttk.Frame(qr_row, style="Card.TFrame")
        qr_text.pack(side="left", fill="x", expand=True, padx=(14, 0))

        self.send_qr_title = ttk.Label(
            qr_text, text="", style="Card.TLabel", wraplength=400, justify="left"
        )
        self.send_qr_title.pack(anchor="w")
        self.send_qr_caption = ttk.Label(
            qr_text, text="", style="CardMuted.TLabel", font=("Consolas", 9),
            wraplength=400, justify="left",
        )
        self.send_qr_caption.pack(anchor="w", pady=(6, 0))
        self.send_qr_hint = ttk.Label(
            qr_text, text="", style="CardMuted.TLabel", wraplength=400, justify="left"
        )
        self.send_qr_hint.pack(anchor="w", pady=(6, 0))

        # --- Что отправить --------------------------------------------
        self.send_frame = ttk.LabelFrame(frame, text="", padding=10)
        self.send_frame.pack(fill="x", pady=(10, 0))

        # Зона перетаскивания. Рамка становится синей, когда файл
        # заносят над окном.
        self.drop_zone = tk.Frame(
            self.send_frame, bg=CARD, height=48, highlightthickness=2,
            highlightbackground=BORDER, highlightcolor=ACCENT,
        )
        self.drop_zone.pack(fill="x", pady=(0, 8))
        self.drop_hint = tk.Label(
            self.drop_zone, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 10),
        )
        self.drop_hint.place(relx=0.5, rely=0.5, anchor="center")

        if HAS_DND:
            self._register_drop_targets()

        buttons = ttk.Frame(self.send_frame, style="Card.TFrame")
        buttons.pack(fill="x")
        self.add_files_button = ttk.Button(buttons, text="", command=self._add_files)
        self.add_files_button.pack(side="left")
        self.choose_folder_button = ttk.Button(
            buttons, text="", command=self._choose_source_folder
        )
        self.choose_folder_button.pack(side="left", padx=(8, 0))

        # Папка-источник: её содержимое уходит на телефон по кнопке.
        source = ttk.Frame(self.send_frame, style="Card.TFrame")
        source.pack(fill="x", pady=(8, 0))
        self.source_label = ttk.Label(
            source, text="", style="CardMuted.TLabel", anchor="w"
        )
        self.source_label.pack(side="left", fill="x", expand=True)
        self.send_folder_button = ttk.Button(source, text="", command=self._send_folder)
        self.send_folder_button.pack(side="right", padx=(8, 0))

        # Текст или ссылка.
        self.send_text_label = ttk.Label(
            self.send_frame, text="", style="Card.TLabel"
        )
        self.send_text_label.pack(anchor="w", pady=(8, 0))
        self.send_text_box = tk.Text(
            self.send_frame, height=2, font=("Segoe UI", 10), wrap="word",
            bg=CARD, fg=TEXT, relief="flat", highlightthickness=1,
            highlightbackground=BORDER, highlightcolor=ACCENT, padx=8, pady=6,
        )
        self.send_text_box.pack(fill="x", pady=(4, 0))

        text_buttons = ttk.Frame(self.send_frame, style="Card.TFrame")
        text_buttons.pack(fill="x", pady=(6, 0))
        self.send_text_button = ttk.Button(
            text_buttons, text="", command=self._send_text
        )
        self.send_text_button.pack(side="left")
        self.send_clipboard_button = ttk.Button(
            text_buttons, text="", command=self._send_clipboard
        )
        self.send_clipboard_button.pack(side="left", padx=(8, 0))

        # --- Что уже отправлено ---------------------------------------
        self.send_queue_frame = ttk.LabelFrame(frame, text="", padding=10)
        self.send_queue_frame.pack(fill="both", expand=True, pady=(10, 0))

        body = ttk.Frame(self.send_queue_frame, style="Card.TFrame")
        body.pack(fill="both", expand=True)
        self.send_tree = ttk.Treeview(
            body, columns=("name", "size", "state"), show="headings", height=6
        )
        self.send_tree.heading("name", text="")
        self.send_tree.heading("size", text="")
        self.send_tree.heading("state", text="")
        self.send_tree.column("name", width=330, anchor="w")
        self.send_tree.column("size", width=70, anchor="e")
        self.send_tree.column("state", width=90, anchor="e")
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.send_tree.yview)
        self.send_tree.configure(yscrollcommand=scroll.set)
        self.send_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        send_buttons = ttk.Frame(self.send_queue_frame, style="Card.TFrame")
        send_buttons.pack(fill="x", pady=(10, 0))
        self.remove_button = ttk.Button(
            send_buttons, text="", command=self._remove_sent
        )
        self.remove_button.pack(side="left")
        self.clear_sent_button = ttk.Button(
            send_buttons, text="", command=self._clear_sent
        )
        self.clear_sent_button.pack(side="right")

        self.send_hint_label = ttk.Label(
            self.send_queue_frame, text="", style="CardMuted.TLabel",
            wraplength=560, justify="left",
        )
        self.send_hint_label.pack(anchor="w", pady=(8, 0))

    # ------------------------------------------------------------------
    # Перетаскивание файлов
    # ------------------------------------------------------------------
    def _register_drop_targets(self):
        """Регистрирует зоны для перетаскивания файлов.

        tkdnd работает с настоящими окнами Windows, а у ещё не
        показанного виджета такого окна нет — регистрация молча
        ничего не делает. Поэтому зоны подписываются после появления
        окна, а при каждом переходе на вкладку регистрация повторяется.
        """
        if not HAS_DND:
            return
        for widget in (self.drop_zone, self.drop_hint, self.tab_send):
            try:
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", self._on_drop)
                widget.dnd_bind("<<DropEnter>>", self._on_drop_enter)
                widget.dnd_bind("<<DropLeave>>", self._on_drop_leave)
            except (AttributeError, tk.TclError):
                pass

    def _on_drop_enter(self, _event=None):
        """Файл заносят над окном — подсвечиваем зону."""
        try:
            self.drop_zone.configure(highlightbackground=ACCENT)
        except tk.TclError:
            pass
        # tkdnd ждёт ответа, что с файлом можно делать.
        return "copy"

    def _on_drop_leave(self, _event=None):
        try:
            self.drop_zone.configure(highlightbackground=BORDER)
        except tk.TclError:
            pass

    def _on_drop(self, event):
        """Файл или папка брошены в окно.

        tkdnd отдаёт список элементов; внутри элемента может быть
        несколько путей — так выглядит перетаскивание сразу нескольких
        файлов. Разбирать элемент на части нужно осторожно: в пути
        есть обратные слэши, а для Tcl это знаки экранирования.
        """
        try:
            parts = self.tk.splitlist(event.data)
        except tk.TclError:
            parts = [event.data]
        files: list[Path] = []
        for part in parts:
            raw = str(part).strip()
            candidate = Path(raw.strip("{}"))
            values = [part]
            if not (candidate.is_file() or candidate.is_dir()):
                # Похоже, в элементе несколько путей — разбираем список.
                try:
                    values = self.tk.splitlist(raw)
                except tk.TclError:
                    values = [part]
            for value in values:
                path = Path(str(value).strip().strip("{}"))
                if path.is_dir():
                    files.extend(outbox_mod.collect_folder(path))
                elif path.is_file():
                    files.append(path)
        self._on_drop_leave()
        self._send_paths(files)
        return "copy"

    # ------------------------------------------------------------------
    # Отправка
    # ------------------------------------------------------------------
    def _send_paths(self, paths):
        """Кладёт файлы в очередь отправки."""
        files = [Path(p) for p in paths if p and Path(p).is_file()]
        if not files:
            self._set_status("status_nothing_to_send")
            return
        added, errors = self.outbox.add_files(files)
        self._refresh_send_tree()
        if added:
            self._set_status("status_sent_to_phone", "#1a7f37")
        for path, code in errors:
            if code == "too_large":
                self._set_status("send_too_large", "#b91c1c", name=path.name)

    def _add_files(self):
        """Выбор файлов для отправки на телефон."""
        paths = filedialog.askopenfilenames(
            title=i18n.gui("dialog_send_files_title", self.language), parent=self
        )
        if paths:
            self._send_paths(paths)

    def _choose_source_folder(self):
        """Выбор папки-источника."""
        folder = filedialog.askdirectory(
            title=i18n.gui("dialog_send_folder_title", self.language), parent=self
        )
        if not folder:
            return
        self.send_folder = folder
        self._save_settings()
        self._refresh_source_label()

    def _send_folder(self):
        """Отправляет всё, что лежит в папке-источнике."""
        if not self.send_folder:
            self._set_status("status_nothing_to_send")
            return
        files = outbox_mod.collect_folder(Path(self.send_folder))
        if not files:
            self._set_status("send_folder_empty")
            return
        self._send_paths(files)
        self._set_status("status_folder_sent", "#1a7f37", count=len(files))

    def _send_text(self):
        """Отправляет набранный текст."""
        value = self.send_text_box.get("1.0", "end").strip()
        if not value:
            self._set_status("send_text_empty")
            return
        try:
            self.outbox.add_text(value)
        except ValueError:
            self._set_status("send_too_large", "#b91c1c", name="")
            return
        self.send_text_box.delete("1.0", "end")
        self._refresh_send_tree()
        self._set_status("status_sent_to_phone", "#1a7f37")

    def _send_clipboard(self):
        """Отправляет текст из буфера обмена компьютера."""
        try:
            text = clipboard.read_text()
        except Exception:  # noqa: BLE001 — буфер может быть недоступен
            text = ""
        if not text or not text.strip():
            self._set_status("status_clipboard_empty")
            return
        try:
            self.outbox.add_text(text)
        except ValueError:
            self._set_status("send_too_large", "#b91c1c", name="")
            return
        self._refresh_send_tree()
        self._set_status("status_sent_to_phone", "#1a7f37")

    def _remove_sent(self):
        """Убирает выбранные элементы из отправки."""
        for file_id in self.send_tree.selection():
            self.outbox.remove(file_id)
        self._refresh_send_tree()

    def _clear_sent(self):
        """Убирает всё, что телефон уже скачал."""
        self.outbox.clear_history()
        self._refresh_send_tree()

    def _refresh_send_tree(self):
        """Обновляет список отправленного."""
        for row in self.send_tree.get_children():
            self.send_tree.delete(row)
        lang = self.language
        for item in self.outbox.all_items():
            if item.is_text:
                first = next((line for line in item.text.splitlines() if line.strip()), "")
                name = (first.strip() or item.name)[:60]
            else:
                name = item.name
            state = "state_sent" if item.state == "sent" else "state_ready"
            self.send_tree.insert(
                "", "end", iid=item.file_id,
                values=(name, self._human_size(item.size), i18n.gui(state, lang)),
            )

    def _refresh_source_label(self):
        """Показывает выбранную папку-источник."""
        lang = self.language
        if self.send_folder:
            text = f"{i18n.gui('send_source_label', lang)}: {self.send_folder}"
        else:
            text = i18n.gui("send_source_none", lang)
        self.source_label.configure(text=text)

    # ------------------------------------------------------------------
    # Доступ из интернета
    # ------------------------------------------------------------------
    def _start_tunnel(self):
        executable = tunnel.find_cloudflared()
        if not executable:
            if not messagebox.askyesno(
                i18n.gui("dialog_cloudflared_title", self.language),
                i18n.gui("dialog_cloudflared_text", self.language),
                parent=self,
            ):
                return
            self._download_and_start_tunnel()
            return

        self.access_mode = "internet"
        self._draw_switcher()
        self._draw_access_map()
        self._update_mode_note()
        self._set_tunnel_status("tunnel_connecting", "#b45309")
        self.tunnel = tunnel.Tunnel(
            self.port,
            on_url=self._on_tunnel_url,
            on_log=self._on_tunnel_log,
            on_ready=self._on_tunnel_ready,
            on_exit=self._on_tunnel_exit,
        )
        if not self.tunnel.start(executable):
            self.tunnel = None
            # Туннель не поднялся — возвращаем локальный режим.
            self.access_mode = "local"
            self._draw_switcher()
            self._draw_access_map()
            self._set_tunnel_status("tunnel_failed", "#b91c1c")
            return

        # Через туннель запросы приходят извне — сервер их принимает.
        self.app.tunnel_active = True

    def _schedule_reconnect(self):
        """Переподключает туннель после обрыва (несколько попыток)."""
        if self._tunnel_retries >= 3:
            self._set_tunnel_status("tunnel_gave_up", "#b91c1c")
            self.access_mode = "local"
            self._draw_switcher()
            self._draw_access_map()
            self._update_mode_note()
            self._refresh_qr()
            return
        self._tunnel_retries += 1
        self._set_tunnel_status("tunnel_reconnecting", "#b45309")
        if self._reconnect_id is not None:
            self.after_cancel(self._reconnect_id)
        self._reconnect_id = self.after(5000, self._reconnect_tunnel)

    def _reconnect_tunnel(self):
        """Повторный запуск туннеля после обрыва."""
        if self.access_mode != "internet":
            return
        self._start_tunnel()
        self._set_tunnel_status("tunnel_reconnecting", "#b45309")

    def _stop_tunnel(self):
        if self.tunnel:
            self.tunnel.stop()
            self.tunnel = None
        self.app.tunnel_active = False
        self.app.tunnel_url = ""
        self.app.tunnel_ready = False
        self.access_mode = "local"
        self._draw_switcher()
        self._set_tunnel_status("access_local_state", "#555555")
        self._set_tunnel_qr_visible(False)
        self.tunnel_link.configure(text="")
        self.tunnel_link_hint.configure(text="")
        self.tunnel_link_full = ""
        self._update_mode_note()
        # Возвращаем локальный QR и локальный адрес.
        self._refresh_qr()
        self._draw_access_map()

    def _on_tunnel_url(self, url: str):
        """Адрес известен, но DNS-запись появится не сразу — ждём готовности."""
        if self.tunnel is None:
            return
        self.app.tunnel_url = url
        self.after(0, lambda: self._set_tunnel_status("tunnel_registering", "#b45309"))

    def _on_tunnel_ready(self, url: str):
        """Туннель зарегистрирован — теперь адрес работает."""
        # Событие могло прийти с запозданием: если туннель уже остановили
        # или он умер сам — показывать неработающую ссылку нельзя.
        if self.tunnel is None or not self.tunnel.running:
            return
        self.app.tunnel_ready = True
        self.app.tunnel_url = url
        self.after(0, lambda: self._show_tunnel_url(url))

    def _show_tunnel_url(self, url: str):
        """Публичный адрес: QR и ссылка заменяют локальные."""
        if self.tunnel is None or not self.tunnel.running:
            return
        link = tunnel.public_url(url, self.tokens.current(), self.language)
        # Туннель поднялся — счётчик переподключений сбрасываем.
        self._tunnel_retries = 0
        self._set_tunnel_status("tunnel_working", "#1a7f37")
        self._set_tunnel_qr_visible(True)
        self.tunnel_link_full = link
        # В надписи показываем только адрес: полная ссылка с кодом не
        # помещается в строку и рвётся посреди слова. Код остаётся в QR,
        # а всю ссылку можно скопировать кликом.
        host = link.split("?")[0]
        for scheme in ("https://", "http://"):
            if host.startswith(scheme):
                host = host[len(scheme):]
                break
        self.tunnel_link.configure(text=host)
        self.tunnel_link_hint.configure(text=i18n.gui("tunnel_link_hint", self.language))
        self._update_mode_note()
        self._draw_access_map()
        # Локальный адрес сейчас не нужен: QR ведёт в интернет.
        self.url_label.configure(text="")
        try:
            image = qrmake.build_qr_image(link, box_size=4, border=2)
            image = image.resize((QR_SIZE, QR_SIZE), Image.NEAREST)
            self.tunnel_photo = ImageTk.PhotoImage(image)
            small = image.resize((QR_SIZE_SEND, QR_SIZE_SEND), Image.NEAREST)
            self.tunnel_photo_send = ImageTk.PhotoImage(small)
            self._show_qr_photo(self.tunnel_photo, self.tunnel_photo_send)
        except Exception:
            self._show_qr_photo(None)

        self.send_qr_caption.configure(text=host)

    def _on_tunnel_log(self, line: str):
        """Вывод туннеля: пишем в журнал и ловим настоящие ошибки.

        cloudflared в обычном режиме пишет и предупреждения (например,
        «QUIC connection failed» — UDP у нас закрыт, поэтому туннель идёт
        по HTTP/2). Ошибкой считаем только уровень ERR, иначе окно
        краснеет на живом, работающем туннеле.
        """
        if not line:
            return
        config.append_tunnel_log(line)
        self.events.put(("tunnel_log", line))

    def _on_tunnel_exit(self):
        """cloudflared завершился сам — туннеля больше нет."""
        self.events.put(("tunnel_exit", None))

    def _copy_tunnel_link(self, _event=None):
        link = self.tunnel_link_full or self.tunnel_link.cget("text")
        if link:
            self.clipboard_clear()
            self.clipboard_append(link)
            self._set_tunnel_status("tunnel_link_copied", "#1a7f37")

    def _download_and_start_tunnel(self):
        """Скачивает cloudflared в фоне и включает туннель."""
        self._set_tunnel_status("tunnel_downloading", "#b45309")

        def worker():
            try:
                def progress(done: int, total: int):
                    percent = int(done * 100 / total) if total else 0
                    self.after(0, lambda p=percent: self._set_tunnel_status(
                        "tunnel_downloading_progress", "#b45309", percent=p))
                tunnel.download_cloudflared(progress)
            except Exception as exc:
                self.after(0, lambda e=exc: self._set_tunnel_status(
                    "tunnel_download_error", "#b91c1c", error=e))
                return
            self.after(0, self._start_tunnel)

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------
    # О программе
    # ------------------------------------------------------------------
    def _show_about(self):
        """Открывает окно «О программе» с просьбой о донате."""
        if self.about_window is not None and self.about_window.winfo_exists():
            self.about_window.lift()
            self.about_window.focus_force()
            return

        win = tk.Toplevel(self)
        win.title(i18n.gui("about_title", self.language))
        win.transient(self)
        win.resizable(False, False)
        win.configure(background=CARD)
        self.about_window = win

        frame = ttk.Frame(win, style="Card.TFrame", padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="DuoDrop", style="AboutTitle.TLabel").pack(anchor="w")
        self.about_version_label = ttk.Label(
            frame, text="", style="CardMuted.TLabel"
        )
        self.about_version_label.pack(anchor="w", pady=(2, 10))

        self.about_desc_label = ttk.Label(
            frame, text="", wraplength=430, justify="left", style="Card.TLabel"
        )
        self.about_desc_label.pack(anchor="w", fill="x")

        # Подпись автора — под описанием программы.
        self.about_author_label = ttk.Label(
            frame, text="", style="CardMuted.TLabel"
        )
        self.about_author_label.pack(anchor="w", pady=(8, 0))

        ttk.Label(
            frame,
            text=i18n.gui("about_donate_title", self.language),
            style="Section.TLabel",
        ).pack(anchor="w", pady=(14, 2))
        self.about_hint_label = ttk.Label(
            frame, text="", style="CardMuted.TLabel", wraplength=430, justify="left"
        )
        self.about_hint_label.pack(anchor="w", fill="x")

        # Ссылка на страницу поддержки — открывается в браузере по клику.
        self.donate_link = ttk.Label(
            frame, text="", style="Link.TLabel", cursor="hand2"
        )
        self.donate_link.pack(anchor="w", pady=(8, 0))
        self.donate_link.bind("<Button-1>", self._open_donate_link)

        # Текст просьбы о донате пользователь может править прямо здесь.
        self.about_text_widget = tk.Text(
            frame, height=6, width=58, wrap="word", font=("Segoe UI", 10),
            background=CARD, foreground=TEXT, relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=ACCENT, insertbackground=TEXT, padx=8, pady=6,
        )
        self.about_text_widget.pack(fill="both", expand=True, pady=(8, 0))
        self.about_text_widget.insert("1.0", self._about_text_value())

        buttons = ttk.Frame(frame, style="Card.TFrame")
        buttons.pack(fill="x", pady=(10, 0))
        self.about_save_button = ttk.Button(
            buttons, text="", command=self._save_about_text, style="Accent.TButton"
        )
        self.about_save_button.pack(side="left")
        self.about_copy_button = ttk.Button(buttons, text="", command=self._copy_about_text)
        self.about_copy_button.pack(side="left", padx=(8, 0))
        self.about_close_button = ttk.Button(buttons, text="", command=win.destroy)
        self.about_close_button.pack(side="right")

        self.about_status = ttk.Label(frame, text="", style="Card.TLabel", foreground="#1a7f37")
        self.about_status.pack(anchor="w", pady=(6, 0))

        self._apply_about_language()

    def _open_donate_link(self, _event=None):
        """Открывает страницу поддержки в браузере."""
        webbrowser.open(DONATE_URL)
        self.about_status.configure(
            text=i18n.gui("about_link_opened", self.language), foreground="#1a7f37"
        )

    def _about_text_value(self) -> str:
        """Текст просьбы о донате: сохранённый или шаблон по умолчанию."""
        stored = (self.settings.get("about_text") or "").strip()
        return stored or i18n.gui("about_default_text", self.language)

    def _save_about_text(self):
        """Сохраняет текст просьбы о донате."""
        text = self.about_text_widget.get("1.0", "end").strip()
        self.settings["about_text"] = text
        self._save_settings()
        self.about_status.configure(
            text=i18n.gui("about_saved", self.language), foreground="#1a7f37"
        )

    def _copy_about_text(self):
        """Копирует текст просьбы о донате в буфер обмена."""
        text = self.about_text_widget.get("1.0", "end").strip()
        if not text:
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.about_status.configure(
            text=i18n.gui("about_copied", self.language), foreground="#1a7f37"
        )

    def _apply_about_language(self):
        """Переводит окно «О программе», если оно открыто."""
        if self.about_window is None or not self.about_window.winfo_exists():
            return
        lang = self.language
        self.about_window.title(i18n.gui("about_title", lang))
        self.about_version_label.configure(
            text=i18n.gui("about_version", lang).format(version=VERSION)
        )
        self.about_desc_label.configure(text=i18n.gui("about_desc", lang))
        self.about_author_label.configure(text=i18n.gui("about_author", lang))
        self.about_hint_label.configure(text=i18n.gui("about_donate_hint", lang))
        self.donate_link.configure(
            text=f"{i18n.gui('about_donate_link', lang)} — {DONATE_URL}"
        )
        self.about_save_button.configure(text=i18n.gui("about_save", lang))
        self.about_copy_button.configure(text=i18n.gui("about_copy", lang))
        self.about_close_button.configure(text=i18n.gui("about_close", lang))

    # ------------------------------------------------------------------
    # Папка и доступ
    # ------------------------------------------------------------------
    def _open_target_folder(self):
        """Открывает папку назначения в проводнике."""
        try:
            self.target_dir.mkdir(parents=True, exist_ok=True)
            os.startfile(str(self.target_dir))
        except (OSError, AttributeError) as exc:
            messagebox.showerror(
                i18n.gui("dialog_folder_error_title", self.language), str(exc), parent=self
            )

    # ------------------------------------------------------------------
    # События сервера и завершение
    # ------------------------------------------------------------------
    def _on_server_event(self, kind: str, payload):
        """Вызывается из HTTP-потока — только складывает событие в очередь."""
        self.events.put((kind, payload))

    def _on_close(self):
        # Отменяем отложенный опрос: иначе после закрытия окна Tk
        # жалуется «invalid command name ..._tick».
        try:
            if self._tick_id is not None:
                self.after_cancel(self._tick_id)
                self._tick_id = None
        except Exception:
            pass
        try:
            if self._reconnect_id is not None:
                self.after_cancel(self._reconnect_id)
                self._reconnect_id = None
        except Exception:
            pass
        try:
            if self.tunnel:
                self.tunnel.stop()
        except Exception:
            pass
        try:
            self.app.stop()
        except Exception:
            pass
        self.destroy()


def main():
    # Правило брандмауэра: без него телефон не достучится до компьютера.
    firewall_ok = firewall.ensure_rule()
    app = DuoDropApp(firewall_ok=firewall_ok)
    app.mainloop()


if __name__ == "__main__":
    main()
