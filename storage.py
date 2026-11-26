"""Приём, хранение и подтверждение файлов.

Ключевое правило: принятый файл сначала попадает во временный каталог
«pending», и только после подтверждения пользователем на экране ПК
переносится в папку назначения. Запись всегда атомарная — сначала
во временный файл с расширением .part, затем os.replace, поэтому
оборванных полуфайлов в папке назначения не бывает.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps

from config import MIME_TO_EXT

# Имя файла не должно содержать ничего, что можно трактовать как путь.
_UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MAX_NAME_LEN = 120

# Телефоны часто присылают снимки под безликим именем — заменяем своим.
_GENERIC_NAMES = {
    "image.jpg", "image.jpeg", "image.png", "image.heic", "photo.jpg",
    "photo.jpeg", "file.jpg", "blob", "unknown.jpg", "camera.jpg", "media.jpg",
}


def sanitize_filename(name: str) -> str:
    """Приводит имя файла к безопасному виду, сохраняя расширение."""
    name = (name or "").replace("\\", "/").split("/")[-1]
    name = _UNSAFE_CHARS.sub("_", name).strip(" .")
    if not name:
        name = "photo.jpg"
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    ext = ext[:10]
    stem = stem[:_MAX_NAME_LEN] or "photo"
    return f"{stem}.{ext}" if ext else stem


def extension_for(filename: str, mime: str = "") -> str:
    """Определяет расширение: из имени, а если его нет — из MIME-типа."""
    ext = Path(filename).suffix.lower()
    if ext:
        return ext
    return MIME_TO_EXT.get((mime or "").split(";")[0].strip().lower(), ".bin")


def meaningful_name(name: str) -> str:
    """Заменяет безликие имена (image.jpg и подобные) на IMG_дата_время."""
    if name.strip().lower() in _GENERIC_NAMES:
        return "IMG_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".jpg"
    return name


@dataclass
class PendingFile:
    """Файл, полученный с телефона и ждущий подтверждения."""

    file_id: str
    original_name: str
    stored_name: str
    temp_path: Path
    size: int
    mime: str
    received_at: float = field(default_factory=time.time)
    status: str = "pending"  # pending | saved | rejected
    final_path: Path | None = None

    def to_dict(self) -> dict:
        """Представление для интерфейса телефона и GUI."""
        return {
            "id": self.file_id,
            "name": self.original_name,
            "size": self.size,
            "status": self.status,
        }


class Storage:
    """Хранилище: временная зона ожидания и папка назначения."""

    def __init__(self, target_dir: Path, pending_dir: Path):
        self.target_dir = Path(target_dir)
        self.pending_dir = Path(pending_dir)
        self._items: dict[str, PendingFile] = {}

    # ------------------------------------------------------------------
    # Подготовка
    # ------------------------------------------------------------------
    def prepare(self) -> None:
        """Создаёт временный каталог ожидания.

        Папку назначения намеренно не создаём: её имя пользователь
        подтверждает в диалоге, и лишняя пустая папка не нужна.
        """
        self.pending_dir.mkdir(parents=True, exist_ok=True)

    def set_target(self, target_dir: Path) -> None:
        """Меняет папку назначения (диалог имени папки в GUI)."""
        self.target_dir = Path(target_dir)
        self.target_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Приём
    # ------------------------------------------------------------------
    def save_upload(self, data: bytes, filename: str, mime: str = "") -> PendingFile:
        """Принимает содержимое файла и кладёт во временное хранилище.

        Сначала пишется файл с расширением .part, затем он атомарно
        переименовывается — незавершённый файл не появится в списке.
        """
        if not data:
            raise ValueError("Пустой файл")
        if len(data) > 64 * 1024 * 1024:
            raise ValueError("Файл слишком большой")

        safe_name = sanitize_filename(meaningful_name(filename))
        ext = extension_for(safe_name, mime)
        file_id = uuid.uuid4().hex[:12]
        stored_name = f"{file_id}{ext}"
        final_tmp = self.pending_dir / stored_name
        part = self.pending_dir / (stored_name + ".part")

        with part.open("wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(part, final_tmp)

        item = PendingFile(
            file_id=file_id,
            original_name=safe_name,
            stored_name=stored_name,
            temp_path=final_tmp,
            size=len(data),
            mime=mime or "",
        )
        self._items[file_id] = item
        return item

    # ------------------------------------------------------------------
    # Очередь
    # ------------------------------------------------------------------
    def pending_items(self) -> list[PendingFile]:
        """Все файлы, ждущие решения, в порядке поступления."""
        return [i for i in self._items.values() if i.status == "pending"]

    def get(self, file_id: str) -> PendingFile | None:
        return self._items.get(file_id)

    def status_of(self, file_id: str) -> str:
        """Статус файла для телефона: pending / saved / rejected / unknown."""
        item = self._items.get(file_id)
        return item.status if item else "unknown"

    # ------------------------------------------------------------------
    # Решения пользователя
    # ------------------------------------------------------------------
    def unique_path(self, filename: str) -> Path:
        """Подбирает путь в папке назначения, не затирая существующие файлы."""
        safe_name = sanitize_filename(filename)
        candidate = self.target_dir / safe_name
        if not candidate.exists():
            return candidate
        stem = candidate.stem
        ext = candidate.suffix
        for counter in range(2, 1000):
            candidate = self.target_dir / f"{stem}_{counter}{ext}"
            if not candidate.exists():
                return candidate
        return self.target_dir / f"{stem}_{uuid.uuid4().hex[:6]}{ext}"

    def commit(self, item: PendingFile) -> Path:
        """Переносит файл из временного хранилища в папку назначения."""
        if item.status != "pending":
            return item.final_path or item.temp_path
        self.target_dir.mkdir(parents=True, exist_ok=True)
        destination = self.unique_path(item.original_name)
        self._move(item.temp_path, destination)
        item.final_path = destination
        item.status = "saved"
        return destination

    def reject(self, item: PendingFile) -> None:
        """Удаляет файл без сохранения."""
        if item.status != "pending":
            return
        item.status = "rejected"
        try:
            item.temp_path.unlink()
        except OSError:
            pass

    def commit_all(self) -> list[Path]:
        """Сохраняет всё, что ждёт, — кнопка «Сохранить всё»."""
        return [self.commit(item) for item in self.pending_items()]

    def reject_all(self) -> None:
        """Отклоняет всё, что ждёт."""
        for item in self.pending_items():
            self.reject(item)

    def clear_finished(self) -> None:
        """Забывает завершённые файлы, чтобы не путать историю."""
        for file_id in [k for k, v in self._items.items() if v.status != "pending"]:
            self._items.pop(file_id, None)

    # ------------------------------------------------------------------
    # Вспомогательное
    # ------------------------------------------------------------------
    @staticmethod
    def _move(source: Path, destination: Path) -> None:
        """Перенос файла с попыткой атомарного переименования.

        os.replace работает только внутри одного тома, поэтому при
        разных дисках приходится копировать с последующим удалением.
        """
        try:
            os.replace(source, destination)
        except OSError:
            shutil.move(str(source), str(destination))

    @staticmethod
    def make_thumbnail(path: Path, max_size: int = 320) -> bytes | None:
        """Строит уменьшенное превью в PNG с учётом EXIF-ориентации.

        Оригинал при этом не меняется: превью — отдельная картинка.
        """
        try:
            with Image.open(path) as img:
                img = ImageOps.exif_transpose(img)
                img = img.convert("RGB")
                img.thumbnail((max_size, max_size))
                buffer = io.BytesIO()
                img.save(buffer, format="PNG")
                return buffer.getvalue()
        except Exception:
            # Нечитаемый или неподдерживаемый формат (например HEIC)
            # не должен ломать очередь — превью просто не будет.
            return None
