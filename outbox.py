"""Отправка файлов и текста с компьютера на телефон.

Всё, что пользователь отправляет на телефон, копируется в служебный
каталог программы (outbox). Оригиналы на диске остаются нетронутыми:
если файл удалить из папки, копия в outbox всё равно доживёт до
телефона. После того как телефон скачал файл, копия удаляется — на
компьютере остаётся только запись в истории.

Модуль общий для потока GUI и потока HTTP-сервера, поэтому все
изменения защищены блокировкой.
"""

from __future__ import annotations

import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

# Предельный размер одного отправляемого файла.
MAX_OUTBOUND_BYTES = 512 * 1024 * 1024

# Предельный общий объём копий в outbox: чтобы случайно не забить диск.
MAX_OUTBOX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024

# Предельный размер текста, отправляемого на телефон.
MAX_OUTBOUND_TEXT_BYTES = 256 * 1024

# Сколько файлов забирать из папки за один раз.
MAX_FOLDER_FILES = 1000

# Имя файла, который получит телефон, если отправлен текст.
TEXT_FILE_NAME = "photodrop-text.txt"


@dataclass
class OutboxItem:
    """Один элемент отправки: файл или текст.

    kind == "file" — копия файла лежит в outbox, телефон её скачает;
    kind == "text" — текст или ссылка, их телефон просто покажет.
    """

    file_id: str
    name: str
    size: int
    kind: str = "file"
    path: Path | None = None
    text: str = ""
    source: str = ""
    state: str = "ready"  # ready | sent
    created: float = field(default_factory=time.time)

    @property
    def is_text(self) -> bool:
        return self.kind == "text"

    def to_dict(self) -> dict:
        """Представление для интерфейса телефона."""
        payload = {
            "id": self.file_id,
            "name": self.name,
            "size": self.size,
            "kind": self.kind,
            "state": self.state,
            "created": int(self.created),
        }
        if self.is_text:
            payload["text"] = self.text
        return payload


class Outbox:
    """Реестр того, что ждёт отправки на телефон."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._items: dict[str, OutboxItem] = {}
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    # Подготовка
    # ------------------------------------------------------------------
    def prepare(self) -> None:
        """Создаёт каталог и убирает копии, оставшиеся от прошлого запуска.

        После перезапуска программы телефон всё равно не сможет скачать
        старые файлы (токен доступа меняется), поэтому незабранные копии
        только занимают место.
        """
        self.root.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._items.clear()
        for path in self.root.iterdir():
            if path.is_file():
                try:
                    path.unlink()
                except OSError:
                    pass

    # ------------------------------------------------------------------
    # Добавление
    # ------------------------------------------------------------------
    def add_file(self, source: Path) -> OutboxItem:
        """Копирует файл в outbox и возвращает запись.

        Копия делается сразу: если пользователь переместит или удалит
        оригинал, телефон всё равно получит файл.
        """
        source = Path(source)
        if not source.is_file():
            raise ValueError("not_a_file")
        size = source.stat().st_size
        if size > MAX_OUTBOUND_BYTES:
            raise ValueError("too_large")
        with self._lock:
            if self._total_size() + size > MAX_OUTBOX_TOTAL_BYTES:
                raise ValueError("outbox_full")

            file_id = uuid.uuid4().hex[:16]
            suffix = source.suffix[:12]
            target = self.root / f"{file_id}{suffix}"
            shutil.copy2(source, target)

            item = OutboxItem(
                file_id=file_id,
                name=source.name,
                size=size,
                kind="file",
                path=target,
                source=str(source),
            )
            self._items[file_id] = item
            return item

    def add_files(self, sources) -> tuple[list[OutboxItem], list[tuple[Path, str]]]:
        """Копирует несколько файлов.

        Возвращает пару: удачные элементы и список ошибок
        (путь, код ошибки).
        """
        added: list[OutboxItem] = []
        errors: list[tuple[Path, str]] = []
        for source in sources:
            try:
                added.append(self.add_file(Path(source)))
            except ValueError as exc:
                errors.append((Path(source), str(exc)))
            except OSError:
                errors.append((Path(source), "read_failed"))
        return added, errors

    def add_text(self, text: str) -> OutboxItem:
        """Добавляет текст или ссылку для телефона."""
        text = (text or "").strip()
        if not text:
            raise ValueError("empty_text")
        if len(text.encode("utf-8")) > MAX_OUTBOUND_TEXT_BYTES:
            raise ValueError("too_large")
        with self._lock:
            file_id = uuid.uuid4().hex[:16]
            item = OutboxItem(
                file_id=file_id,
                name=TEXT_FILE_NAME,
                size=len(text.encode("utf-8")),
                kind="text",
                text=text,
            )
            self._items[file_id] = item
            return item

    # ------------------------------------------------------------------
    # Чтение
    # ------------------------------------------------------------------
    def items(self) -> list[OutboxItem]:
        """Готовые к отправке элементы (файлы и тексты)."""
        with self._lock:
            return [item for item in self._items.values() if item.state == "ready"]

    def history(self) -> list[OutboxItem]:
        """Уже скачанные телефоном элементы."""
        with self._lock:
            return [item for item in self._items.values() if item.state == "sent"]

    def all_items(self) -> list[OutboxItem]:
        with self._lock:
            return list(self._items.values())

    def get(self, file_id: str) -> OutboxItem | None:
        with self._lock:
            return self._items.get(file_id)

    def _total_size(self) -> int:
        return sum(item.size for item in self._items.values() if item.state == "ready")

    # ------------------------------------------------------------------
    # Удаление
    # ------------------------------------------------------------------
    def mark_sent(self, file_id: str) -> bool:
        """Отмечает файл как скачанный и удаляет его копию.

        Оригинал пользователя на диске не трогаем — удаляется только
        копия в outbox.
        """
        with self._lock:
            item = self._items.get(file_id)
            if item is None or item.state != "ready":
                return False
            item.state = "sent"
            self._drop_copy(item)
            return True

    def remove(self, file_id: str) -> bool:
        """Убирает элемент из реестра вместе с копией."""
        with self._lock:
            item = self._items.pop(file_id, None)
            if item is None:
                return False
            self._drop_copy(item)
            return True

    def clear_history(self) -> int:
        """Убирает всё скачанное, но оставляет то, что ещё ждёт телефона."""
        with self._lock:
            sent = [item for item in self._items.values() if item.state == "sent"]
            for item in sent:
                self._items.pop(item.file_id, None)
                self._drop_copy(item)
            return len(sent)

    def clear_all(self) -> int:
        """Убирает всё: и ждущее, и скачанное."""
        with self._lock:
            count = len(self._items)
            for item in list(self._items.values()):
                self._drop_copy(item)
            self._items.clear()
            return count

    def _drop_copy(self, item: OutboxItem) -> None:
        """Удаляет копию файла (если она ещё есть)."""
        if item.path is None:
            return
        try:
            Path(item.path).unlink()
        except OSError:
            pass


def collect_folder(folder: Path) -> list[Path]:
    """Собирает файлы из папки (включая подпапки).

    Скрытые и служебные файлы пропускаются, порядок — по имени.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return []
    found: list[Path] = []
    for path in sorted(folder.rglob("*")):
        if len(found) >= MAX_FOLDER_FILES:
            break
        if not path.is_file():
            continue
        if path.name.startswith("."):
            continue
        if path.name.lower() in {"thumbs.db", "desktop.ini"}:
            continue
        found.append(path)
    return found
