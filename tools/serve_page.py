"""Запускает программу и печатает ссылку на страницу телефона.

Нужно, чтобы посмотреть страницу в обычном браузере на компьютере —
так видно, как она выглядит на телефоне.

Запуск:
    py tools\\serve_page.py [порт] [demo]

С ключевым словом demo в очередь отправки кладутся пример файла и
текста — так видна карточка «С компьютера» на странице телефона.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))


def _fill_demo(app) -> None:
    """Кладёт в очередь отправки пример файла и текста."""
    tmp = tempfile.TemporaryDirectory()
    sample = Path(tmp.name) / "счёт-42.txt"
    sample.write_text("Счёт № 42\nСумма: 1 500 ₽", encoding="utf-8")
    app._send_paths([sample])
    app.outbox.add_text("Трек-номер: RX-99887765")
    print(f"демо-файл: {sample}", flush=True)


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8795
    demo = "demo" in sys.argv[2:]
    os.environ["PHOTODROP_PORT"] = str(port)
    os.environ.pop("PHOTODROP_TARGET", None)

    import photodrop

    app = photodrop.PhotodropApp(firewall_ok=True)
    app.update()
    if demo:
        _fill_demo(app)
    token = app.tokens.current()
    print(f"страница телефона: http://127.0.0.1:{port}/?t={token}", flush=True)
    print(f"на русском:        http://127.0.0.1:{port}/?t={token}&lang=ru", flush=True)
    print(f"на английском:     http://127.0.0.1:{port}/?t={token}&lang=en", flush=True)
    print("Ctrl+C — остановить", flush=True)
    try:
        app.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        app._on_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
