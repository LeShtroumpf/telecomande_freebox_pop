"""Banc d'essai : piloter le Player depuis le PC, sans reconstruire l'APK.

Utilise le même client que l'app (remote_client.py) et le dossier data/.

    python tools/player_lab.py pair 192.168.1.30     # affiche un code sur la TV
        → écrire le code dans data/pairing_code.txt (le script l'attend)
    python tools/player_lab.py key HOME
    python tools/player_lab.py launch https://www.youtube.com
    python tools/player_lab.py text "stranger things"   # ajouté au champ actif de la TV
    python tools/player_lab.py key DEL DEL              # efface 2 caractères
    python tools/player_lab.py watch 20                # affiche ce que le Player envoie
"""

import asyncio
import logging
import os
import socket
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from remote_client import FreeboxRemote, InvalidAuth, clean_text  # noqa: E402

DATA = os.path.join(ROOT, "data")
HOST_FILE = os.path.join(DATA, "lab_host.txt")
CODE_FILE = os.path.join(DATA, "pairing_code.txt")


async def connect(remote: FreeboxRemote) -> None:
    with open(HOST_FILE) as f:
        host = f.read().strip()
    name = await remote.connect(host)
    print(f"Connecté à {name} ({host})")
    await asyncio.sleep(1)  # laisse le Player envoyer son état (app courante, IME…)


async def main(cmd: str, *args: str) -> None:
    remote = FreeboxRemote(DATA, socket.gethostname())  # même nom que l'app PC (même certificat)
    remote.on_current_app_changed = lambda pkg: print(f"  app au premier plan : {pkg}")

    if cmd == "pair":
        host = args[0]
        with open(HOST_FILE, "w") as f:
            f.write(host)
        try:
            await remote.connect(host)
            print("Déjà appairé.")
            return
        except InvalidAuth:
            pass
        if os.path.exists(CODE_FILE):
            os.remove(CODE_FILE)
        await remote.start_pairing()
        print(f"Code affiché sur la TV. En attente de {CODE_FILE}…", flush=True)
        while not os.path.exists(CODE_FILE):
            await asyncio.sleep(0.5)
        with open(CODE_FILE) as f:
            code = f.read().strip()
        os.remove(CODE_FILE)
        await remote.finish_pairing(code)
        print("Appairage réussi.")
        await connect(remote)
        return

    await connect(remote)
    if cmd == "key":
        for key in args:
            remote.send(key)
            print(f"  touche {key}")
            await asyncio.sleep(0.3)
    elif cmd == "launch":
        remote._remote.send_launch_app_command(args[0])  # lien brut, sans préfixe market://
        print(f"  lancement : {args[0]}")
        await asyncio.sleep(4)  # le Player signale le changement d'app avec retard
    elif cmd == "text":
        print(f"  saisie : {remote.ime_state()}")
        remote.send_text(clean_text(args[0]))
        print(f"  texte envoyé : {clean_text(args[0])}")
    elif cmd == "watch":
        await asyncio.sleep(float(args[0]) if args else 20)
    await asyncio.sleep(1)
    remote.disconnect()


if __name__ == "__main__":
    if "-v" in sys.argv:
        sys.argv.remove("-v")
        logging.basicConfig(level=logging.DEBUG)
    asyncio.run(main(*sys.argv[1:]))
