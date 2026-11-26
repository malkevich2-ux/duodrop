"""Проверка окна «О программе» и переключения языка вживую.

Поднимает настоящее окно программы (в тестовом режиме), открывает
«О программе», проверяет сохранение текста, переключает язык и
убеждается, что надписи окна и QR сменились.

Запуск:
    py tools\\test_gui_lang_about.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

import config

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

failures: list[str] = []


def check(condition: bool, message: str):
    print(f"[{'OK  ' if condition else 'СБОЙ'}] {message}")
    if not condition:
        failures.append(message)


def canvas_texts(canvas) -> list[str]:
    """Надписи, нарисованные на холсте."""
    out = []
    for item in canvas.find_all():
        if canvas.type(item) == "text":
            out.append(canvas.itemcget(item, "text"))
    return out


def main() -> int:
    tmp = tempfile.TemporaryDirectory()
    os.environ["DUODROP_PORT"] = "8791"
    os.environ["DUODROP_TARGET"] = str(Path(tmp.name) / "DuoDrop_test")
    os.environ.pop("DUODROP_TOKEN", None)

    import duodrop

    app = duodrop.DuoDropApp(firewall_ok=True)
    app.update()

    print("\n1. Язык окна")
    check(app.language == "ru", f"по умолчанию русский: {app.language}")
    check(app.save_button.cget("text") == "Сохранить", "кнопка сохранения по-русски")

    print("\n2. Переключение на английский")
    app._set_language("en")
    app.update()
    check(app.language == "en", "язык окна — английский")
    check(app.save_button.cget("text") == "Save", "кнопка сохранения на английском")
    check(app.folder_frame.cget("text") == "Target folder", "заголовок папки переведён")
    check("files to and from" in app.title(), f"заголовок окна: {app.title()}")
    check(app.app.language == "en", "сервер знает язык страницы телефона")

    print("\n3. Переключение на китайский")
    app._set_language("zh")
    app.update()
    check(app.save_button.cget("text") == "保存", "кнопка сохранения на китайском")
    check("互传文件" in app.title(), f"заголовок окна: {app.title()}")

    print("\n4. Язык в ссылке страницы")
    app._set_language("en")
    app.update()
    check(app.app.language == "en", "сервер отдаёт страницу на английском")

    print("\n5. Окно «О программе»")
    app._show_about()
    app.update()
    check(app.about_window is not None, "окно открылось")
    check("about" in app.about_window.title().lower(), f"заголовок: {app.about_window.title()}")
    check(f"Version {config.VERSION}" in app.about_version_label.cget("text"),
          f"версия: {app.about_version_label.cget('text')}")
    check("Malkevich" in app.about_author_label.cget("text"),
          f"подпись автора: {app.about_author_label.cget('text')!r}")
    check("boosty.to/malkevich/donate" in app.donate_link.cget("text"),
          f"ссылка на донат: {app.donate_link.cget('text')!r}")
    check("boosty.to/malkevich/donate" in app.about_text_widget.get("1.0", "end"),
          "в тексте просьбы о донате тоже есть ссылка")

    # Клик по ссылке должен открывать страницу поддержки в браузере.
    from unittest import mock

    with mock.patch("webbrowser.open") as opened:
        app.donate_link.event_generate("<Button-1>")
        app.update()
    check(opened.called and "boosty.to/malkevich/donate" in opened.call_args[0][0],
          f"ссылка открывается в браузере: {opened.call_args}")
    check("opened" in app.about_status.cget("text").lower(),
          f"статус: {app.about_status.cget('text')!r}")

    print("\n6. Сохранение текста просьбы о донате")
    app.about_text_widget.delete("1.0", "end")
    app.about_text_widget.insert("1.0", "Поддержать DuoDrop: ссылка")
    app._save_about_text()
    check(app.settings.get("about_text") == "Поддержать DuoDrop: ссылка",
          f"текст сохранён в настройках: {app.settings.get('about_text')!r}")
    check("saved" in app.about_status.cget("text").lower(),
          f"статус: {app.about_status.cget('text')!r}")

    print("\n7. Копирование текста")
    app._copy_about_text()
    check("copied" in app.about_status.cget("text").lower(),
          f"статус: {app.about_status.cget('text')!r}")

    print("\n8. Язык окна «О программе» меняется вместе с программой")
    app._set_language("zh")
    app.update()
    check(app.about_save_button.cget("text") == "保存",
          f"кнопка в окне: {app.about_save_button.cget('text')!r}")
    check("关于" in app.about_window.title(), f"заголовок окна: {app.about_window.title()}")

    print("\n9. Переключатель подключения и схема")
    app._set_language("ru")
    app.update()
    check(app.access_mode == "local", f"по умолчанию локальный режим: {app.access_mode}")
    switch_texts = canvas_texts(app.switch_canvas)
    check("Локально" in switch_texts, f"на переключателе: {switch_texts}")
    check("Через интернет" in switch_texts, f"на переключателе: {switch_texts}")
    items_local = len(app.switch_canvas.find_all())
    check(items_local >= 4, f"переключатель нарисован: {items_local} элементов")
    check(len(app.map_canvas.find_all()) > 8,
          f"схема локального режима нарисована: {len(app.map_canvas.find_all())} элементов")
    check("Роутер" in canvas_texts(app.map_canvas),
          f"на схеме есть роутер: {canvas_texts(app.map_canvas)}")

    app.access_mode = "internet"
    app._draw_switcher()
    app._draw_access_map()
    app.update()
    check(len(app.map_canvas.find_all()) > 8, "схема интернет-режима нарисована")
    check("Интернет" in canvas_texts(app.map_canvas),
          f"на схеме есть облако: {canvas_texts(app.map_canvas)}")
    check("Роутер" not in canvas_texts(app.map_canvas), "роутера на схеме уже нет")

    app._set_language("en")
    app.update()
    switch_en = canvas_texts(app.switch_canvas)
    check("Local" in switch_en, f"сегмент переведён: {switch_en}")
    check("Via internet" in switch_en, f"сегмент переведён: {switch_en}")
    app._set_language("ru")
    app.update()

    app.access_mode = "local"
    app._draw_switcher()
    app._draw_access_map()
    app.update()

    print("\n10. Один QR: локальный или публичный")
    check(app.url_label.cget("text").endswith(str(app.port)),
          f"под QR локальный адрес: {app.url_label.cget('text')!r}")
    check(app.tunnel_link.cget("text") == "", "публичной ссылки пока нет")

    # Живой туннель: программа показывает публичную ссылку только
    # пока туннель действительно запущен.
    class _LiveTunnel:
        running = True

    app.tunnel = _LiveTunnel()
    app.app.tunnel_ready = True
    app.app.tunnel_url = "https://example.trycloudflare.com"
    app._refresh_qr()
    app.update()
    check("trycloudflare.com" in app.tunnel_link.cget("text"),
          f"публичная ссылка под QR: {app.tunnel_link.cget('text')!r}")
    check(app.url_label.cget("text") == "", "локальный адрес убран — QR ведёт в интернет")
    check("?" not in app.tunnel_link.cget("text"),
          "в надписи только адрес — код не ломает строку")
    check(app.tunnel_link_hint.cget("text") != "", "есть подсказка про копирование ссылки")
    check(app.tunnel_link_full.startswith("https://example.trycloudflare.com?t="),
          f"в буфер копируется полная ссылка: {app.tunnel_link_full!r}")

    app.app.tunnel_ready = False
    app._refresh_qr()
    app.update()
    check(app.url_label.cget("text") != "", "локальный адрес вернулся")

    print("\n11. Предупреждение о VPN")
    app._set_language("ru")
    app.update()
    check(app.vpn_label.cget("text") == "", "без VPN предупреждения нет")
    app.vpn_active = True
    app._update_vpn_label()
    check(app.vpn_label.cget("text") == "выключи VPN",
          f"предупреждение: {app.vpn_label.cget('text')!r}")
    app._set_language("en")
    app.update()
    check(app.vpn_label.cget("text") == "turn off VPN",
          f"предупреждение на английском: {app.vpn_label.cget('text')!r}")
    app.vpn_active = False
    app._update_vpn_label()
    check(app.vpn_label.cget("text") == "", "предупреждение убралось")
    app._set_language("ru")
    app.update()

    print("\n12. Страница телефона по HTTP — на языке программы")
    token = app.tokens.current()
    opener = build_opener(ProxyHandler({}))
    for lang, marker in (
        ("ru", "Сделать фото"),
        ("en", "Take a photo"),
        ("zh", "拍照"),
    ):
        app._set_language(lang)
        app.update()
        url = f"http://127.0.0.1:{app.port}/?t={token}&lang={lang}"
        with opener.open(url, timeout=10) as response:
            body = response.read().decode("utf-8")
        check(f'let LANG = "{lang}";' in body, f"страница отдана на языке {lang}")
        check(marker in body, f"на странице есть надпись «{marker}»")

    print("\n13. Статус туннеля: ошибка и восстановление")
    # Журнал туннеля пишем во временную папку, чтобы не мешать
    # настоящему журналу программы.
    config.TUNNEL_LOG_FILE = Path(tmp.name) / "tunnel.log"

    app.app.tunnel_ready = True
    app.events.put(("tunnel_log",
                    '2026-11-25T16:18:45Z INF precheck details="QUIC connection failed"'))
    app._drain_events()
    app.update()
    check(app.tunnel_status_key != "tunnel_error",
          f"предупреждение cloudflared не считается ошибкой: {app.tunnel_status_key}")

    app.events.put(("tunnel_log",
                    '2026-11-25T16:18:45Z ERR error="failed to serve tunnel connection"'))
    app._drain_events()
    app.update()
    check(app.tunnel_status_key == "tunnel_error",
          f"настоящая ошибка показана: {app.tunnel_status_key}")

    app.events.put(("activity", "1.2.3.4"))
    app._drain_events()
    app.update()
    check(app.tunnel_status_key == "tunnel_working",
          f"запрос от телефона вернул зелёный статус: {app.tunnel_status_key}")

    app.events.put(("tunnel_exit", None))
    app._drain_events()
    app.update()
    check(app.tunnel_status_key == "tunnel_error",
          f"туннель завершился — показана ошибка: {app.tunnel_status_key}")
    check(app.access_mode == "local",
          f"после смерти туннеля режим локальный: {app.access_mode}")
    check(app.tunnel_link.cget("text") == "",
          f"публичная ссылка убрана: {app.tunnel_link.cget('text')!r}")
    check(app.url_label.cget("text") != "",
          "QR вернулся к локальному адресу")

    # Позднее событие «туннель готов» не должно воскресить мёртвый
    # туннель: иначе в окне снова появится нерабочая ссылка.
    app._show_tunnel_url("https://late.trycloudflare.com")
    app.update()
    check(app.tunnel_link.cget("text") == "",
          "позднее событие не вернуло публичную ссылку")
    check(app.tunnel_status_key == "tunnel_error",
          f"статус остался честным: {app.tunnel_status_key}")

    # Обрыв в интернет-режиме: программа должна переподнять туннель
    # сама — cloudflared после обрыва не переподключается.
    app.access_mode = "internet"
    app.events.put(("tunnel_exit", None))
    app._drain_events()
    app.update()
    check(app.tunnel_status_key == "tunnel_reconnecting",
          f"после обрыва — переподключение: {app.tunnel_status_key}")
    check(app._tunnel_retries == 1,
          f"попытка переподключения учтена: {app._tunnel_retries}")
    if app._reconnect_id is not None:
        app.after_cancel(app._reconnect_id)
        app._reconnect_id = None
    app.access_mode = "local"

    app.app.tunnel_ready = False

    print("\n14. Закрытие")
    app._on_close()
    app.update()
    tmp.cleanup()

    print("\n" + "=" * 60)
    if failures:
        print(f"ПРОВАЛЕНО проверок: {len(failures)}")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
