"""Конфигурация DuoDrop.

Все рабочие пути считаются от профиля пользователя, а не от каталога
программы: одна и та же сборка должна работать на чужом компьютере,
где другой профиль и другой каталог «Загрузки».
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import i18n

APP_NAME = "DuoDrop"
APP_TITLE = "DuoDrop — файлы с телефона и на телефон"

# Автор программы — показывается в окне «О программе» и в README.
AUTHOR = "Malkevich"

# Прежнее название программы. Служебная папка со старым именем
# остаётся на месте, но настройки из неё переносятся автоматически.
LEGACY_APP_NAME = "Photodrop"

# Версия программы — показывается в окне «О программе».
VERSION = "1.1"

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

# Служебная папка прежней версии программы — только для чтения при переносе.
LEGACY_APPDATA_DIR = APPDATA_DIR.parent / LEGACY_APP_NAME

# Внешние программы (cloudflared) — отдельная папка внутри служебной.
TOOLS_DIR = APPDATA_DIR / "tools"

# Прежняя папка с внешними программами — запасной источник cloudflared.
LEGACY_TOOLS_DIR = LEGACY_APPDATA_DIR / "tools"

# Журнал вывода cloudflared: по нему видно, что происходит с туннелем.
TUNNEL_LOG_FILE = APPDATA_DIR / "tunnel.log"
TUNNEL_LOG_MAX_BYTES = 256 * 1024

# Куда складываем принятые фото.
DOWNLOADS_DIR = Path.home() / "Downloads"

# Служебный каталог для отправки файлов на телефон: там лежат копии
# отправляемого, оригиналы на диске остаются нетронутыми.
OUTBOX_DIR = APPDATA_DIR / "outbox"

# Папка назначения фиксированная: «Загрузки\DuoDrop».
DEFAULT_FOLDER_NAME = "DuoDrop"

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


def migrate_legacy_state() -> bool:
    """Переносит состояние из прежней папки Photodrop в папку DuoDrop.

    Программа раньше называлась Photodrop и хранила всё в
    %APPDATA%\\Photodrop. Старая папка НЕ удаляется и не переносится:
    настройки и неподтверждённые файлы копируются, а оригиналы
    остаются на месте.

    Очередь отправки на телефон не переносится: программа очищает её
    при каждом запуске (после перезапуска телефон всё равно не может
    скачать старые копии — меняется код доступа).

    Папка назначения (например «Загрузки\\Photodrop») при этом не
    трогается — она остаётся как выбрал пользователь.

    Возвращает True, если что-то было скопировано.
    """
    if not LEGACY_APPDATA_DIR.is_dir():
        return False

    changed = False
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    (APPDATA_DIR / "pending").mkdir(parents=True, exist_ok=True)
    (APPDATA_DIR / "outbox").mkdir(parents=True, exist_ok=True)

    # Настройки: копия, чтобы у пользователя сохранился язык, порт
    # и выбранная папка.
    legacy_settings = LEGACY_APPDATA_DIR / "settings.json"
    if legacy_settings.is_file() and not SETTINGS_FILE.is_file():
        try:
            shutil.copy2(legacy_settings, SETTINGS_FILE)
            changed = True
        except OSError:
            pass

    # Неподтверждённые файлы: ждут, пока пользователь нажмёт «Сохранить».
    source = LEGACY_APPDATA_DIR / "pending"
    target_dir = APPDATA_DIR / "pending"
    if source.is_dir():
        target_dir.mkdir(parents=True, exist_ok=True)
        for item in source.iterdir():
            target = target_dir / item.name
            if target.exists():
                continue
            try:
                if item.is_dir():
                    shutil.copytree(item, target)
                else:
                    shutil.copy2(item, target)
                changed = True
            except OSError:
                pass

    # cloudflared (~55 МБ) копируем, чтобы не качать его заново.
    legacy_tool = LEGACY_APPDATA_DIR / "tools" / "cloudflared.exe"
    if legacy_tool.is_file() and not (TOOLS_DIR / "cloudflared.exe").is_file():
        try:
            TOOLS_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(legacy_tool, TOOLS_DIR / "cloudflared.exe")
            changed = True
        except OSError:
            pass

    return changed


def ensure_app_dirs() -> None:
    """Создаёт служебные каталоги программы."""
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    (APPDATA_DIR / "pending").mkdir(parents=True, exist_ok=True)
    (APPDATA_DIR / "outbox").mkdir(parents=True, exist_ok=True)
    migrate_legacy_state()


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
