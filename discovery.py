"""Recherche des Players (Android TV) sur le Wi-Fi.

On essaie le port d'appairage Android TV Remote (6467) sur toutes les adresses
du réseau local (/24, comme celui de la Freebox : 192.168.1.1 → 192.168.1.254).
Ce balayage TCP marche partout, sans dépendre du multicast (mDNS) que
beaucoup de téléphones filtrent en Wi-Fi.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket

PAIRING_PORT = 6467
CONNECT_TIMEOUT = 0.8  # s par adresse
PARALLEL = 64  # connexions simultanées (254 adresses ≈ 4 vagues ≈ 3 s)


def local_ip() -> str | None:
    """Adresse IP du téléphone sur le Wi-Fi (None si pas de réseau).

    Un socket UDP « connecté » vers l'extérieur révèle l'interface utilisée,
    sans envoyer le moindre paquet.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith("127.") else ip


def candidates(ip: str) -> list[str]:
    """Les autres adresses du /24 de `ip`."""
    network = ipaddress.ip_network(f"{ip}/24", strict=False)
    return [str(host) for host in network.hosts() if str(host) != ip]


async def _port_open(host: str, port: int, limit: asyncio.Semaphore) -> bool:
    async with limit:
        try:
            _reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            return False
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass
        return True


async def scan(port: int = PAIRING_PORT) -> list[str]:
    """Adresses du réseau local où `port` est ouvert, triées."""
    ip = local_ip()
    if ip is None:
        return []
    hosts = candidates(ip)
    limit = asyncio.Semaphore(PARALLEL)
    found = await asyncio.gather(*(_port_open(h, port, limit) for h in hosts))
    return sorted((h for h, ok in zip(hosts, found) if ok), key=ipaddress.ip_address)
