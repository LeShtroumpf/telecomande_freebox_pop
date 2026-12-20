"""Mises à jour : compare la version installée à la dernière publiée sur GitHub.

Android n'autorise pas une app installée hors Play Store à se mettre à jour en
silence. On vérifie donc au démarrage, et si une version plus récente existe,
l'app propose de la télécharger : le navigateur récupère l'APK et Android
demande de confirmer l'installation (les réglages et l'appairage sont conservés,
la clé de signature étant la même).
"""

from __future__ import annotations

import json
import ssl
import urllib.request

from version import APK_NAME, GITHUB_REPO, __version__

API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
DOWNLOAD_URL = f"https://github.com/{GITHUB_REPO}/releases/latest/download/{APK_NAME}"
TIMEOUT = 8  # s


def parse_version(text: str) -> tuple[int, ...]:
    """« v0.10.2 » → (0, 10, 2) ; ce qui n'est pas un nombre compte pour 0."""
    parts = []
    for part in text.strip().lstrip("vV").split("."):
        digits = "".join(c for c in part if c.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def _ssl_context() -> ssl.SSLContext:
    # Le Python embarqué dans l'APK n'a pas accès aux certificats racine d'Android :
    # on utilise ceux de certifi.
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def latest_release() -> tuple[str, str] | None:
    """(version, notes) de la dernière version publiée ; None si GitHub est injoignable.

    Bloquant : à appeler dans un thread (asyncio.to_thread).
    """
    request = urllib.request.Request(API_URL, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"telecommande-freebox/{__version__}",
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT, context=_ssl_context()) as response:
            data = json.load(response)
    except (OSError, ValueError):
        return None
    tag = data.get("tag_name") or ""
    return tag.lstrip("vV"), (data.get("body") or "").strip()


def newer_version() -> tuple[str, str] | None:
    """(version, notes) si une version plus récente que celle installée est publiée."""
    latest = latest_release()
    if latest and parse_version(latest[0]) > parse_version(__version__):
        return latest
    return None


def open_url(url: str) -> None:
    """Ouvre un lien dans le navigateur (sur Android : téléchargement de l'APK)."""
    try:
        from jnius import autoclass
    except ImportError:  # PC
        import webbrowser

        webbrowser.open(url)
        return
    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")
    intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    autoclass("org.kivy.android.PythonActivity").mActivity.startActivity(intent)
