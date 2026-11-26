"""Конфигурация Photodrop.

Все рабочие пути считаются от профиля пользователя, а не от каталога
программы: одна и та же сборка должна работать на чужом компьютере,
где другой профиль и другой каталог «Загрузки».
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import i18n

APP_NAME = "Photodrop"
APP_TITLE = "Photodrop — приём фото с телефона"

# Версия программы — показывается в окне «О программе».
VERSION = "1.0"

# Язык интерфейса по умолчанию.
DEFAULT_LANGUAGE = i18n.DEFAULT_LANGUAGE

# Каталог с кодом и ресурсами. В собранном .exe это распакованная
# папка во временном каталоге, поэтому писать туда нельзя.
BASE_DIR = Path(__file__).resolve().parent

# Настройки и состояние живут в профиле пользователя.
APPDATA_DIR = (
    Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")) / APP_NAME
)
SETTINGS_FILE = APPDATA_DIR / "settings.json"

# Журнал вывода cloudflared: по нему видно, что происходит с туннелем.
TUNNEL_LOG_FILE = APPDATA_DIR / "tunnel.log"
TUNNEL_LOG_MAX_BYTES = 256 * 1024

# Куда складываем принятые фото.
DOWNLOADS_DIR = Path.home() / "Downloads"

# Служебный каталог для отправки файлов на телефон: там лежат копии
# отправляемого, оригиналы на диске остаются нетронутыми.
OUTBOX_DIR = APPDATA_DIR / "outbox"

# Папка назначения фиксированная: «Загрузки\Photodrop».
DEFAULT_FOLDER_NAME = "Photodrop"

# Сколько недавних папок помнить в выпадающем списке.
RECENT_FOLDERS_LIMIT = 4

# Основной порт и количество запасных, если основной занят.
DEFAULT_PORT = 8765
PORT_SEARCH_SPAN = 30

# Токен доступа: длина и время жизни.
TOKEN_LENGTH = 16
TOKEN_TTL_SECONDS = 3600

# Ограничение на подбор токена: столько неудач с одного адреса — бан.
RATE_LIMIT_FAILS = 20
RATE_LIMIT_BAN_SECONDS = 300

# Максимальный размер одного снимка.
MAX_UPLOAD_BYTES = 64 * 1024 * 1024

# Максимальный размер текста или ссылки, присланных с телефона.
MAX_TEXT_BYTES = 256 * 1024

# Расширение по MIME-типу, если имя файла пришло без расширения.
MIME_TO_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "image/tiff": ".tiff",
    "application/pdf": ".pdf",
    "application/zip": ".zip",
    "application/x-rar-compressed": ".rar",
    "application/x-7z-compressed": ".7z",
    "application/gzip": ".gz",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-powerpoint": ".ppt",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "application/json": ".json",
    "application/xml": ".xml",
    "text/plain": ".txt",
    "text/csv": ".csv",
    "text/html": ".html",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/ogg": ".ogg",
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/x-matroska": ".mkv",
}


def default_settings() -> dict:
    """Настройки по умолчанию."""
    return {
        "port": DEFAULT_PORT,
        "last_folder": "",
        "recent_folders": [],
        "lang": DEFAULT_LANGUAGE,
        "about_text": "",
        "heic_to_jpg": True,
        "send_folder": "",
    }


def load_settings() -> dict:
    """Читает настройки из профиля; при любой ошибке — значения по умолчанию."""
    settings = default_settings()
    try:
        if SETTINGS_FILE.is_file():
            with SETTINGS_FILE.open("r", encoding="utf-8") as fh:
                stored = json.load(fh)
            if isinstance(stored, dict):
                settings.update({k: v for k, v in stored.items() if k in settings})
    except (OSError, ValueError):
        # Повреждённый файл настроек не должен мешать запуску программы.
        pass
    return settings


def save_settings(settings: dict) -> None:
    """Сохраняет настройки в профиль пользователя."""
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    merged = default_settings()
    merged.update({k: v for k, v in settings.items() if k in merged})
    tmp = SETTINGS_FILE.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(merged, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, SETTINGS_FILE)


def ensure_app_dirs() -> None:
    """Создаёт служебные каталоги программы."""
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    (APPDATA_DIR / "pending").mkdir(parents=True, exist_ok=True)


def append_tunnel_log(line: str) -> None:
    """Дописывает строку вывода туннеля в журнал.

    Журнал не должен расти бесконечно: при превышении размера он
    обрезается с начала.
    """
    try:
        APPDATA_DIR.mkdir(parents=True, exist_ok=True)
        with TUNNEL_LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line.rstrip() + "\n")
        if TUNNEL_LOG_FILE.stat().st_size > TUNNEL_LOG_MAX_BYTES:
            data = TUNNEL_LOG_FILE.read_text(encoding="utf-8", errors="replace")
            TUNNEL_LOG_FILE.write_text(data[-TUNNEL_LOG_MAX_BYTES:], encoding="utf-8")
    except OSError:
        # Журнал — вспомогательное средство, его отсутствие не ломает работу.
        pass
