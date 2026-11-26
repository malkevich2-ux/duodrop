"""Сеть: адреса, подсети, токен доступа, ограничение попыток, порт.

Здесь же — проверка «телефон в той же сети, что и ПК». Если адрес
телефона не принадлежит локальной подсети, запрос отклоняется, пока
пользователь явно не включил режим «разрешить из интернета».
"""

from __future__ import annotations

import ipaddress
import os
import secrets
import socket
import threading
import time
from collections import defaultdict

from config import (
    DEFAULT_PORT,
    PORT_SEARCH_SPAN,
    RATE_LIMIT_BAN_SECONDS,
    RATE_LIMIT_FAILS,
    TOKEN_LENGTH,
    TOKEN_TTL_SECONDS,
)


# ----------------------------------------------------------------------
# Адреса и подсети
# ----------------------------------------------------------------------
def local_ipv4_addresses() -> list[str]:
    """Локальные IPv4-адреса этого компьютера."""
    found: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = info[4][0]
            if not address.startswith("127.") and not address.startswith("169.254."):
                found.add(address)
    except OSError:
        pass
    return sorted(found)


def local_subnets() -> list[ipaddress.IPv4Network]:
    """Подсети /24, в которых находится этот компьютер.

    Loopback (127.0.0.0/8) тоже считается локальным — иначе проверка
    отклонила бы запросы с самого компьютера и из локальных тестов.
    """
    networks: list[ipaddress.IPv4Network] = [ipaddress.ip_network("127.0.0.0/8")]
    for address in local_ipv4_addresses():
        try:
            networks.append(ipaddress.ip_network(f"{address}/24", strict=False))
        except ValueError:
            continue
    return networks


def is_local_address(client_ip: str) -> bool:
    """Похоже ли, что клиент находится в той же локальной сети."""
    try:
        address = ipaddress.ip_address(client_ip)
    except ValueError:
        return False
    return any(address in network for network in local_subnets())


def _port_in_use(port: int) -> bool:
    """Слушает ли кто-нибудь на этом порту (включая 127.0.0.1)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        try:
            sock.connect(("127.0.0.1", port))
            return True
        except OSError:
            return False


def find_free_port(preferred: int = DEFAULT_PORT, span: int = PORT_SEARCH_SPAN) -> int:
    """Возвращает свободный порт: сначала желаемый, затем следующие.

    Проверяем дважды: bind (без SO_REUSEADDR) и попытку подключиться.
    Windows разрешает двум процессам занять один порт, если чужой сокет
    создан с SO_REUSEADDR — одного bind мало, иначе программа займёт
    порт второй раз и соединения на loopback уйдут не туда.
    """
    for port in range(preferred, preferred + span):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("0.0.0.0", port))
            except OSError:
                continue
        if _port_in_use(port):
            continue
        return port
    # Крайний случай: пусть система выдаст любой свободный.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("0.0.0.0", 0))
        return sock.getsockname()[1]


# ----------------------------------------------------------------------
# Токен доступа
# ----------------------------------------------------------------------
class TokenManager:
    """Выдаёт токен и следит за его временем жизни."""

    def __init__(self, ttl: int = TOKEN_TTL_SECONDS, length: int = TOKEN_LENGTH):
        self._ttl = ttl
        self._length = length
        self._token = ""
        self._issued_at = 0.0
        self._lock = threading.Lock()
        # Токен из переменной окружения нужен для автоматических проверок
        # и для запуска с постоянным кодом (например, для «своего» QR).
        preset = os.environ.get("PHOTODROP_TOKEN", "").strip()
        if preset:
            self._token = preset
            self._issued_at = time.time()

    def current(self) -> str:
        """Действующий токен; при истечении срока — новый."""
        with self._lock:
            now = time.time()
            if not self._token or (now - self._issued_at) > self._ttl:
                self._token = secrets.token_hex(self._length // 2).upper()
                self._issued_at = now
            return self._token

    def rotate(self) -> str:
        """Принудительно обновляет токен."""
        with self._lock:
            self._token = secrets.token_hex(self._length // 2).upper()
            self._issued_at = time.time()
            return self._token

    def validate(self, candidate: str) -> bool:
        """Сравнение токена за постоянное время."""
        if not candidate:
            return False
        return secrets.compare_digest(candidate, self.current())


# ----------------------------------------------------------------------
# Ограничение попыток подбора
# ----------------------------------------------------------------------
class RateLimiter:
    """Считает неудачные попытки ввода токена по адресу клиента."""

    def __init__(self, max_fails: int = RATE_LIMIT_FAILS, ban_seconds: int = RATE_LIMIT_BAN_SECONDS):
        self._max_fails = max_fails
        self._ban_seconds = ban_seconds
        self._fails: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def is_blocked(self, client_ip: str) -> bool:
        """Заблокирован ли адрес прямо сейчас."""
        with self._lock:
            stamps = [t for t in self._fails.get(client_ip, []) if time.time() - t < self._ban_seconds]
            self._fails[client_ip] = stamps
            return len(stamps) >= self._max_fails

    def register_fail(self, client_ip: str) -> None:
        """Записывает неудачную попытку."""
        with self._lock:
            self._fails[client_ip].append(time.time())

    def reset(self, client_ip: str) -> None:
        """Сбрасывает счётчик после успешного входа."""
        with self._lock:
            self._fails.pop(client_ip, None)
