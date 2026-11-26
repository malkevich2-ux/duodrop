"""Переводы DuoDrop: русский, английский, китайский.

Один модуль на все языки: так проще заметить, что ключ забыли
в одном из языков, — при загрузке страницы или сборке окна.

GUI — надписи в окне программы, WEB — надписи на странице телефона.
"""

from __future__ import annotations

DEFAULT_LANGUAGE = "ru"

LANGUAGES = ("ru", "en", "zh")

# Название языка в списке выбора — само на себе не переводится.
LANGUAGE_NAMES = {
    "ru": "Русский",
    "en": "English",
    "zh": "中文",
}

# Код языка для HTML-страницы (zh — это zh-CN).
HTML_LANG = {"ru": "ru", "en": "en", "zh": "zh-CN"}


def normalize(code: str | None) -> str:
    """Приводит код языка к одному из поддерживаемых."""
    value = (code or "").strip().lower()[:2]
    return value if value in LANGUAGES else DEFAULT_LANGUAGE


# ----------------------------------------------------------------------
# Надписи окна программы
# ----------------------------------------------------------------------
GUI = {
    "ru": {
        "window_title": "DuoDrop — файлы с телефона и на телефон",
        "status_starting": "Запуск…",
        "status_phone_online": "Телефон на связи",
        "status_waiting": "Ожидание телефона",
        "status_new_photo": "Новый снимок",
        "status_new_text": "Новый текст с телефона",
        "status_saved_all": "Сохранено всё",
        "access_title": "Как подключается телефон",
        "access_local": "Локально",
        "access_internet": "Через интернет",
        "access_local_state": "локальная сеть",
        "access_internet_state": "через интернет",
        "mode_note_local": "Телефон и компьютер в одной сети — интернет не нужен",
        "mode_note_internet": "Связь через интернет — работает из любой сети",
        "map_phone": "Телефон",
        "map_pc": "Компьютер",
        "map_router": "Роутер",
        "map_internet": "Интернет",
        "map_wifi": "Wi-Fi",
        "map_tunnel": "туннель",
        "map_phone_net": "интернет",
        "tunnel_connecting": "подключаемся…",
        "tunnel_working": "работает",
        "tunnel_failed": "не удалось запустить туннель",
        "tunnel_error": "ошибка туннеля",
        "tunnel_registering": "ждём регистрации… (обычно около минуты)",
        "tunnel_link_copied": "ссылка скопирована",
        "tunnel_link_hint": "клик — скопировать ссылку с кодом",
        "tunnel_downloading": "качаем cloudflared…",
        "tunnel_downloading_progress": "качаем cloudflared… {percent}%",
        "tunnel_download_error": "ошибка загрузки: {error}",
        "tunnel_ready_text": "адрес готов",
        "tunnel_reconnecting": "туннель оборвался — переподключаемся…",
        "tunnel_gave_up": "туннель не поднялся — проверьте интернет",
        "folder_frame": "Папка назначения",
        "open_folder": "Открыть папку",
        "queue_frame": "Ожидают подтверждения",
        "col_file": "Файл",
        "col_size": "Размер",
        "btn_save": "Сохранить",
        "btn_reject": "Отклонить",
        "btn_save_all": "Сохранить всё",
        "btn_reject_all": "Отклонить всё",
        "btn_copy": "Скопировать",
        "heic_jpg": "Конвертировать HEIC в JPG",
        "heic_on_hint": "снимки .heic сохраняются как .jpg",
        "heic_off_hint": "снимки .heic сохраняются как есть",
        "change_folder": "Изменить…",
        "text_hint": "Двойной щелчок — открыть и править",
        "text_window_title": "Текст с телефона",
        "text_window_hint": "Текст можно править — правка сохранится.",
        "btn_copy_text": "Скопировать текст",
        "btn_save_text": "Сохранить в файл",
        "text_copied": "Текст скопирован",
        "image_copied": "Картинка скопирована",
        "file_copied": "Файл скопирован",
        "copy_failed": "Скопировать не удалось",
        "text_saved": "Текст сохранён",
        "folder_changed": "Папка изменена",
        "dialog_folder_title": "Папка назначения",
        "chars": "симв.",
        "bottom_hint": "Файл попадает в папку только после нажатия «Сохранить».",
        "wifi_hidden": "Wi-Fi: имя сети скрыто системой",
        "qr_hint_title": "Наведи камеру телефона на код",
        "vpn_warning": "выключи VPN",
        "qr_unavailable": "QR недоступен",
        "firewall_warning": (
            "Брандмауэр может не пустить телефон: запустите программу "
            "от имени администратора (или разрешите входящие вручную)."
        ),
        "dialog_cloudflared_title": "Нужен cloudflared",
        "dialog_cloudflared_text": (
            "Внешняя программа cloudflared не найдена.\n\n"
            "Скачать её сейчас? Это около 55 МБ, нужно один раз."
        ),
        "dialog_folder_error_title": "Не удалось открыть папку",
        "about_button": "О программе",
        "about_title": "DuoDrop — о программе",
        "about_version": "Версия {version}",
        "about_author": "Автор: Malkevich",
        "about_desc": (
            "Программа принимает фото и любые файлы с телефона: по локальной "
            "сети или из интернета. Файл попадает в папку только после "
            "подтверждения на компьютере. Вкладка «На телефон» работает "
            "в обратную сторону: файлы, текст и ссылки уходят с компьютера "
            "на телефон."
        ),
        "about_donate_title": "Поддержать разработку",
        "about_donate_hint": (
            "Напишите здесь, как помочь проекту: ссылка на донат, кошелёк "
            "или канал. Текст сохраняется в программе."
        ),
        "about_donate_link": "Поддержать на Boosty",
        "about_link_opened": "страница поддержки открыта",
        "about_default_text": (
            "DuoDrop — бесплатная программа без рекламы и подписок. "
            "Если она оказалась полезна, буду рад поддержке: "
            "https://boosty.to/malkevich/donate"
        ),
        "about_save": "Сохранить",
        "about_saved": "Текст сохранён",
        "about_copy": "Скопировать текст",
        "about_copied": "Текст скопирован",
        "about_close": "Закрыть",
        "tab_receive": "Приём",
        "tab_send": "На телефон",
        "send_frame": "Отправить на телефон",
        "send_qr_frame": "QR-код для телефона",
        "send_qr_title": "Отсканируйте камерой телефона",
        "send_qr_hint": (
            "На странице телефона появится карточка «С компьютера» — "
            "оттуда забирают отправленные файлы и текст."
        ),
        "send_qr_frame": "QR-код для телефона",
        "send_qr_title": "Отсканируйте камерой телефона",
        "send_qr_hint": (
            "На странице телефона появится карточка «С компьютера» — "
            "оттуда забирают отправленные файлы и текст."
        ),
        "send_drop_hint": "Перетащите файлы сюда",
        "send_drop_hint_no_dnd": "Перетаскивание недоступно — выберите файлы кнопкой",
        "btn_add_files": "Добавить файлы…",
        "btn_choose_folder": "Выбрать папку…",
        "btn_send_folder": "Отправить всё из папки",
        "send_source_none": "папка не выбрана",
        "send_source_label": "Папка-источник",
        "dialog_send_files_title": "Файлы для отправки на телефон",
        "dialog_send_folder_title": "Папка-источник для отправки на телефон",
        "status_file_taken": "Файл скачан на телефон",
        "send_text_label": "Текст или ссылка",
        "btn_send_text_pc": "Отправить текст",
        "btn_send_clipboard": "Из буфера обмена",
        "send_queue_frame": "Отправка на телефон",
        "col_name": "Имя",
        "col_state": "Состояние",
        "state_ready": "ждёт",
        "state_sent": "скачан",
        "btn_remove": "Убрать",
        "btn_clear_sent": "Очистить отправленное",
        "send_hint": (
            "Копия удаляется после скачивания — оригинал не трогаем."
        ),
        "status_sent_to_phone": "Отправлено на телефон",
        "status_folder_sent": "Из папки отправлено: {count}",
        "status_clipboard_empty": "В буфере обмена нет текста",
        "status_nothing_to_send": "Нечего отправлять",
        "send_too_large": "Файл слишком большой: {name}",
        "send_folder_empty": "В папке нет файлов",
        "send_text_empty": "Введите текст",
        "size_b": "Б",
        "size_kb": "КБ",
        "size_mb": "МБ",
    },
    "en": {
        "window_title": "DuoDrop — files to and from your phone",
        "status_starting": "Starting…",
        "status_phone_online": "Phone is online",
        "status_waiting": "Waiting for phone",
        "status_new_photo": "New photo",
        "status_new_text": "New text from the phone",
        "status_saved_all": "All saved",
        "access_title": "How the phone connects",
        "access_local": "Local",
        "access_internet": "Via internet",
        "access_local_state": "local network",
        "access_internet_state": "via internet",
        "mode_note_local": "Phone and computer are on one network — no internet needed",
        "mode_note_internet": "Connection through the internet — works from any network",
        "map_phone": "Phone",
        "map_pc": "Computer",
        "map_router": "Router",
        "map_internet": "Internet",
        "map_wifi": "Wi-Fi",
        "map_tunnel": "tunnel",
        "map_phone_net": "internet",
        "tunnel_connecting": "connecting…",
        "tunnel_working": "working",
        "tunnel_failed": "could not start the tunnel",
        "tunnel_error": "tunnel error",
        "tunnel_registering": "waiting for registration… (about a minute)",
        "tunnel_link_copied": "link copied",
        "tunnel_link_hint": "click to copy the link with the code",
        "tunnel_downloading": "downloading cloudflared…",
        "tunnel_downloading_progress": "downloading cloudflared… {percent}%",
        "tunnel_download_error": "download error: {error}",
        "tunnel_ready_text": "address ready",
        "tunnel_reconnecting": "the tunnel dropped - reconnecting…",
        "tunnel_gave_up": "the tunnel could not be raised - check the internet",
        "folder_frame": "Target folder",
        "open_folder": "Open folder",
        "queue_frame": "Awaiting confirmation",
        "col_file": "File",
        "col_size": "Size",
        "btn_save": "Save",
        "btn_reject": "Reject",
        "btn_save_all": "Save all",
        "btn_reject_all": "Reject all",
        "btn_copy": "Copy",
        "heic_jpg": "Convert HEIC to JPG",
        "heic_on_hint": ".heic snapshots are saved as .jpg",
        "heic_off_hint": ".heic snapshots are saved as they are",
        "change_folder": "Change…",
        "text_hint": "Double-click to open and edit",
        "text_window_title": "Text from the phone",
        "text_window_hint": "You can edit the text — your changes are kept.",
        "btn_copy_text": "Copy text",
        "btn_save_text": "Save to file",
        "text_copied": "Text copied",
        "image_copied": "Image copied",
        "file_copied": "File copied",
        "copy_failed": "Could not copy",
        "text_saved": "Text saved",
        "folder_changed": "Folder changed",
        "dialog_folder_title": "Target folder",
        "chars": "chars",
        "bottom_hint": "A file lands in the folder only after you press «Save».",
        "wifi_hidden": "Wi-Fi: network name hidden by the system",
        "qr_hint_title": "Point the phone camera at the code",
        "vpn_warning": "turn off VPN",
        "qr_unavailable": "QR unavailable",
        "firewall_warning": (
            "The firewall may block the phone: run the program as administrator "
            "(or allow incoming connections manually)."
        ),
        "dialog_cloudflared_title": "cloudflared is required",
        "dialog_cloudflared_text": (
            "The external cloudflared program was not found.\n\n"
            "Download it now? About 55 MB, needed only once."
        ),
        "dialog_folder_error_title": "Could not open the folder",
        "about_button": "About",
        "about_title": "DuoDrop — about",
        "about_version": "Version {version}",
        "about_author": "Author: Malkevich",
        "about_desc": (
            "The program receives photos and any files from your phone: over "
            "the local network or from the internet. A file lands in the "
            "folder only after you confirm it on the computer. The “To "
            "phone” tab works the other way round: files, text and links "
            "go from the computer to the phone."
        ),
        "about_donate_title": "Support development",
        "about_donate_hint": (
            "Write here how to support the project: a donation link, a wallet "
            "or a channel. The text is saved in the program."
        ),
        "about_donate_link": "Support on Boosty",
        "about_link_opened": "support page opened",
        "about_default_text": (
            "DuoDrop is free, with no ads and no subscriptions. If it has "
            "been useful to you, I would be glad to accept support: "
            "https://boosty.to/malkevich/donate"
        ),
        "about_save": "Save",
        "about_saved": "Text saved",
        "about_copy": "Copy text",
        "about_copied": "Text copied",
        "about_close": "Close",
        "tab_receive": "Receive",
        "tab_send": "To phone",
        "send_frame": "Send to phone",
        "send_qr_frame": "QR code for your phone",
        "send_qr_title": "Scan it with your phone camera",
        "send_qr_hint": (
            "The phone page will show a “From the computer” card — "
            "that is where the sent files and texts are taken from."
        ),
        "send_qr_frame": "QR code for your phone",
        "send_qr_title": "Scan it with your phone camera",
        "send_qr_hint": (
            "The phone page will show a “From the computer” card — "
            "that is where the sent files and texts are taken from."
        ),
        "send_drop_hint": "Drag files here",
        "send_drop_hint_no_dnd": "Drag and drop is unavailable — pick files with the button",
        "btn_add_files": "Add files…",
        "btn_choose_folder": "Choose folder…",
        "btn_send_folder": "Send everything from the folder",
        "send_source_none": "no folder chosen",
        "send_source_label": "Source folder",
        "dialog_send_files_title": "Files to send to the phone",
        "dialog_send_folder_title": "Source folder to send to the phone",
        "status_file_taken": "The file was downloaded on the phone",
        "send_text_label": "Text or a link",
        "btn_send_text_pc": "Send text",
        "btn_send_clipboard": "From clipboard",
        "send_queue_frame": "Sending to the phone",
        "col_name": "Name",
        "col_state": "State",
        "state_ready": "waiting",
        "state_sent": "downloaded",
        "btn_remove": "Remove",
        "btn_clear_sent": "Clear sent",
        "send_hint": (
            "The copy is deleted after the download — the original is safe."
        ),
        "status_sent_to_phone": "Sent to the phone",
        "status_folder_sent": "Sent from the folder: {count}",
        "status_clipboard_empty": "The clipboard has no text",
        "status_nothing_to_send": "Nothing to send",
        "send_too_large": "File is too large: {name}",
        "send_folder_empty": "The folder has no files",
        "send_text_empty": "Enter some text",
        "size_b": "B",
        "size_kb": "KB",
        "size_mb": "MB",
    },
    "zh": {
        "window_title": "DuoDrop — 手机与电脑互传文件",
        "status_starting": "启动中…",
        "status_phone_online": "手机已连接",
        "status_waiting": "等待手机连接",
        "status_new_photo": "新照片",
        "status_new_text": "手机发来的新文本",
        "status_saved_all": "已全部保存",
        "access_title": "手机如何连接",
        "access_local": "局域网",
        "access_internet": "通过互联网",
        "access_local_state": "局域网",
        "access_internet_state": "通过互联网",
        "mode_note_local": "手机和电脑在同一网络中——无需互联网",
        "mode_note_internet": "通过互联网连接——在任何网络中都可以使用",
        "map_phone": "手机",
        "map_pc": "电脑",
        "map_router": "路由器",
        "map_internet": "互联网",
        "map_wifi": "Wi-Fi",
        "map_tunnel": "隧道",
        "map_phone_net": "互联网",
        "tunnel_connecting": "连接中…",
        "tunnel_working": "运行中",
        "tunnel_failed": "无法启动隧道",
        "tunnel_error": "隧道错误",
        "tunnel_registering": "正在注册…（通常约需一分钟）",
        "tunnel_link_copied": "链接已复制",
        "tunnel_link_hint": "点击复制带代码的链接",
        "tunnel_downloading": "正在下载 cloudflared…",
        "tunnel_downloading_progress": "正在下载 cloudflared… {percent}%",
        "tunnel_download_error": "下载错误：{error}",
        "tunnel_ready_text": "地址已就绪",
        "tunnel_reconnecting": "隧道断开——正在重新连接…",
        "tunnel_gave_up": "隧道无法建立——请检查网络",
        "folder_frame": "目标文件夹",
        "open_folder": "打开文件夹",
        "queue_frame": "等待确认",
        "col_file": "文件",
        "col_size": "大小",
        "btn_save": "保存",
        "btn_reject": "拒绝",
        "btn_save_all": "全部保存",
        "btn_reject_all": "全部拒绝",
        "btn_copy": "复制",
        "heic_jpg": "HEIC 转为 JPG",
        "heic_on_hint": ".heic 照片将保存为 .jpg",
        "heic_off_hint": ".heic 照片将按原样保存",
        "change_folder": "更改…",
        "text_hint": "双击打开并编辑",
        "text_window_title": "手机发来的文本",
        "text_window_hint": "文本可以编辑——修改会被保存。",
        "btn_copy_text": "复制文本",
        "btn_save_text": "保存到文件",
        "text_copied": "文本已复制",
        "image_copied": "图片已复制",
        "file_copied": "文件已复制",
        "copy_failed": "复制失败",
        "text_saved": "文本已保存",
        "folder_changed": "文件夹已更改",
        "dialog_folder_title": "目标文件夹",
        "chars": "字",
        "bottom_hint": "只有在按下“保存”后，文件才会进入文件夹。",
        "wifi_hidden": "Wi-Fi：系统隐藏了网络名称",
        "qr_hint_title": "用手机摄像头对准二维码",
        "vpn_warning": "请关闭 VPN",
        "qr_unavailable": "二维码不可用",
        "firewall_warning": (
            "防火墙可能拦截手机：请以管理员身份运行程序"
            "（或手动允许传入连接）。"
        ),
        "dialog_cloudflared_title": "需要 cloudflared",
        "dialog_cloudflared_text": (
            "未找到外部程序 cloudflared。\n\n"
            "现在下载吗？约 55 MB，只需下载一次。"
        ),
        "dialog_folder_error_title": "无法打开文件夹",
        "about_button": "关于",
        "about_title": "DuoDrop — 关于",
        "about_version": "版本 {version}",
        "about_author": "作者：Malkevich",
        "about_desc": (
            "程序从手机接收照片和任意文件：可以通过局域网，也可以从互联网。"
            "只有在电脑上确认后，文件才会进入文件夹。"
            "“发送到手机”标签页则相反：文件、文字和链接从电脑发送到手机。"
        ),
        "about_donate_title": "支持开发",
        "about_donate_hint": (
            "在这里写明如何支持本项目：赞助链接、钱包或频道。文字会保存在程序里。"
        ),
        "about_donate_link": "在 Boosty 支持",
        "about_link_opened": "支持页面已打开",
        "about_default_text": (
            "DuoDrop 是完全免费、无广告、无订阅的程序。"
            "如果它对你有用，欢迎支持一下："
            "https://boosty.to/malkevich/donate"
        ),
        "about_save": "保存",
        "about_saved": "文字已保存",
        "about_copy": "复制文字",
        "about_copied": "文字已复制",
        "about_close": "关闭",
        "tab_receive": "接收",
        "tab_send": "发送到手机",
        "send_frame": "发送到手机",
        "send_qr_frame": "手机二维码",
        "send_qr_title": "用手机相机扫描",
        "send_qr_hint": (
            "手机页面会出现“来自电脑”卡片，已发送的文件和文字就在那里。"
        ),
        "send_qr_frame": "手机二维码",
        "send_qr_title": "用手机相机扫描",
        "send_qr_hint": (
            "手机页面会出现“来自电脑”卡片，已发送的文件和文字就在那里。"
        ),
        "send_drop_hint": "把文件拖到这里",
        "send_drop_hint_no_dnd": "拖放不可用 — 请用按钮选择文件",
        "btn_add_files": "添加文件…",
        "btn_choose_folder": "选择文件夹…",
        "btn_send_folder": "发送文件夹内全部文件",
        "send_source_none": "未选择文件夹",
        "send_source_label": "源文件夹",
        "dialog_send_files_title": "要发送到手机的文件",
        "dialog_send_folder_title": "要发送到手机的源文件夹",
        "status_file_taken": "文件已在手机上下载",
        "send_text_label": "文本或链接",
        "btn_send_text_pc": "发送文本",
        "btn_send_clipboard": "从剪贴板获取",
        "send_queue_frame": "发送到手机",
        "col_name": "名称",
        "col_state": "状态",
        "state_ready": "等待中",
        "state_sent": "已下载",
        "btn_remove": "移除",
        "btn_clear_sent": "清空已发送",
        "send_hint": (
            "下载后副本会删除，原文件不受影响。"
        ),
        "status_sent_to_phone": "已发送到手机",
        "status_folder_sent": "已从文件夹发送：{count}",
        "status_clipboard_empty": "剪贴板里没有文字",
        "status_nothing_to_send": "没有可发送的内容",
        "send_too_large": "文件太大：{name}",
        "send_folder_empty": "文件夹里没有文件",
        "send_text_empty": "请输入文本",
        "size_b": "字节",
        "size_kb": "KB",
        "size_mb": "MB",
    },
}


# ----------------------------------------------------------------------
# Надписи страницы телефона
# ----------------------------------------------------------------------
WEB = {
    "ru": {
        "folder": "Папка на компьютере:",
        "btn_camera": "Сделать фото",
        "btn_gallery": "Выбрать из галереи",
        "btn_files": "Выбрать файлы (любые)",
        "picked": "Выбрано",
        "empty_picked": "Пока ничего не выбрано",
        "btn_send": "Отправить на компьютер",
        "btn_clear": "Очистить",
        "sent": "Отправленные",
        "empty_sent": "Пока пусто",
        "live": "связь…",
        "file_count": "{count} файл(ов)",
        "st_saved": "сохранено",
        "st_rejected": "отклонено",
        "st_failed": "ошибка",
        "st_uploading": "отправляется",
        "st_pending": "ждёт подтверждения",
        "live_online": "компьютер на связи",
        "live_offline": "нет связи с компьютером",
        "saved_to": "Сохранено: {path}",
        "text_title": "Отправить текст или ссылку",
        "text_placeholder": "Вставьте текст, пароль или ссылку",
        "btn_send_text": "Отправить текст",
        "text_sent": "Текст отправлен",
        "text_empty": "Введите текст",
        "frompc_title": "С компьютера",
        "frompc_empty": "Компьютер пока ничего не отправил",
        "frompc_download": "Скачать",
        "frompc_share": "Поделиться",
        "frompc_download_all": "Скачать всё",
        "frompc_copy_text": "Копировать текст",
        "frompc_copy_done": "Текст скопирован",
        "frompc_copy_failed": "Скопируйте текст вручную",
        "frompc_share_failed": "Этот браузер не умеет отправлять файлы",
        "size_b": "Б",
    },
    "en": {
        "folder": "Folder on the computer:",
        "btn_camera": "Take a photo",
        "btn_gallery": "Choose from gallery",
        "btn_files": "Choose files (any type)",
        "picked": "Selected",
        "empty_picked": "Nothing selected yet",
        "btn_send": "Send to computer",
        "btn_clear": "Clear",
        "sent": "Sent",
        "empty_sent": "Nothing here yet",
        "live": "connecting…",
        "file_count": "{count} file(s)",
        "st_saved": "saved",
        "st_rejected": "rejected",
        "st_failed": "error",
        "st_uploading": "sending",
        "st_pending": "awaiting confirmation",
        "live_online": "computer is online",
        "live_offline": "no connection to the computer",
        "saved_to": "Saved: {path}",
        "text_title": "Send text or a link",
        "text_placeholder": "Paste text, a password or a link",
        "btn_send_text": "Send text",
        "text_sent": "Text sent",
        "text_empty": "Enter some text",
        "frompc_title": "From the computer",
        "frompc_empty": "The computer has not sent anything yet",
        "frompc_download": "Download",
        "frompc_share": "Share",
        "frompc_download_all": "Download all",
        "frompc_copy_text": "Copy text",
        "frompc_copy_done": "Text copied",
        "frompc_copy_failed": "Copy the text manually",
        "frompc_share_failed": "This browser cannot share files",
        "size_b": "B",
    },
    "zh": {
        "folder": "电脑上的文件夹：",
        "btn_camera": "拍照",
        "btn_gallery": "从相册选择",
        "btn_files": "选择文件（任意类型）",
        "picked": "已选择",
        "empty_picked": "尚未选择任何内容",
        "btn_send": "发送到电脑",
        "btn_clear": "清除",
        "sent": "已发送",
        "empty_sent": "暂无内容",
        "live": "连接中…",
        "file_count": "{count} 个文件",
        "st_saved": "已保存",
        "st_rejected": "已拒绝",
        "st_failed": "错误",
        "st_uploading": "发送中",
        "st_pending": "等待确认",
        "live_online": "电脑已连接",
        "live_offline": "无法连接电脑",
        "saved_to": "已保存：{path}",
        "text_title": "发送文本或链接",
        "text_placeholder": "粘贴文本、密码或链接",
        "btn_send_text": "发送文本",
        "text_sent": "文本已发送",
        "text_empty": "请输入文本",
        "frompc_title": "来自电脑",
        "frompc_empty": "电脑还没有发送内容",
        "frompc_download": "下载",
        "frompc_share": "分享",
        "frompc_download_all": "全部下载",
        "frompc_copy_text": "复制文本",
        "frompc_copy_done": "文本已复制",
        "frompc_copy_failed": "请手动复制文本",
        "frompc_share_failed": "此浏览器不支持发送文件",
        "size_b": "字节",
    },
}


def gui(key: str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Надпись окна программы."""
    table = GUI.get(normalize(lang), GUI[DEFAULT_LANGUAGE])
    return table.get(key, key)


def web(key: str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Надпись страницы телефона."""
    table = WEB.get(normalize(lang), WEB[DEFAULT_LANGUAGE])
    return table.get(key, key)
