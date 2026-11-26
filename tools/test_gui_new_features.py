"""Проверка новых возможностей вживую: текст, HEIC, буфер, выбор папки.

Поднимает настоящее окно программы (в тестовом режиме), отправляет с
телефона текст и снимок HEIC, проверяет очередь, окно правки текста,
копирование в буфер обмена, конвертацию в .jpg и смену папки.

Запуск:
    py tools\\test_gui_new_features.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path
from tkinter.scrolledtext import ScrolledText
from tkinter import ttk

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

failures: list[str] = []
BOUNDARY = "----photodropNewFeatureTest"


def check(condition: bool, message: str):
    print(f"[{'OK  ' if condition else 'СБОЙ'}] {message}")
    if not condition:
        failures.append(message)


def post_json(base: str, path: str, payload: dict, token: str) -> tuple[int, dict]:
    url = f"{base}{path}?t={token}"
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST"
    )
    request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def post_file(base: str, path: str, data: bytes, filename: str, mime: str,
              token: str) -> tuple[int, dict]:
    body = b"".join([
        f"--{BOUNDARY}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        f"Content-Type: {mime}\r\n\r\n".encode(),
        data,
        b"\r\n",
        f"--{BOUNDARY}--\r\n".encode(),
    ])
    url = f"{base}{path}?t={token}"
    request = urllib.request.Request(url, data=body, method="POST")
    request.add_header("Content-Type", f"multipart/form-data; boundary={BOUNDARY}")
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def find_scrolled_text(widget) -> ScrolledText | None:
    """Ищет поле ввода текста в окне."""
    for child in widget.winfo_children():
        if isinstance(child, ScrolledText):
            return child
        found = find_scrolled_text(child)
        if found is not None:
            return found
    return None


def find_button(widget, text: str):
    """Ищет кнопку с заданной подписью."""
    for child in widget.winfo_children():
        if isinstance(child, ttk.Button) and child.cget("text") == text:
            return child
        found = find_button(child, text)
        if found is not None:
            return found
    return None


def make_heic(path: Path, size=(32, 24)) -> bool:
    """Настоящий HEIC-файл для проверки конвертации."""
    try:
        import pillow_heif
        from PIL import Image

        image = Image.new("RGB", size, (10, 120, 200))
        pillow_heif.encode("RGB", size, image.tobytes(), str(path))
        return path.is_file()
    except Exception as exc:
        print(f"    (HEIC создать не вышло: {exc})")
        return False


def main() -> int:
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    target = root / "Photodrop_test"
    os.environ["PHOTODROP_PORT"] = "8793"
    os.environ["PHOTODROP_TARGET"] = str(target)
    os.environ.pop("PHOTODROP_TOKEN", None)

    import clipboard
    import photodrop

    app = photodrop.PhotodropApp(firewall_ok=True)
    app.update()
    base = f"http://127.0.0.1:{app.port}"
    token = app.tokens.current()

    print("\n1. Текст с телефона попадает в очередь")
    status, result = post_json(
        base, "/api/text", {"text": "Пароль: 12345\nСсылка: https://example.com"}, token
    )
    app._drain_events()
    app.update()
    check(status == 200, "сервер принял текст")
    text_id = result["id"]
    rows = app.tree.get_children()
    check(text_id in rows, "текст появился в очереди")
    item = app.store.get(text_id)
    check(item is not None and item.is_text, "элемент помечен как текст")
    title = app.tree.item(text_id, "values")[0]
    check(title.startswith("📝"), f"в списке текст помечен значком: {title}")
    check("Пароль" in title, f"в списке видна первая строка: {title}")

    print("\n2. Окно с текстом и правкой")
    app.tree.selection_set(text_id)
    app._on_select()
    app.update()
    app._open_text_window(text_id)
    app.update()
    win = app.text_windows.get(text_id)
    check(win is not None, "окно текста открылось")
    check("текст" in win.title().lower(), f"заголовок окна: {win.title()}")
    editor = find_scrolled_text(win)
    check(editor is not None, "поле ввода найдено")
    if editor is not None:
        check("example.com" in editor.get("1.0", "end"), "текст попал в поле")
        editor.delete("1.0", "end")
        editor.insert("1.0", "исправленный пароль 9876")

    print("\n3. Копирование текста в буфер обмена")
    copy_button = find_button(win, "Скопировать текст")
    check(copy_button is not None, "кнопка копирования есть")
    if copy_button is not None:
        copy_button.invoke()
        app.update()
        check(clipboard.read_text() == "исправленный пароль 9876",
              "в буфере обмена исправленный текст")
    check(app.store.get(text_id).text == "исправленный пароль 9876",
          "правка сохранена в очереди")

    print("\n4. Сохранение текста в файл")
    save_button = find_button(win, "Сохранить в файл")
    check(save_button is not None, "кнопка сохранения есть")
    if save_button is not None:
        save_button.invoke()
        app.update()
    saved_files = sorted(target.glob("*.txt")) if target.exists() else []
    check(len(saved_files) == 1, f"создан файл .txt: {[f.name for f in saved_files]}")
    if saved_files:
        check(saved_files[0].read_text(encoding="utf-8") == "исправленный пароль 9876",
              "в файле исправленный текст")
    check(text_id not in app.tree.get_children(), "текст ушёл из очереди")

    print("\n5. Переключатель HEIC → JPG")
    check("selected" in app.heic_check.state(), "конвертация включена по умолчанию")
    check(app.convert_heic is True, "состояние программы — конвертировать")
    check(app.app.convert_heic is True, "сервер знает о конвертации")

    print("\n6. Снимок HEIC конвертируется при сохранении")
    source = root / "IMG_0001.heic"
    made = make_heic(source)
    if made:
        status, result = post_file(base, "/api/upload", source.read_bytes(),
                                    "IMG_0001.heic", "image/heic", token)
        app._drain_events()
        app.update()
        heic_id = result["id"]
        check(heic_id in app.tree.get_children(), "HEIC появился в очереди")
        app.tree.selection_set(heic_id)
        app._on_select()
        app.update()
        app._save_selected()
        app.update()
        jpgs = sorted(target.glob("*.jpg"))
        check(len(jpgs) == 1, f"сохранился .jpg: {[f.name for f in jpgs]}")
        if jpgs:
            with open(jpgs[0], "rb") as fh:
                check(fh.read(2) == b"\xff\xd8", "файл действительно JPEG")
        check(not list(target.glob("*.heic")), "оригинала .heic в папке нет")
    else:
        print("    (проверка HEIC пропущена)")

    print("\n7. Копирование картинки в буфер")
    from PIL import Image
    import io

    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 40, 40)).save(buffer, format="PNG")
    buffer.seek(0)
    status, result = post_file(base, "/api/upload", buffer.getvalue(),
                                "IMG_photo.png", "image/png", token)
    app._drain_events()
    app.update()
    photo_id = result["id"]
    app.tree.selection_set(photo_id)
    app._on_select()
    app.update()
    app._copy_selected()
    app.update()
    check(clipboard.has_image(), "в буфере обмена картинка")
    check(app.status_key == "image_copied", f"статус: {app.status_key}")

    print("\n8. Выбор папки назначения")
    values = list(app.folder_combo.cget("values"))
    check(str(target) in values, f"текущая папка в списке: {values}")
    other = root / "Другая папка"
    app._set_target_folder(other)
    app.update()
    check(app.target_dir == other, f"папка сменилась: {app.target_dir}")
    check(app.store.target_dir == other, "хранилище знает новую папку")
    values = list(app.folder_combo.cget("values"))
    check(str(other) in values, f"новая папка в списке: {values}")
    check(other.exists(), "папка создана на диске")

    print("\n9. Кнопки и подписи на месте")
    check(app.copy_button.cget("text") == "Скопировать", "кнопка «Скопировать»")
    check(app.change_folder_button.cget("text") == "Изменить…", "кнопка «Изменить…»")
    check(app.heic_check.cget("text") == "Конвертировать HEIC в JPG", "галочка HEIC")
    app._set_language("en")
    app.update()
    check(app.copy_button.cget("text") == "Copy", "кнопка переведена на английский")
    check(app.heic_check.cget("text") == "Convert HEIC to JPG", "галочка переведена")

    print("\n10. Страница телефона: поле для текста")
    for lang, needle in (("ru", "Отправить текст или ссылку"),
                         ("en", "Send text or a link"),
                         ("zh", "发送文本或链接")):
        app._set_language(lang)
        app.update()
        with urllib.request.urlopen(
            f"{base}/?t={token}&lang={lang}", timeout=15
        ) as response:
            page = response.read().decode("utf-8")
        check(needle in page, f"на странице есть поле для текста ({lang})")
        check('id="textInput"' in page, f"поле ввода на странице ({lang})")
        check('id="btnSendText"' in page, f"кнопка отправки на странице ({lang})")

    print("\n11. Закрытие")
    app._on_close()
    app.update()

    print("\n" + "=" * 60)
    if failures:
        print(f"СБОЕВ: {len(failures)}")
        for item in failures:
            print("   -", item)
        return 1
    print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
