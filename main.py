"""Télécommande Freebox Pop — application Kivy."""

from __future__ import annotations

import asyncio
import math
import os
import socket

HERE = os.path.dirname(os.path.abspath(__file__))
# Tout reste dans le projet (config et journaux Kivy, réglages, certificat),
# sauf sur Android où le dossier de l'APK est en lecture seule.
ON_ANDROID = "ANDROID_ARGUMENT" in os.environ
if not ON_ANDROID:
    os.environ.setdefault("KIVY_HOME", os.path.join(HERE, ".kivy"))

from kivy.app import App
from kivy.clock import Clock
from kivy.factory import Factory
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.logger import Logger
from kivy.metrics import dp
from kivy.properties import (
    AliasProperty,
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)
from kivy.storage.jsonstore import JsonStore
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

import discovery
import updater
from remote_client import CannotConnect, ConnectionClosed, FreeboxRemote, InvalidAuth, clean_text
from version import __version__

LabelBase.register(name="Icons", fn_regular=os.path.join(HERE, "assets", "MaterialIcons-Regular.ttf"))

REPEAT_DELAY = 0.4  # s avant la répétition automatique (touche maintenue)
REPEAT_INTERVAL = 0.12  # s entre deux répétitions
# Bouton « TV en direct » : les touches GUIDE, TV, INFO… sont ignorées par OQEE ;
# on ouvre l'app TV par son lien (source : dev.freebox.fr/bugs/task/37971).
OQEE_PACKAGE = "net.oqee.androidtv"
# Écran de veille (mode Ambiance) : les apps lancées pendant qu'il est affiché s'ouvrent
# derrière lui, invisibles. On le quitte d'abord avec Retour.
SCREENSAVER_PACKAGE = "com.google.android.backdrop"
SCREENSAVER_EXIT_DELAY = 0.8  # s entre Retour et le lancement
# Player éteint (veille profonde) : il coupe son réseau et ne se réveille ni par le
# protocole ni par Wake-on-LAN (testé le 25/09/2026), et n'a pas de bouton : il faut
# débrancher / rebrancher son alimentation. On réessaie jusqu'à ce qu'il réponde.
RETRY_DELAY = 5.0  # s entre deux essais de connexion automatiques

# TELECOMMANDE_DEMO=1 : ouvre directement la télécommande, sans Player.
DEMO = os.environ.get("TELECOMMANDE_DEMO") == "1"

# Apps lançables : (nom, paquet Android TV, fond, texte, libellé de la vignette, lien d'ouverture)
# Le Player Pop ignore « market://launch?id=… » : on ouvre les apps par leur lien direct
# (vérifiés sur le Player le 24/09/2026, sauf mention contraire).
APPS = [
    ("Netflix", "com.netflix.ninja", "#000000", "#e50914", "NETFLIX", "https://www.netflix.com/title"),
    ("Prime Video", "com.amazon.amazonvideo.livingroom", "#00a8e1", "#ffffff", "prime\nvideo", "https://app.primevideo.com"),
    ("Disney+", "com.disney.disneyplus", "#0e1a4b", "#ffffff", "Disney+", "https://www.disneyplus.com"),
    ("Canal+", "com.canal.android.canal", "#000000", "#ffffff", "CANAL+", "https://www.canalplus.com"),
    ("HBO Max", "com.wbd.stream", "#000000", "#ffffff", "HBO\nmax", "https://play.hbomax.com"),
    ("YouTube", "com.google.android.youtube.tv", "#ffffff", "#ff0000", "You\nTube", "https://www.youtube.com"),
    ("Spotify", "com.spotify.tv.android", "#000000", "#1db954", "Spotify", "spotify://"),
    ("Twitch", "tv.twitch.android.app", "#9146ff", "#ffffff", "twitch", "twitch://home"),
    ("OQEE TV", "net.oqee.androidtv", "#1c1c1c", "#ffffff", "OQEE\nTV", "https://oq.ee/home/"),
]
APPS_BY_PACKAGE = {app[1]: app for app in APPS}

# Liens d'ouverture d'apps hors catalogue, utilisés quand elles sont détectées sur le Player.
# Le Player n'ouvre que des liens (pas de lancement par nom de paquet : market://launch est
# cassé côté Google). Sources : tests sur le Player, guide Home Assistant « App Links ».
KNOWN_LINKS = {
    "org.videolan.vlc": "vlc://",  # testé sur le Player
    "com.plexapp.android": "plex://",  # communauté, non testé ici
    "com.crunchyroll.crunchyroid": "crunchyroll://",  # communauté, non testé ici
    "tv.arte.plus7": "arte://display",  # communauté, non testé ici
    "com.apple.atve.androidtv.appletv": "https://tv.apple.com",  # communauté, non testé ici
}
DEFAULT_FAVORITES = [app[1] for app in APPS[:5]]
MAX_FAVORITES = 5  # 5 vignettes + le bouton « + » = 2 rangées de 3
LONG_PRESS = 0.6  # s pour retirer un raccourci

# Apps détectées automatiquement (hors catalogue) : vignette neutre.
LEARNED_BG = "#3a3f47"
# Écrans système du Player à ne pas proposer comme raccourcis.
IGNORED_PACKAGES = {
    "com.google.android.tvlauncher",
    "com.google.android.apps.tv.launcherx",
    "com.android.tv.settings",
    "com.google.android.katniss",
    "com.android.systemui",
    "com.google.android.leanbacklauncher",
    "net.oqee.launcher",  # accueil OQEE du Player Pop
    "com.android.vending",  # Play Store
    "com.google.android.gms",  # services Google
}
# Préfixes des paquets système Android / Google (hors apps du catalogue, testées avant).
SYSTEM_PREFIXES = ("android.", "com.android.", "com.google.android.")


def is_system_app(package: str) -> bool:
    return package in IGNORED_PACKAGES or package.startswith(SYSTEM_PREFIXES)


# Segments de paquet trop génériques pour en tirer un nom.
GENERIC_SEGMENTS = {"com", "fr", "org", "net", "tv", "android", "app", "apps", "google", "mobile", "atv", "leanback"}


def device_name() -> str:
    """Nom de l'appareil : celui choisi dans les réglages Android, sinon le modèle ; nom d'hôte sur PC."""
    if not ON_ANDROID:
        return socket.gethostname()
    from jnius import autoclass

    activity = autoclass("org.kivy.android.PythonActivity").mActivity
    settings = autoclass("android.provider.Settings$Global")
    name = settings.getString(activity.getContentResolver(), "device_name")
    return name or autoclass("android.os.Build").MODEL


def guess_name(package: str) -> str:
    """Devine un nom lisible : « com.molotov.tv » → « Molotov »."""
    for segment in package.split("."):
        if segment.lower() not in GENERIC_SEGMENTS and len(segment) > 1:
            return segment.capitalize()
    return package


def initials(name: str) -> str:
    words = name.split()
    return ("".join(w[0] for w in words[:2]) if len(words) > 1 else name[:2]).upper()


class SetupScreen(Screen):
    message = StringProperty("")
    busy = BooleanProperty(False)  # Player déjà appairé mais qui refuse : sans doute occupé
    searching = BooleanProperty(False)  # recherche des Players sur le Wi-Fi en cours

    def show_found(self, players: list[tuple[str, str]]) -> None:
        """Un bouton par Player trouvé : (adresse IP, nom)."""
        box = self.ids.found_box
        box.clear_widgets()
        for host, name in players:
            button = Factory.FoundButton(text=f"{name}  ·  {host}")
            button.host = host
            box.add_widget(button)


class UpdatePopup(ModalView):
    """Propose de télécharger une version plus récente de l'app."""

    latest = StringProperty("")

    def download(self) -> None:
        updater.open_url(updater.DOWNLOAD_URL)
        self.dismiss()


class PairingScreen(Screen):
    message = StringProperty("")


class RemoteScreen(Screen):
    status = StringProperty("")

    def show_favorites(self, packages: list[str]) -> None:
        grid = self.ids.fav_grid
        grid.clear_widgets()
        app = App.get_running_app()
        for package in packages:
            name, bg, fg, label = app.app_info(package)
            grid.add_widget(AppTile(text=label, app_name=name, package=package, fill=bg, color=fg))
        grid.add_widget(
            FlatButton(
                text="\ue145",
                font_name="Icons",
                font_size=dp(26),
                radius=dp(10),
                on_release=lambda _btn: App.get_running_app().pick_favorite(),
            )
        )


class AppsScreen(Screen):
    """Liste des apps : « launch » pour en ouvrir une, « pick » pour l'ajouter aux raccourcis."""

    mode = OptionProperty("pick", options=["pick", "launch"])
    full = BooleanProperty(False)  # déjà MAX_FAVORITES raccourcis (mode « pick »)

    def on_pre_enter(self):
        self.refresh()

    def refresh(self):
        app = App.get_running_app()
        launch = self.mode == "launch"
        self.full = not launch and app.favorites_full
        app_list = self.ids.app_list
        app_list.clear_widgets()

        def shown(package):  # en mode « pick », on masque les raccourcis existants
            return launch or package not in app.favorites

        for name, package, bg, fg, label, _link in APPS:
            if shown(package):
                app_list.add_widget(
                    AppRow(app_name=name, package=package, bg=bg, fg=fg, short=label, full=self.full)
                )
        app_list.add_widget(Factory.SectionTitle(text="Détectées sur ton Player"))
        learned = [p for p in app.learned if shown(p)]
        if not learned:
            app_list.add_widget(
                Factory.Hint(text="Ouvre une app sur la TV avec la télécommande : elle apparaîtra ici.")
            )
        for package in learned:
            name, bg, fg, _label = app.app_info(package)
            app_list.add_widget(
                AppRow(
                    app_name=name, package=package, bg=bg, fg=fg, short=initials(name), editable=True, full=self.full
                )
            )
        if launch:
            app_list.add_widget(Widget(size_hint_y=None, height=dp(8)))
            app_list.add_widget(
                AppRow(app_name="Toutes les applications", short="\ue5c3", icon=True, bg=(0.2, 0.22, 0.26, 1))
            )


class KeypadDigits(GridLayout):
    popup = ObjectProperty(None)  # KeypadPopup parente


class KeypadText(BoxLayout):
    popup = ObjectProperty(None)  # KeypadPopup parente


class KeypadPopup(ModalView):
    """Pavé numérique, avec bascule vers un clavier texte pour les recherches."""

    mode = OptionProperty("digits", options=["digits", "text"])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._repeater = KeyRepeater()
        self._digits = KeypadDigits(popup=self)
        self._text = KeypadText(popup=self)
        self.add_widget(self._digits)

    @property
    def text_input(self):
        return self._text.ids.text_input

    def on_mode(self, _instance, mode):
        Logger.info(f"Telecommande: clavier mode={mode}")
        self.clear_widgets()
        if mode == "digits":
            self.text_input.focus = False
            self.add_widget(self._digits)
            return
        self.add_widget(self._text)
        # Reprend le texte déjà tapé sur la TV (même après fermeture du clavier).
        self.text_input.text = App.get_running_app().tv_text
        # Focus à la frame suivante : le clavier du téléphone met ~0,4 s à apparaître.
        Clock.schedule_once(lambda _dt: setattr(self.text_input, "focus", True), 0)

    def on_field_focus(self, focused: bool) -> None:
        Logger.info(f"Telecommande: focus champ={focused}")

    def on_dismiss(self):
        self.text_input.focus = False  # referme le clavier du téléphone avec la fenêtre

    def on_text(self, text: str) -> None:
        """Saisie en direct : reporte chaque modification du champ sur la TV."""
        App.get_running_app().sync_text(clean_text(text))

    def clear(self) -> None:
        """Efface sur la TV exactement ce que l'app y a tapé, et vide le champ local."""
        App.get_running_app().clear_tv_text()
        self.text_input.text = ""

    def backspace_press(self) -> None:
        self._repeater.start(self._backspace, repeat=True)

    def backspace_release(self) -> None:
        self._repeater.stop()

    def _backspace(self) -> None:
        field = self.text_input
        if field.text:  # efface la dernière lettre tapée (synchronisée avec la TV)
            field.text = field.text[:-1]
        else:  # texte présent sur la TV avant l'ouverture : un Effacer à la fois
            App.get_running_app().send_key("DEL")


class RenamePopup(ModalView):
    """Renommer (ou oublier) une app détectée."""

    package = StringProperty("")

    def save(self, name: str, link: str) -> None:
        App.get_running_app().rename_learned(self.package, name, link)
        self.dismiss()

    def forget(self) -> None:
        App.get_running_app().forget_learned(self.package)
        self.dismiss()


class KeyRepeater:
    """Exécute une action (ex. envoyer une touche), puis la répète tant que le bouton reste enfoncé."""

    def __init__(self):
        self._ev = None

    def start(self, action, repeat: bool) -> None:
        self.stop()
        action()
        if repeat:
            self._ev = Clock.schedule_once(lambda _dt: self._loop(action), REPEAT_DELAY)

    def _loop(self, action) -> None:
        self._ev = Clock.schedule_interval(lambda _dt: action(), REPEAT_INTERVAL)

    def stop(self) -> None:
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None


class FlatButton(Button):
    """Bouton plat arrondi (style défini dans le .kv)."""

    fill = ColorProperty((0.16, 0.18, 0.21, 1))
    fill_down = ColorProperty((0.28, 0.31, 0.36, 1))
    radius = NumericProperty(dp(14))


class RemoteButton(FlatButton):
    """Bouton qui envoie une touche Android TV, avec répétition si maintenu."""

    key = StringProperty("")
    repeat = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._repeater = KeyRepeater()

    def on_press(self):
        self._repeater.start(lambda: App.get_running_app().send_key(self.key), self.repeat)

    def on_release(self):
        self._repeater.stop()


class AppTile(FlatButton):
    """Vignette qui lance une app sur le Player."""

    package = StringProperty("")
    app_name = StringProperty("")

    def on_press(self):
        self._long = False
        self._ev = Clock.schedule_once(self._on_long_press, LONG_PRESS)

    def _on_long_press(self, _dt):
        self._long = True
        App.get_running_app().remove_favorite(self.package)

    def on_release(self):
        self._ev.cancel()
        if not self._long:
            App.get_running_app().launch_app(self.package, self.app_name)


class AppRow(ButtonBehavior, BoxLayout):
    """Ligne du sélecteur de raccourcis."""

    app_name = StringProperty("")
    package = StringProperty("")
    short = StringProperty("")
    icon = BooleanProperty(False)
    editable = BooleanProperty(False)  # app détectée : bouton ✎ pour la renommer
    full = BooleanProperty(False)  # raccourcis pleins : ligne grisée, non ajoutable
    bg = ColorProperty((0, 0, 0, 1))
    fg = ColorProperty((1, 1, 1, 1))

    def on_release(self):
        app = App.get_running_app()
        if not self.package:  # « Toutes les applications » : liste native du Player
            app.show("remote", "right")
            app.send_key("ALL_APPS")
        elif app.root.get_screen("apps").mode == "launch":
            app.launch_app(self.package, self.app_name)
        else:
            app.add_favorite(self.package)

    def rename(self):
        RenamePopup(package=self.package).open()


class DPad(Widget):
    """Pad directionnel rond : 4 secteurs fléchés + bouton OK central."""

    pressed = OptionProperty("", options=["", "up", "right", "down", "left", "ok"])
    KEYS = {
        "up": "DPAD_UP",
        "right": "DPAD_RIGHT",
        "down": "DPAD_DOWN",
        "left": "DPAD_LEFT",
        "ok": "DPAD_CENTER",
    }
    # Angles Kivy : 0° en haut, sens horaire.
    SECTORS = {"up": (-45, 45), "right": (45, 135), "down": (135, 225), "left": (225, 315)}
    OK_RATIO = 0.4  # rayon du bouton OK / rayon du pad

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._repeater = KeyRepeater()

    diameter = AliasProperty(lambda self: min(self.size), bind=["size"])

    def _zone(self, x: float, y: float) -> str:
        dx, dy = x - self.center_x, y - self.center_y
        dist = math.hypot(dx, dy)
        radius = self.diameter / 2
        if dist > radius:
            return ""
        if dist < radius * self.OK_RATIO:
            return "ok"
        angle = math.degrees(math.atan2(dx, dy)) % 360  # 0° en haut, horaire
        if angle >= 315 or angle < 45:
            return "up"
        if angle < 135:
            return "right"
        if angle < 225:
            return "down"
        return "left"

    def on_touch_down(self, touch):
        zone = self._zone(*touch.pos)
        if not zone:
            return super().on_touch_down(touch)
        touch.grab(self)
        self.pressed = zone
        key = self.KEYS[zone]
        self._repeater.start(lambda: App.get_running_app().send_key(key), repeat=zone != "ok")
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_up(touch)
        touch.ungrab(self)
        self._repeater.stop()
        self.pressed = ""
        return True

    @staticmethod
    def triangle(direction, cx, cy, diameter):
        """Petit triangle blanc placé dans le secteur `direction`."""
        off = diameter * 0.35  # distance au centre
        s = diameter * 0.035
        x, y = {"up": (cx, cy + off), "down": (cx, cy - off), "left": (cx - off, cy), "right": (cx + off, cy)}[direction]
        return {
            "up": [x - s, y - s / 2, x + s, y - s / 2, x, y + s / 2],
            "down": [x - s, y + s / 2, x + s, y + s / 2, x, y - s / 2],
            "left": [x + s / 2, y - s, x + s / 2, y + s, x - s / 2, y],
            "right": [x - s / 2, y - s, x - s / 2, y + s, x + s / 2, y],
        }[direction]


class TelecommandeApp(App):
    title = "Télécommande Freebox"
    version = __version__

    def build(self):
        # TELECOMMANDE_DATA : autre dossier de données (utilisé par les tests).
        data_dir = os.environ.get("TELECOMMANDE_DATA") or (
            self.user_data_dir if ON_ANDROID else os.path.join(HERE, "data")
        )
        os.makedirs(data_dir, exist_ok=True)
        self.store = JsonStore(os.path.join(data_dir, "settings.json"))
        saved = self.store.get("favorites")["packages"] if self.store.exists("favorites") else DEFAULT_FAVORITES
        self.learned: dict[str, str] = self.store.get("learned")["apps"] if self.store.exists("learned") else {}
        self.custom_links: dict[str, str] = self.store.get("links")["apps"] if self.store.exists("links") else {}
        self._clean_store()
        self.favorites = [p for p in saved if p in APPS_BY_PACKAGE or p in self.learned]
        self.ignored = set(self.store.get("ignored")["packages"]) if self.store.exists("ignored") else set()
        self.remote = FreeboxRemote(data_dir, device_name())
        self._text_lock = asyncio.Lock()  # garde l'ordre des Effacer / ajouts envoyés à la TV
        # Players auxquels ce certificat est appairé (connexion déjà réussie). Si le
        # certificat a changé, ces appairages ne valent plus : on repart de zéro.
        paired = self.store.get("paired") if self.store.exists("paired") else {}
        same_cert = paired.get("cert") == self.remote.cert_name
        self.paired_hosts: list[str] = paired.get("hosts", []) if same_cert else []
        self.remote.on_availability_changed = self._on_availability_changed
        self.remote.on_current_app_changed = self._on_current_app
        self.tv_text = ""  # texte (nettoyé) que l'app a tapé dans le champ de la TV
        self.current_app = ""  # app au premier plan sur le Player
        self._retry_ev = None  # prochain essai de connexion automatique

        # Pas de softinput_mode « below_target » : le décalage d'écran faisait perdre le
        # focus au champ texte (clavier refermé ~2 s après son ouverture). Les champs
        # texte sont placés dans le haut de l'écran, hors de portée du clavier.
        return super().build()

    def on_start(self):
        self.root.get_screen("remote").show_favorites(self.favorites)
        if DEMO:
            self.root.get_screen("remote").status = "Mode démo (aucun Player)"
            self.root.current = "remote"
            return
        setup = self.root.get_screen("setup")
        if self.store.exists("player"):
            host = self.store.get("player")["host"]
            setup.ids.host_input.text = host
            self.connect(host)
        else:  # premier lancement : on cherche le Player tout seul
            self.search_players()
        asyncio.create_task(self._check_update())

    def on_stop(self):
        self.remote.disconnect()

    # --- Actions déclenchées par l'interface --------------------------------

    def connect(self, host: str) -> None:
        self._cancel_retry()
        host = host.strip()
        if not host:
            self.root.get_screen("setup").message = "Entre l'adresse IP du Player."
            return
        asyncio.create_task(self._connect(host))

    def search_players(self) -> None:
        """Bouton « Rechercher le Player » (et premier lancement)."""
        setup = self.root.get_screen("setup")
        if not setup.searching:
            asyncio.create_task(self._search_players())

    def repair(self) -> None:
        """Forcer un nouvel appairage (bouton « Refaire l'appairage »)."""
        self.root.get_screen("setup").busy = False
        asyncio.create_task(self._start_pairing())

    def submit_pairing_code(self, code: str) -> None:
        asyncio.create_task(self._finish_pairing(code))

    def _cancel_retry(self) -> None:
        if self._retry_ev is not None:
            self._retry_ev.cancel()
            self._retry_ev = None

    def forget_player(self) -> None:
        self._cancel_retry()
        self.remote.disconnect()
        if self.store.exists("player"):
            self.store.delete("player")
        self.root.get_screen("setup").message = ""
        self.root.current = "setup"

    def _clean_store(self) -> None:
        """Nettoie les données des versions précédentes (au démarrage)."""
        # Apps « détectées » devenues inutiles : ajoutées depuis au catalogue (doublons)
        # ou reconnues comme système. Les noms donnés aux autres sont conservés.
        kept = {p: n for p, n in self.learned.items() if p not in APPS_BY_PACKAGE and not is_system_app(p)}
        if kept != self.learned:
            Logger.info(f"Telecommande: apps détectées retirées {sorted(set(self.learned) - set(kept))}")
            self.learned = kept
            self.store.put("learned", apps=kept)
        if self.store.exists("keyboard"):  # ancien réglage « touche par touche / bloc »
            self.store.delete("keyboard")

    def app_info(self, package: str) -> tuple[str, str, str, str]:
        """(nom, fond, texte, libellé de vignette) d'une app du catalogue ou détectée."""
        if package in APPS_BY_PACKAGE:
            name, _pkg, bg, fg, label, _link = APPS_BY_PACKAGE[package]
            return name, bg, fg, label
        name = self.learned[package]
        return name, LEARNED_BG, "#ffffff", name

    def learn_app(self, package: str) -> None:
        """Mémorise une app ouverte sur le Player si on ne la connaît pas encore."""
        if package in APPS_BY_PACKAGE or package in self.learned or package in self.ignored or is_system_app(package):
            return
        self.learned[package] = guess_name(package)
        self._save_learned()

    def app_link(self, package: str) -> str:
        """Lien d'ouverture : catalogue, lien saisi par l'utilisateur, table connue, sinon fiche Play Store."""
        if package in APPS_BY_PACKAGE and APPS_BY_PACKAGE[package][5]:
            return APPS_BY_PACKAGE[package][5]
        return (
            self.custom_links.get(package)
            or KNOWN_LINKS.get(package)
            or f"market://details?id={package}"  # dernier recours : fiche (bouton « Ouvrir »)
        )

    def suggested_link(self, package: str) -> str:
        """Lien affiché dans la fenêtre ✎ : saisi par l'utilisateur ou connu (jamais la fiche de secours)."""
        return self.custom_links.get(package) or KNOWN_LINKS.get(package, "")

    def rename_learned(self, package: str, name: str, link: str = "") -> None:
        self.learned[package] = name.strip() or guess_name(package)
        link = link.strip()
        if link and link != KNOWN_LINKS.get(package):
            self.custom_links[package] = link
        else:
            self.custom_links.pop(package, None)
        self.store.put("links", apps=self.custom_links)
        self._save_learned()

    def forget_learned(self, package: str) -> None:
        # « Oublier » l'ajoute aux ignorées pour ne pas la réapprendre aussitôt.
        del self.learned[package]
        if package in self.favorites:
            self.favorites.remove(package)
            self._save_favorites()
        self.ignored.add(package)
        self.store.put("ignored", packages=sorted(self.ignored))
        self._save_learned()

    def _save_learned(self) -> None:
        self.store.put("learned", apps=self.learned)
        self.root.get_screen("remote").show_favorites(self.favorites)  # noms à jour sur les vignettes
        if self.root.current == "apps":
            self.root.get_screen("apps").refresh()

    def open_apps(self, mode: str) -> None:
        self.root.get_screen("apps").mode = mode
        self.show("apps")

    def pick_favorite(self) -> None:
        self.open_apps("pick")

    @property
    def favorites_full(self) -> bool:
        return len(self.favorites) >= MAX_FAVORITES

    def add_favorite(self, package: str) -> None:
        if self.favorites_full:
            return
        self.favorites.append(package)
        self._save_favorites()
        self.show("remote", "right")

    def remove_favorite(self, package: str) -> None:
        self.favorites.remove(package)
        self._save_favorites()

    def _save_favorites(self) -> None:
        self.store.put("favorites", packages=self.favorites)
        self.root.get_screen("remote").show_favorites(self.favorites)

    def show(self, screen: str, direction: str = "left") -> None:
        self.root.transition.direction = direction
        self.root.current = screen

    def send_key(self, key: str) -> None:
        if DEMO:
            self.root.get_screen("remote").status = f"Démo : {key}"
            return
        try:
            self.remote.send(key)
        except ConnectionClosed:
            self.root.get_screen("remote").status = "Déconnecté — reconnexion…"

    def open_live_tv(self) -> None:
        self.launch_app(OQEE_PACKAGE, "OQEE TV")

    # --- Micro : dictée sur le téléphone ------------------------------------

    def dictate(self) -> None:
        """Dictée : le téléphone transcrit, puis le texte est tapé dans le champ de la TV."""
        if DEMO:
            self._on_dictation("vidéos de chats")
            return
        if not ON_ANDROID:  # pas de dictée sur PC : clavier texte à la place
            pad = KeypadPopup()
            pad.open()
            pad.mode = "text"
            return
        from dictation import start_dictation

        # Le résultat arrive du thread Android : on revient dans la boucle Kivy.
        start_dictation(lambda text: Clock.schedule_once(lambda _dt: self._on_dictation(text)))

    def _on_dictation(self, text: str | None) -> None:
        status = self.root.get_screen("remote")
        words = clean_text(text or "").strip()
        if not words:
            status.status = "Dictée annulée ou rien compris"
            return
        separator = " " if self.tv_text and not self.tv_text.endswith(" ") else ""
        Logger.info(f"Telecommande: dictée {text!r}")
        self.sync_text(self.tv_text + separator + words)
        status.status = f"Dicté : « {words} »"

    def sync_text(self, new: str) -> None:
        """Fait passer le champ de la TV de `self.tv_text` à `new` : Effacer puis ajout."""
        old = self.tv_text
        if new == old:
            return
        common = 0
        while common < min(len(old), len(new)) and old[common] == new[common]:
            common += 1
        deletions, additions = len(old) - common, new[common:]
        self.tv_text = new
        Logger.info(f"Telecommande: texte -{deletions} +{additions!r} {self.remote.ime_state()}")
        if DEMO:
            self.root.get_screen("remote").status = f"Démo : -{deletions} +« {additions} »"
            return
        asyncio.create_task(self._edit_tv_text(deletions, additions))

    def clear_tv_text(self) -> None:
        # Seulement ce que l'app a tapé : un Effacer de trop sur un champ vide vaut
        # « Retour » dans YouTube (sortie de l'app).
        count, self.tv_text = len(self.tv_text), ""
        Logger.info(f"Telecommande: vider -{count}")
        if DEMO:
            self.root.get_screen("remote").status = f"Démo : vider -{count}"
            return
        asyncio.create_task(self._edit_tv_text(count, ""))

    def _on_current_app(self, package: str) -> None:
        self.current_app = package
        self.tv_text = ""  # autre app : le champ de la TV n'est plus celui qu'on a rempli
        self.learn_app(package)

    async def _edit_tv_text(self, deletions: int, additions: str) -> None:
        async with self._text_lock:  # une modification à la fois, dans l'ordre de frappe
            try:
                await self.remote.delete(deletions)
                self.remote.send_text(additions)
            except ConnectionClosed:
                self.root.get_screen("remote").status = "Déconnecté — reconnexion…"

    def launch_app(self, package: str, name: str) -> None:
        self.show("remote", "right")
        link = self.app_link(package)
        Logger.info(f"Telecommande: ouvrir {name} via {link}")
        if DEMO:
            self.root.get_screen("remote").status = f"Démo : ouvrir {name}"
            return
        asyncio.create_task(self._launch(link))

    async def _launch(self, link: str) -> None:
        try:
            if self.current_app == SCREENSAVER_PACKAGE:
                self.remote.send("BACK")
                await asyncio.sleep(SCREENSAVER_EXIT_DELAY)
            self.remote.launch_app(link)
        except ConnectionClosed:
            self.root.get_screen("remote").status = "Déconnecté — reconnexion…"

    # --- Logique asynchrone -------------------------------------------------

    async def _connect(self, host: str) -> None:
        setup = self.root.get_screen("setup")
        setup.message = f"Connexion à {host}…"
        setup.busy = False
        try:
            name = await self.remote.connect(host)
        except InvalidAuth:
            # Le Player refuse de la même façon un appareil non appairé et un 2e appareil
            # alors qu'un autre est déjà connecté : si on s'est déjà connecté à ce Player,
            # on ne relance pas l'appairage d'office (un code s'afficherait sur la TV pour rien).
            if host in self.paired_hosts:
                setup.message = (
                    "Le Player refuse la connexion.\n"
                    "Il est sans doute déjà utilisé par un autre appareil :\n"
                    "ferme l'app sur l'autre appareil puis réessaie."
                )
                setup.busy = True
                self.root.current = "setup"
            else:
                await self._start_pairing()
            return
        except (CannotConnect, OSError):
            self.root.current = "setup"
            if host in self.paired_hosts:
                setup.message = (
                    "Le Player est éteint (veille profonde).\n"
                    "Débranche puis rebranche son alimentation :\n"
                    "l'app se connectera toute seule dès qu'il a démarré."
                )
                self._retry_ev = Clock.schedule_once(lambda _dt: self.connect(host), RETRY_DELAY)
            else:
                setup.message = f"Player injoignable ({host}).\nVérifie l'IP et qu'il est allumé."
            return
        except Exception as err:  # on affiche plutôt que de laisser la tâche mourir
            setup.message = f"Erreur inattendue : {err!r}"
            self.root.current = "setup"
            return
        self.store.put("player", host=host)
        if host not in self.paired_hosts:
            self.paired_hosts.append(host)
            self.store.put("paired", hosts=self.paired_hosts, cert=self.remote.cert_name)
        self.root.get_screen("remote").status = f"Connecté à {name}"
        self.root.current = "remote"

    async def _search_players(self) -> None:
        setup = self.root.get_screen("setup")
        setup.searching = True
        setup.show_found([])
        setup.message = "Recherche du Player sur le Wi-Fi…"
        try:
            hosts = await discovery.scan()
            names = await asyncio.gather(*(self.remote.player_name(h) for h in hosts))
        except Exception as err:  # on affiche plutôt que de laisser la tâche mourir
            setup.message = f"Erreur pendant la recherche : {err!r}"
            return
        finally:
            setup.searching = False
        players = [(h, n or "Appareil Android TV") for h, n in zip(hosts, names)]
        Logger.info(f"Telecommande: Players trouvés {players}")
        if self.root.current != "setup":  # connecté entre-temps (saisie manuelle)
            return
        setup.show_found(players)
        if not players:
            setup.message = (
                "Aucun Player trouvé.\n"
                "Vérifie que le téléphone est sur le Wi-Fi de la Freebox\n"
                "et que le Player est allumé, ou saisis son adresse IP."
            )
        elif len(players) == 1:
            setup.ids.host_input.text = players[0][0]
            setup.message = "Player trouvé : touche-le pour te connecter."
        else:
            setup.message = "Plusieurs appareils trouvés : choisis le Player."

    async def _check_update(self) -> None:
        """Au démarrage : propose la mise à jour si une version plus récente est publiée."""
        found = await asyncio.to_thread(updater.newer_version)
        if found:
            Logger.info(f"Telecommande: mise à jour disponible {found[0]}")
            UpdatePopup(latest=found[0]).open()

    async def _start_pairing(self) -> None:
        pairing = self.root.get_screen("pairing")
        pairing.ids.code_input.text = ""
        try:
            await self.remote.start_pairing()
        except (CannotConnect, ConnectionClosed, OSError) as err:
            self.root.get_screen("setup").message = f"Échec de l'appairage : {err}"
            self.root.current = "setup"
            return
        pairing.message = "Un code s'affiche sur la TV.\nSaisis-le ci-dessous."
        self.root.current = "pairing"

    async def _finish_pairing(self, code: str) -> None:
        pairing = self.root.get_screen("pairing")
        try:
            await self.remote.finish_pairing(code)
        except InvalidAuth:
            pairing.message = "Code incorrect, un nouveau code va s'afficher."
            await self._start_pairing()
            return
        except (CannotConnect, ConnectionClosed, OSError) as err:
            pairing.message = f"Erreur : {err}"
            return
        await self._connect(self.remote.host)

    def _on_availability_changed(self, available: bool) -> None:
        screen = self.root.get_screen("remote")
        screen.status = "Connecté" if available else "Déconnecté — reconnexion…"


if __name__ == "__main__":
    asyncio.run(TelecommandeApp().async_run(async_lib="asyncio"))
