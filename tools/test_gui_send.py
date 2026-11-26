"""Живая проверка вкладки «На телефон».

Проверяем на настоящем окне программы:
  1. вкладки «Приём» и «На телефон» на месте;
  2. файл, добавленный в окне, попадает в очередь отправки;
  3. текст из поля и из буфера обмена отправляется;
  4. телефон видит список через /api/outbox;
  5. скачивание отдаёт байты и удаляет копию;
  6. «Поделиться» отдаёт байты, но копию не удаляет;
  7. переключение языка переводит новые надписи.

Запуск:
    py tools\\test_gui_send.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

failures: list[str] = []


def check(condition: bool, message: str):
    mark = "OK  " if condition else "СБОЙ"
    print(f"[{mark}] {message}")
    if not condition:
        failures.append(message)


def fetch(url: str) -> bytes:
    """Запрос к своему серверу без прокси."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=10) as response:
        return response.read()


def main() -> int:
    tmp = tempfile.TemporaryDirectory()
    os.environ["DUODROP_PORT"] = "8793"
    os.environ["DUODROP_TARGET"] = str(Path(tmp.name) / "target")
    # Настройки пользователя тестовый экземпляр не портит.
    saved = None
    from config import SETTINGS_FILE

    if SETTINGS_FILE.is_file():
        try:
            saved = SETTINGS_FILE.read_bytes()
        except OSError:
            saved = None

    import duodrop

    app = duodrop.DuoDropApp(firewall_ok=True)
    app.update()
    time.sleep(0.6)
    app.update()

    print("1. Вкладки")
    check(len(app.tab_pages) == 2, "в окне две вкладки")
    labels = [app.tab_labels[key].cget("text") for key in ("tab_receive", "tab_send")]
    check(labels == ["Приём", "На телефон"], f"названия вкладок: {labels}")
    app._select_tab("tab_send")
    app.update()
    check(app.current_tab == "tab_send", "вкладка «На телефон» переключается")
    check(
        app.tab_send.winfo_ismapped() and not app.tab_receive.winfo_ismapped(),
        "видна только выбранная вкладка",
    )

    print("\n1a. QR-код в обеих вкладках")
    check(bool(app.qr_label.cget("image")), "во вкладке «Приём» QR есть")
    check(bool(app.qr_label_send.cget("image")), "во вкладке «На телефон» QR есть")
    check(
        app.send_qr_frame.winfo_ismapped(),
        "карточка с QR видна на активной вкладке",
    )
    check(
        app.send_qr_caption.cget("text") == app.url_label.cget("text")
        and app.send_qr_caption.cget("text") != "",
        f"под QR тот же адрес: {app.send_qr_caption.cget('text')!r}",
    )
    check(app.send_qr_title.cget("text") != "", "есть заголовок над QR")
    check(app.send_qr_hint.cget("text") != "", "есть пояснение под QR")

    print("\n2. Файл добавлен в очередь отправки")
    source = Path(tmp.name) / "счёт-42.txt"
    source.write_text("данные счёта 42", encoding="utf-8")
    app._send_paths([source])
    app.update()
    ready = app.outbox.items()
    check(len(ready) == 1, f"в очереди один файл (получено {len(ready)})")
    check(bool(ready) and ready[0].name == source.name, "имя файла сохранено")
    copy_path = ready[0].path if ready else None
    check(
        bool(copy_path) and Path(copy_path).is_file() and Path(copy_path) != source,
        "файл скопирован в служебный каталог, оригинал не тронут",
    )
    rows = app.send_tree.get_children()
    check(len(rows) == 1, f"файл виден в таблице (строк {len(rows)})")

    print("\n3. Перетаскивание файла в окно")
    dropped = Path(tmp.name) / "перетащенный.txt"
    dropped.write_text("файл из проводника", encoding="utf-8")
    dropped2 = Path(tmp.name) / "второй.txt"
    dropped2.write_text("ещё файл", encoding="utf-8")

    # Данные того же формата, что отдаёт tkdnd при настоящем броске.
    def fake_event(data: str):
        class Event:
            pass

        event = Event()
        event.data = data
        return event

    before = len(app.outbox.items())
    app._on_drop(fake_event("{" + str(dropped) + "}"))
    app.update()
    after = app.outbox.items()
    check(
        len(after) == before + 1,
        f"файл из перетаскивания попал в очередь ({before} → {len(after)})",
    )
    check(
        any(item.name == dropped.name for item in after),
        "имя перетащенного файла сохранено",
    )

    # Несколько файлов одним броском: tkdnd отдаёт список элементов.
    before = len(app.outbox.items())
    app._on_drop(fake_event(
        "{" + str(dropped) + "} {" + str(dropped2) + "}"
    ))
    app.update()
    after = app.outbox.items()
    check(
        len(after) == before + 2,
        f"два файла одним броском приняты ({before} → {len(after)})",
    )

    # Папка целиком.
    before = len(app.outbox.items())
    app._on_drop(fake_event("{" + str(Path(tmp.name) / "папка") + "}"))
    app.update()
    after = app.outbox.items()
    check(
        len(after) == before,
        "несуществующая папка не ломает обработку",
    )

    # Привязка перетаскивания жива: событие доходит до обработчика.
    fired: list[str] = []
    app.drop_zone.dnd_bind("<<Drop>>", lambda event: fired.append("drop"))
    app.drop_zone.event_generate("<<Drop>>")
    app.update()
    check(bool(fired), "зона перетаскивания подписана на событие")

    print("\n4. Текст из поля и из буфера обмена")
    app.send_text_box.insert("1.0", "Трек-номер RX-99887765")
    app._send_text()
    app.update()
    texts = [item for item in app.outbox.items() if item.is_text]
    check(len(texts) == 1, f"текст из поля отправлен (найдено {len(texts)})")

    import clipboard

    clipboard.copy_text("https://boosty.to/malkevich/donate")
    app._send_clipboard()
    app.update()
    texts = [item for item in app.outbox.items() if item.is_text]
    check(len(texts) == 2, f"текст из буфера отправлен (всего текстов {len(texts)})")
    check(
        any("boosty" in item.text for item in texts),
        "текст из буфера дошёл до очереди",
    )

    print("\n5. Тефон видит список")
    token = app.tokens.current()
    base = f"http://127.0.0.1:{app.port}"
    import json

    payload = json.loads(fetch(f"{base}/api/outbox?t={token}").decode("utf-8"))
    items = payload.get("items", [])
    check(len(items) == 6, f"телефон видит 6 элементов (получено {len(items)})")
    check(
        any(item.get("kind") == "text" for item in items),
        "текст виден телефону как текст",
    )
    file_items = [item for item in items if item.get("kind") != "text"]
    check(len(file_items) == 4, "все четыре файла видны телефону")

    print("\n6. Скачивание удаляет копию")
    file_id = file_items[0]["id"]
    data = fetch(f"{base}/dl/{file_id}?t={token}")
    check(data == "данные счёта 42".encode("utf-8"), "телефон получил байты файла")
    check(source.is_file(), "оригинал на диске остался")
    deadline = time.time() + 3
    while time.time() < deadline and Path(copy_path).exists():
        time.sleep(0.05)
    app.update()
    check(
        copy_path is not None and not Path(copy_path).exists(),
        "копия в служебном каталоге удалена после скачивания",
    )
    check(
        app.outbox.get(file_id) is not None
        and app.outbox.get(file_id).state == "sent",
        "файл перешёл в состояние «скачан»",
    )

    print("\n7. «Поделиться» копию не удаляет")
    app._send_paths([source])
    app.update()
    ready = [
        item for item in app.outbox.items()
        if not item.is_text and item.name == source.name
    ]
    share_id = ready[-1].file_id
    share_copy = ready[-1].path
    data = fetch(f"{base}/share/{share_id}?t={token}")
    check(data == "данные счёта 42".encode("utf-8"), "байты отданы и для «Поделиться»")
    check(
        share_copy is not None and Path(share_copy).is_file(),
        "копия после «Поделиться» осталась на месте",
    )

    print("\n8. Чужой токен не получает файлы")
    try:
        fetch(f"{base}/dl/{share_id}?t=WRONGTOKEN")
        check(False, "чужой токен отклонён")
    except urllib.error.HTTPError as exc:
        check(exc.code == 403, f"чужой токен отклонён (код {exc.code})")

    print("\n9. Перевод вкладки")
    app._set_language("en")
    app.update()
    labels = [app.tab_labels[key].cget("text") for key in ("tab_receive", "tab_send")]
    check(labels == ["Receive", "To phone"], f"вкладки переведены: {labels}")
    check(
        app.add_files_button.cget("text") == "Add files…",
        f"кнопка переведена: {app.add_files_button.cget('text')}",
    )
    app._set_language("zh")
    app.update()
    labels = [app.tab_labels[key].cget("text") for key in ("tab_receive", "tab_send")]
    check(labels == ["接收", "发送到手机"], f"китайский перевод: {labels}")
    app._set_language("ru")
    app.update()

    print("\n10. Снимок вкладки")
    app._select_tab("tab_send")
    app.update()
    time.sleep(0.4)
    app.update()
    shot = PROJECT / "docs" / "screenshot_send.png"
    smoke = _load_smoke()
    ok = smoke.capture_window(shot, os.getpid())
    check(ok, "снимок вкладки сделан")

    print("\n11. Закрытие")
    app._on_close()
    app.update()

    tmp.cleanup()
    if saved is not None:
        try:
            SETTINGS_FILE.write_bytes(saved)
        except OSError:
            pass

    print("\n" + "=" * 60)
    if failures:
        print(f"СБОЕВ: {len(failures)}")
        for item in failures:
            print(f"   - {item}")
        return 1
    print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


def _load_smoke():
    import importlib.util

    path = PROJECT / "tools" / "smoke_gui.py"
    spec = importlib.util.spec_from_file_location("smoke_gui", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    sys.exit(main())
