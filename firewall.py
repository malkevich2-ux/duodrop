"""Правило брандмауэра Windows.

Без него телефон не достучится до компьютера: Windows по умолчанию
не пускает входящие соединения в публичной сети.

Программа создаёт правило сама, если запущена с правами администратора.
Правило создаётся на ДИАПАЗОН портов, а не на один: занятый порт
программа меняет на следующий свободный, и связь не должна при этом
ломаться.
"""

from __future__ import annotations

import ctypes
import subprocess

from config import DEFAULT_PORT, PORT_SEARCH_SPAN

RULE_NAME = "DuoDrop (обмен файлами с телефоном)"

# Правила от прежних версий программы — удаляются при первом
# запуске, чтобы в списке не осталось старого названия.
LEGACY_RULE_NAMES = (
    "Photodrop (приём фото с телефона)",
    "Photodrop (порт 8765)",
)


def port_range() -> tuple[int, int]:
    """Диапазон портов, на которых может работать программа."""
    return DEFAULT_PORT, DEFAULT_PORT + PORT_SEARCH_SPAN - 1


def is_admin() -> bool:
    """Есть ли у процесса права администратора."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def ensure_rule() -> bool:
    """Создаёт (или пересоздаёт) правило брандмауэра.

    Возвращает True, если правило создано, False — если нет прав
    администратора или netsh не сработал.
    """
    if not is_admin():
        return False

    low, high = port_range()
    for name in (RULE_NAME,) + LEGACY_RULE_NAMES:
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={name}"],
            capture_output=True, text=True, timeout=20,
        )
    try:
        result = subprocess.run(
            [
                "netsh", "advfirewall", "firewall", "add", "rule",
                f"name={RULE_NAME}", "dir=in", "action=allow",
                "protocol=TCP", f"localport={low}-{high}", "profile=any",
            ],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def rule_exists() -> bool:
    """Есть ли уже правило в брандмауэре."""
    try:
        result = subprocess.run(
            ["netsh", "advfirewall", "firewall", "show", "rule", f"name={RULE_NAME}"],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and "Rule Name" in result.stdout
