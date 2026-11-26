"""Проверка JavaScript страницы телефона.

Скрипт извлекает блок <script> из webui.INDEX_HTML и прогоняет его
через node --check: так ловятся синтаксические ошибки, которые в
браузере выглядят как «кнопка не работает» и не видны ни в Python,
ни глазами.

Запуск:
    py tools\\check_js.py
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

import webui  # noqa: E402


def main() -> int:
    match = re.search(r"<script>(.*?)</script>", webui.INDEX_HTML, re.DOTALL)
    if not match:
        print("[СБОЙ] в странице нет блока <script>")
        return 1

    script = match.group(1)
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(script)
        temp_path = Path(fh.name)

    try:
        result = subprocess.run(
            ["node", "--check", str(temp_path)],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"[ПРОПУСК] node недоступен: {exc}")
        return 0
    finally:
        try:
            temp_path.unlink()
        except OSError:
            pass

    if result.returncode != 0:
        print("[СБОЙ] синтаксическая ошибка в скрипте страницы:")
        print(result.stderr)
        return 1

    print("[OK  ] скрипт страницы проходит node --check")
    print(f"       объём: {len(script.splitlines())} строк")
    return 0


if __name__ == "__main__":
    sys.exit(main())
