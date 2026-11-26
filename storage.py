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

import heic
from config import MIME_TO_EXT, MAX_TEXT_BYTES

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


def _as_jpg_name(name: str) -> str:
    """Имя файла .heic — то же имя с расширением .jpg."""
    stem = Path(name).stem or "photo"
    return f"{stem}.jpg"


@dataclass
class PendingFile:
    """Файл, полученный с телефона и ждущий подтверждения.

    kind == "file"  — обычный файл, лежит во временном хранилище;
    kind == "text"  — текст или ссылка, присланные с телефона; сам текст
                      хранится в поле text, файла на диске нет.
    """

    file_id: str
    original_name: str
    stored_name: str
    temp_path: Path | None
    size: int
    mime: str
    received_at: float = field(default_factory=time.time)
    status: str = "pending"  # pending | saved | rejected
    final_path: Path | None = None
    kind: str = "file"
    text: str = ""

    @property
    def is_text(self) -> bool:
        return self.kind == "text"

    def title_line(self) -> str:
        """Первая строка текста — для показа в списке."""
        if not self.is_text:
            return self.original_name
        for line in self.text.splitlines():
            stripped = line.strip()
            if stripped:
                return stripped
        return ""

    def to_dict(self) -> dict:
        """Представление для интерфейса телефона и GUI."""
        payload = {
            "id": self.file_id,
            "name": self.original_name,
            "size": self.size,
            "status": self.status,
            "kind": self.kind,
        }
        if self.is_text:
            payload["text"] = self.text
        return payload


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
    # Приём текста
    # ------------------------------------------------------------------
    def save_text(self, text: str) -> PendingFile:
        """Принимает текст или ссылку с телефона.

        Текст не кладётся на диск: он живёт в очереди, пока пользователь
        не решит, что с ним делать — скопировать или сохранить в файл.
        """
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Пустой текст")
        if len(cleaned.encode("utf-8")) > MAX_TEXT_BYTES:
            raise ValueError("Текст слишком большой")

        file_id = uuid.uuid4().hex[:12]
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        item = PendingFile(
            file_id=file_id,
            original_name=f"text_{stamp}.txt",
            stored_name="",
            temp_path=None,
            size=len(cleaned.encode("utf-8")),
            mime="text/plain",
            kind="text",
            text=cleaned,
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

    def commit(self, item: PendingFile, convert_heic: bool = False) -> Path:
        """Переносит файл из временного хранилища в папку назначения.

        convert_heic — перевести ли снимок .heic в .jpg при сохранении.
        Текстовые элементы сохраняются отдельным файлом .txt.
        """
        if item.status != "pending":
            return item.final_path or (item.temp_path or Path(item.original_name))
        self.target_dir.mkdir(parents=True, exist_ok=True)

        if item.is_text:
            destination = self.unique_path(item.original_name or "text.txt")
            destination.write_text(item.text, encoding="utf-8")
            item.final_path = destination
            item.status = "saved"
            return destination

        if convert_heic and heic.is_heic_name(item.original_name):
            destination = self.unique_path(_as_jpg_name(item.original_name))
            if heic.to_jpg(item.temp_path, destination):
                item.final_path = destination
                item.status = "saved"
                self._remove_temp(item)
                return destination
            # Конвертация не вышла — сохраняем оригинал как есть.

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
        self._remove_temp(item)

    def commit_all(self, convert_heic: bool = False) -> list[Path]:
        """Сохраняет всё, что ждёт, — кнопка «Сохранить всё»."""
        return [self.commit(item, convert_heic) for item in self.pending_items()]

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
    def _remove_temp(item: PendingFile) -> None:
        """Убирает временный файл — у текста его нет."""
        if item.temp_path is None:
            return
        try:
            item.temp_path.unlink()
        except OSError:
            pass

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
            # Нечитаемый или неподдерживаемый формат не должен ломать
            # очередь — превью просто не будет. HEIC открывается, если
            # установлен pillow-heif.
            return None
