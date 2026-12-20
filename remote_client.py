"""Client réseau pour le Player Freebox Pop.

Le Player Pop tourne sous Android TV : on le pilote via le protocole
« Android TV Remote v2 » (le même que l'app Google TV / Google Home),
grâce à la bibliothèque androidtvremote2.

- Port 6467 : appairage (un code s'affiche sur la TV).
- Port 6466 : envoi des touches, via TLS avec un certificat client.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import unicodedata

from androidtvremote2 import AndroidTVRemote, CannotConnect, ConnectionClosed, InvalidAuth
from androidtvremote2.certificate_generator import generate_selfsigned_cert
from cryptography import x509
from cryptography.x509.oid import NameOID

__all__ = ["FreeboxRemote", "CannotConnect", "ConnectionClosed", "InvalidAuth"]

# Saisie de texte : envoyée « d'un bloc » (méthode de saisie Android), le seul mode
# accepté par les claviers à l'écran des apps (testé dans YouTube). Les accents et
# les caractères spéciaux sont ignorés par ces claviers : on les retire avant l'envoi.
TEXT_EXTRA_CHARS = " -'"
DELETE_INTERVAL = 0.02  # s entre deux « Effacer » envoyés d'affilée


def clean_text(text: str) -> str:
    """« Café-Noir ! » → « Cafe-Noir » : lettres sans accents, chiffres, espace, - et '."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(c for c in plain if c.isalnum() or c in TEXT_EXTRA_CHARS)


# Nom par défaut si l'appareil n'en fournit pas. Le Player n'accepte qu'une
# connexion à la fois : un 2e appareil connecté est refusé.
CLIENT_NAME = "Telecommande Kivy"


def client_name(device_name: str) -> str:
    """Nom affiché par le Player lors de l'appairage : celui de l'appareil.

    ASCII uniquement : le nom sert aussi de DNSName dans le certificat client.
    """
    plain = unicodedata.normalize("NFKD", device_name).encode("ascii", "ignore").decode()
    plain = "".join(c for c in plain if c.isalnum() or c in " -_'.").strip()
    return plain or CLIENT_NAME


class FreeboxRemote:
    def __init__(self, data_dir: str, device_name: str = "") -> None:
        self.client_name = client_name(device_name)
        os.makedirs(data_dir, exist_ok=True)
        self.certfile = os.path.join(data_dir, "cert.pem")
        self.keyfile = os.path.join(data_dir, "key.pem")
        self.cert_name = self._ensure_cert(data_dir)
        self._remote: AndroidTVRemote | None = None
        self.on_availability_changed = None  # callable(bool) | None
        self.on_current_app_changed = None  # callable(str) | None : paquet au premier plan

    def _ensure_cert(self, data_dir: str) -> str:
        """Certificat client propre à cette installation ; renvoie le nom qu'il porte.

        Le Player identifie un appareil par le nom de son certificat : un nouvel
        appairage remplace l'ancien s'ils portent le même nom. On nomme donc le
        certificat « <nom de l'appareil> <identifiant aléatoire> », et on le
        régénère si ce n'est pas le cas (il faudra alors refaire l'appairage).
        """
        id_file = os.path.join(data_dir, "device_id")
        if not os.path.exists(id_file):
            with open(id_file, "w") as f:
                f.write(secrets.token_hex(3))
        with open(id_file) as f:
            expected = f"{self.client_name} {f.read().strip()}"
        if os.path.exists(self.certfile) and os.path.exists(self.keyfile):
            with open(self.certfile, "rb") as f:
                cert = x509.load_pem_x509_certificate(f.read())
            if cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == expected:
                return expected
        cert_pem, key_pem = generate_selfsigned_cert(expected)
        with open(self.certfile, "wb") as f:
            f.write(cert_pem)
        with open(self.keyfile, "wb") as f:
            f.write(key_pem)
        return expected

    @property
    def host(self) -> str | None:
        return self._remote.host if self._remote else None

    async def connect(self, host: str) -> str:
        """Se connecte au Player et renvoie son nom.

        Lève InvalidAuth si l'appareil n'est pas encore appairé,
        CannotConnect si le Player est injoignable.
        """
        self.disconnect()
        self._remote = AndroidTVRemote(self.client_name, self.certfile, self.keyfile, host)
        name, _mac = await self._remote.async_get_name_and_mac()
        await self._remote.async_connect()
        self._remote.add_is_available_updated_callback(self._availability_changed)
        self._remote.add_current_app_updated_callback(self._current_app_changed)
        if self._remote.current_app:
            self._current_app_changed(self._remote.current_app)
        self._remote.keep_reconnecting()
        return name

    async def player_name(self, host: str) -> str | None:
        """Nom d'un Player (lu dans son certificat, sans appairage) ; None s'il ne répond pas."""
        probe = AndroidTVRemote(self.client_name, self.certfile, self.keyfile, host)
        try:
            name, _mac = await asyncio.wait_for(probe.async_get_name_and_mac(), 3)
        except (CannotConnect, OSError, asyncio.TimeoutError):
            return None
        return name

    async def start_pairing(self) -> None:
        """Demande au Player d'afficher un code d'appairage à l'écran."""
        assert self._remote is not None
        await self._remote.async_start_pairing()

    async def finish_pairing(self, code: str) -> None:
        """Valide le code affiché sur la TV (lève InvalidAuth si faux)."""
        assert self._remote is not None
        await self._remote.async_finish_pairing(code.strip().upper())

    def send(self, key: str, long_press: bool = False) -> None:
        """Envoie une touche (ex. "DPAD_UP", "VOLUME_UP", "POWER")."""
        if self._remote is None:
            raise ConnectionClosed("Pas connecté")
        if long_press:
            self._remote.send_key_command(key, "START_LONG")
            self._remote.send_key_command(key, "END_LONG")
        else:
            self._remote.send_key_command(key)

    def send_text(self, text: str) -> None:
        """Ajoute du texte (déjà nettoyé) dans le champ actif de la TV."""
        if self._remote is None:
            raise ConnectionClosed("Pas connecté")
        if text:
            self._remote.send_text(text)

    async def delete(self, count: int) -> None:
        """Efface `count` caractères dans le champ actif de la TV."""
        for i in range(count):
            self.send("DEL")
            if i < count - 1:
                await asyncio.sleep(DELETE_INTERVAL)

    def launch_app(self, link: str) -> None:
        """Ouvre une app du Player via un lien (https://…, spotify://, market://details?id=…)."""
        if self._remote is None:
            raise ConnectionClosed("Pas connecté")
        self._remote.send_launch_app_command(link)

    def ime_state(self) -> str:
        """Compteurs de la session de saisie ouverte par la TV (diagnostic du clavier)."""
        protocol = self._remote and self._remote._remote_message_protocol
        if not protocol:
            return "ime=?"
        return f"ime={protocol.ime_counter} field={protocol.ime_field_counter}"

    def disconnect(self) -> None:
        if self._remote is not None:
            self._remote.disconnect()
            self._remote = None

    def _availability_changed(self, available: bool) -> None:
        if self.on_availability_changed:
            self.on_availability_changed(available)

    def _current_app_changed(self, package: str) -> None:
        if self.on_current_app_changed:
            self.on_current_app_changed(package)
