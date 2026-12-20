"""Test de fumée de l'interface, en mode démo (aucun Player nécessaire).

Lance l'app avec des données jetables (tests/.data), simule des appuis,
vérifie le comportement et enregistre des captures dans tests/screenshots/.

    python tests/ui_smoke.py
"""

import asyncio
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(HERE, ".data")
SHOTS = os.path.join(HERE, "screenshots")

shutil.rmtree(DATA, ignore_errors=True)
shutil.rmtree(SHOTS, ignore_errors=True)  # Kivy numérote les captures au lieu de les écraser
os.makedirs(SHOTS, exist_ok=True)
os.environ.update(TELECOMMANDE_DEMO="1", TELECOMMANDE_DATA=DATA, KIVY_NO_ARGS="1")

# Données d'une ancienne version (relevées sur le téléphone le 24/09) : doivent être nettoyées.
import json  # noqa: E402

os.makedirs(DATA)
with open(os.path.join(DATA, "settings.json"), "w") as f:
    json.dump({
        "learned": {"apps": {
            "net.oqee.launcher": "Oqee",
            "org.videolan.vlc": "VLC perso",
            "tv.twitch.android.app": "Twitch",
            "net.oqee.androidtv": "Oqee",
            "com.google.android.permissioncontroller": "Permissioncontroller",
        }},
        "keyboard": {"method": "text"},
    }, f)
sys.path.insert(0, ROOT)

from kivy.config import Config  # noqa: E402

Config.set("graphics", "width", "400")
Config.set("graphics", "height", "800")

from kivy.clock import Clock  # noqa: E402
from kivy.core.window import Window  # noqa: E402

import main  # noqa: E402

app = main.TelecommandeApp()
failures = []


def check(label, condition):
    print(("OK   " if condition else "FAIL ") + label)
    if not condition:
        failures.append(label)


def status():
    return app.root.get_screen("remote").status


def rows():
    return [w for w in reversed(app.root.get_screen("apps").ids.app_list.children) if isinstance(w, main.AppRow)]


def row(name):
    return next(r for r in rows() if r.app_name == name)


def top_menu():
    remote = app.root.get_screen("remote")
    return next(w for w in remote.walk() if getattr(w, "text", None) == "" and w.fill[3] == 0)


def shot(name):
    Window.screenshot(os.path.join(SHOTS, f"{name}.png"))


def scenario():
    app.root.transition.duration = 0
    check(
        "nettoyage : accueil, doublons (OQEE, Twitch) et appli système retirés",
        sorted(app.learned) == ["org.videolan.vlc"],  # Twitch est passé au catalogue
    )
    check("nettoyage : nom personnalisé conservé", app.learned["org.videolan.vlc"] == "VLC perso")
    check("nettoyage : ancien réglage clavier supprimé", not app.store.exists("keyboard"))
    app.learn_app("com.android.vending.foo")
    app.learn_app("com.google.android.tungsten.setupwraith")
    check("appli système jamais détectée", len(app.learned) == 1)
    app.learn_app("com.molotov.tv")
    yield

    # ≡ du haut : liste « Applications », tout est listé, toucher = ouvrir
    top_menu().dispatch("on_release")
    yield
    screen = app.root.get_screen("apps")
    names = [r.app_name for r in rows()]
    check("≡ ouvre la liste en mode launch", app.root.current == "apps" and screen.mode == "launch")
    check("les raccourcis sont aussi listés", "Netflix" in names)
    check("les apps détectées sont listées", "Molotov" in names)
    check("« Toutes les applications » en bas", names[-1] == "Toutes les applications")
    check("aucune ligne grisée", not any(r.full for r in rows()))
    shot("apps_launch")
    favorites_before = list(app.favorites)
    row("Spotify").dispatch("on_release")
    yield
    check("toucher ouvre l'app", status() == "Démo : ouvrir Spotify" and app.root.current == "remote")
    check("sans l'ajouter aux raccourcis", app.favorites == favorites_before)

    # « Toutes les applications » → touche ALL_APPS
    app.open_apps("launch")
    yield
    row("Toutes les applications").dispatch("on_release")
    yield
    check("« Toutes les applications » envoie ALL_APPS", status() == "Démo : ALL_APPS")

    # + : mode « pick » inchangé
    app.pick_favorite()
    yield
    check("+ ouvre le sélecteur", screen.mode == "pick" and "Netflix" not in [r.app_name for r in rows()])
    check("sélecteur plein → lignes grisées", all(r.full for r in rows()))
    shot("apps_pick_full")

    # Renommer une app détectée qui est en raccourci met à jour la vignette
    app.remove_favorite("com.wbd.stream")
    app.add_favorite("com.molotov.tv")
    app.rename_learned("com.molotov.tv", "Molotov TV")
    tiles = [w.text for w in app.root.get_screen("remote").ids.fav_grid.children if isinstance(w, main.AppTile)]
    check("renommer met à jour la vignette", "Molotov TV" in tiles)
    # Oublier une app en raccourci la retire aussi des raccourcis
    main.RenamePopup(package="com.molotov.tv").forget()
    check("oublier retire le raccourci", "com.molotov.tv" not in app.favorites)
    shot("remote")

    # Bouton TV en direct (ancien « guide »)
    remote = app.root.get_screen("remote")
    next(w for w in remote.walk() if getattr(w, "text", None) == "\ue639").dispatch("on_release")
    check("bouton TV en direct → ouvre OQEE TV", status() == "Démo : ouvrir OQEE TV")

    # Liens des apps détectées : table connue, lien personnalisé, sinon fiche Play Store
    check("VLC détecté → lien connu vlc://", app.app_link("org.videolan.vlc") == "vlc://")
    check("app inconnue → fiche Play Store", app.app_link("com.exemple.tv") == "market://details?id=com.exemple.tv")
    app.learn_app("com.exemple.tv")
    app.rename_learned("com.exemple.tv", "Exemple", "exemple://home")
    check("lien saisi dans ✎ → utilisé", app.app_link("com.exemple.tv") == "exemple://home")
    check("lien saisi → enregistré", app.store.get("links")["apps"] == {"com.exemple.tv": "exemple://home"})
    app.rename_learned("org.videolan.vlc", "VLC", "vlc://")
    check("lien identique au lien connu → pas stocké en double", "org.videolan.vlc" not in app.custom_links)
    check("fenêtre ✎ : pas de fiche Play Store préremplie", app.suggested_link("tv.inconnue.app") == "")

    rename = main.RenamePopup(package="org.videolan.vlc")
    rename.open()
    yield
    shot("rename")
    check("fenêtre ✎ : lien connu prérempli", rename.ids.link_input.text == "vlc://")
    rename.dismiss()

    # Lancement pendant l'écran de veille : Retour d'abord, puis le lien
    ops = []
    app.remote.send = lambda key, long_press=False: ops.append(key)
    app.remote.launch_app = lambda link: ops.append(link)
    main.DEMO = False
    main.SCREENSAVER_EXIT_DELAY = 0.01
    app._on_current_app("com.google.android.backdrop")
    app.launch_app("tv.twitch.android.app", "Twitch")
    yield
    check("écran de veille : Retour puis lancement", ops == ["BACK", "twitch://home"])
    ops.clear()
    app._on_current_app("net.oqee.launcher")
    app.launch_app("tv.twitch.android.app", "Twitch")
    yield
    check("sans écran de veille : pas de Retour", ops == ["twitch://home"])
    main.DEMO = True

    # Micro : dictée (démo : « vidéos de chats » reconnu)
    app.tv_text = ""
    mic = next(w for w in remote.walk() if getattr(w, "text", None) == "\ue029")
    mic.dispatch("on_release")
    check("dictée → texte tapé sur la TV, sans accents", app.tv_text == "videos de chats" and status() == "Dicté : « videos de chats »")
    app._on_dictation("noirs")
    check("dictée suivante → ajoutée avec une espace", app.tv_text == "videos de chats noirs")
    app._on_dictation(None)
    check("dictée annulée → rien d'envoyé", app.tv_text == "videos de chats noirs" and status() == "Dictée annulée ou rien compris")
    app.tv_text = ""

    # Pavé numérique → bascule ABC → clavier texte
    from kivy.factory import Factory

    pad = Factory.KeypadPopup()
    pad.open()
    yield
    shot("keypad_digits")
    abc = next(w for w in pad.walk() if getattr(w, "text", "") == "ABC")
    covering = [w for w in pad.walk() if w.disabled and w.collide_point(*abc.center)]
    check("rien de désactivé sous « ABC » (touchers pas avalés)", not covering)
    check("mode chiffres : aucun élément du mode texte présent", pad.text_input not in list(pad.walk()))
    seven = next(w for w in pad.walk() if getattr(w, "key", "") == "7")
    seven.dispatch("on_press")
    seven.dispatch("on_release")
    check("pavé : 7 envoie la touche 7", status() == "Démo : 7")
    next(w for w in pad.walk() if getattr(w, "text", "") == "ABC").dispatch("on_release")
    yield
    check("ABC bascule en mode texte", pad.mode == "text")
    check("le champ texte prend le focus", pad.text_input.focus)
    field = pad.text_input
    field.text = "c"
    check("saisie en direct : 1re lettre envoyée", status() == "Démo : -0 +« c »")
    field.text = "caf"
    check("lettres suivantes : seul l'ajout est envoyé", status() == "Démo : -0 +« af »")
    field.text = "café !"
    check("accents retirés, ! ignoré", status() == "Démo : -0 +« e  »")
    field.text = "caf"
    check("effacement sur le téléphone → Effacer à la TV", status() == "Démo : -2 +«  »")  # « cafe␣ » → « caf »
    field.text = "chat"
    check("correction en milieu de mot → efface puis retape", status() == "Démo : -2 +« hat »")
    shot("keypad_text")
    next(w for w in pad.walk() if getattr(w, "text", "") == "Vider ce que j'ai tapé").dispatch("on_release")
    check("Vider : champ local vidé", field.text == "")
    check("Vider : exactement les 4 lettres tapées (« chat »)", status() == "Démo : vider -4")
    field.text = "ok"
    check("après Vider, on repart de zéro", status() == "Démo : -0 +« ok »")

    # Le texte tapé survit à la fermeture du clavier, pas au changement d'app
    pad.dismiss()
    pad = Factory.KeypadPopup()
    pad.open()
    pad.mode = "text"
    yield
    check("clavier rouvert : texte déjà tapé repris", pad.text_input.text == "ok")
    backspace = next(w for w in pad.walk() if getattr(w, "text", "") == "\ue14a")
    backspace.dispatch("on_press")
    backspace.dispatch("on_release")
    check("⌫ efface la dernière lettre tapée", pad.text_input.text == "o" and status() == "Démo : -1 +«  »")
    app._on_current_app("com.netflix.ninja")
    check("changement d'app : texte oublié", app.tv_text == "")
    pad.text_input.text = ""
    backspace.dispatch("on_press")
    backspace.dispatch("on_release")
    check("⌫ sur champ vide : un Effacer brut vers la TV", status() == "Démo : DEL")
    field = pad.text_input

    # Ordre réel des envois (faux Player) : effacements puis ajout, sans chevauchement
    import asyncio

    ops = []

    async def fake_delete(count):
        for _ in range(count):
            ops.append("DEL")
            await asyncio.sleep(0.01)

    app.remote.delete = fake_delete
    app.remote.send_text = lambda text: ops.append(text) if text else None
    loop = asyncio.get_running_loop()
    loop.create_task(app._edit_tv_text(0, "chien"))
    loop.create_task(app._edit_tv_text(3, "at"))
    loop.create_task(app._edit_tv_text(0, " noir"))
    yield
    check("envois dans l'ordre de frappe", ops == ["chien", "DEL", "DEL", "DEL", "at", " noir"])
    next(w for w in pad.walk() if getattr(w, "text", "") == "123").dispatch("on_release")
    yield
    check("123 revient aux chiffres", pad.mode == "digits")
    pad.dismiss()
    yield

    # Connexion refusée : Player occupé (déjà appairé) vs jamais appairé
    import asyncio

    from remote_client import InvalidAuth

    calls = []

    async def refuse(host):
        raise InvalidAuth()

    async def accept(host):
        return "Freebox Player POP"

    async def fake_pairing():
        calls.append("pairing")

    app.remote.connect = refuse
    app.remote.start_pairing = fake_pairing
    setup = app.root.get_screen("setup")
    asyncio.get_running_loop().create_task(app._connect("192.168.1.50"))
    yield
    check("jamais appairé → appairage lancé", calls == ["pairing"] and not setup.busy)
    app.remote.connect = accept
    asyncio.get_running_loop().create_task(app._connect("192.168.1.50"))
    yield
    check("connexion réussie → Player mémorisé", "192.168.1.50" in app.store.get("paired")["hosts"])
    app.forget_player()
    app.remote.connect = refuse
    calls.clear()
    asyncio.get_running_loop().create_task(app._connect("192.168.1.50"))
    yield
    check("déjà appairé → message « occupé », pas d'appairage", setup.busy and calls == [] and app.root.current == "setup")
    shot("setup_busy")
    app.repair()
    yield
    check("« Refaire l'appairage » relance l'appairage", calls == ["pairing"] and not setup.busy)

    # Player éteint (déjà appairé) : message + essais automatiques jusqu'au rallumage
    from remote_client import CannotConnect

    main.RETRY_DELAY = 0.2
    attempts = []

    async def off(host):
        attempts.append(host)
        raise CannotConnect()

    app.remote.connect = off
    loop = asyncio.get_running_loop()
    loop.create_task(app._connect("192.168.1.50"))
    yield
    yield
    check("Player éteint → message veille profonde + rebrancher", "veille profonde" in setup.message and "rebranche" in setup.message)
    check("Player éteint → essais automatiques", len(attempts) >= 2)
    app.remote.connect = accept
    yield
    check("Player rallumé → connexion automatique", app.root.current == "remote")
    app.remote.connect = off
    loop.create_task(app._connect("10.0.0.9"))
    yield
    attempts.clear()
    yield
    check("Player jamais connecté → pas d'essais automatiques", attempts == [] and "Vérifie l'IP" in setup.message)

    # Recherche des Players sur le Wi-Fi (balayage simulé)
    import discovery
    from kivy.factory import Factory

    async def two_found():
        return ["192.168.1.20", "192.168.1.30"]

    async def names(host):
        return {"192.168.1.30": "Freebox Player POP"}.get(host)

    discovery.scan = two_found
    app.remote.player_name = names
    app.root.current = "setup"
    app.search_players()
    yield
    found = [w for w in setup.ids.found_box.children if isinstance(w, Factory.FoundButton)]
    check("recherche : un bouton par appareil trouvé", sorted(b.host for b in found) == ["192.168.1.20", "192.168.1.30"])
    check("recherche : nom lu sur le Player", any("Freebox Player POP" in b.text for b in found))
    check("recherche : terminée", not setup.searching and "Plusieurs" in setup.message)
    shot("setup_found")
    chosen = []
    app.connect = chosen.append
    next(b for b in found if b.host == "192.168.1.30").dispatch("on_release")
    check("toucher un Player trouvé → connexion à son adresse", chosen == ["192.168.1.30"])

    # Mise à jour disponible
    popup = main.UpdatePopup(latest="9.9.9")
    popup.open()
    yield
    shot("update_popup")
    opened = []
    main.updater.open_url = opened.append
    popup.download()
    check("mise à jour : ouvre le lien de l'APK", opened == [main.updater.DOWNLOAD_URL] and opened[0].endswith(".apk"))

    app.stop()


steps = scenario()


def tick(_dt):
    try:
        next(steps)
        Clock.schedule_once(tick, 0.4)
    except StopIteration:
        pass
    except Exception as err:
        failures.append(repr(err))
        app.stop()
        raise


Clock.schedule_once(tick, 1.0)
asyncio.run(app.async_run(async_lib="asyncio"))
print(f"\n{'ÉCHEC' if failures else 'SUCCÈS'} — captures dans {SHOTS}")
sys.exit(1 if failures else 0)
