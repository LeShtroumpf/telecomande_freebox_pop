# Télécommande Freebox Pop

Télécommande Android pour le **Player Freebox Pop**, via le Wi-Fi (protocole Android TV Remote).
Pas besoin d'émetteur infrarouge.

> Projet personnel, **non officiel** : non affilié à Free / Iliad. Freebox est une marque de Free.

## Installer l'app sur ton téléphone (Android)

1. Sur le téléphone, ouvre ce lien :
   **https://github.com/LeShtroumpf/telecomande_freebox_pop/releases/latest/download/telecommande-freebox.apk**
2. Le navigateur télécharge `telecommande-freebox.apk`. Ouvre-le (notification ou dossier Téléchargements).
3. Android demande d'autoriser l'installation depuis le navigateur :
   « Paramètres » → active « Autoriser cette source », puis reviens et touche « Installer ».
4. Si Play Protect affiche « Application inconnue », touche « Plus de détails » → « Installer quand même ».

## Premier lancement

1. Le téléphone doit être sur le **Wi-Fi de la Freebox**, et le Player allumé.
2. L'app cherche le Player toute seule : touche le bouton **Freebox Player POP** qui apparaît.
   (Sinon : saisis son adresse IP, visible sur mafreebox.freebox.fr → Périphériques réseau.)
3. Un code s'affiche sur la TV : saisis-le dans l'app. C'est fait une fois pour toutes.

Le Player n'accepte qu'une télécommande connectée à la fois : ferme l'app sur un téléphone avant
de l'utiliser sur un autre.

## Mises à jour

À chaque démarrage, l'app vérifie s'il existe une nouvelle version. Si oui, elle propose
« Télécharger » : ouvre le fichier téléchargé puis touche « Mettre à jour ». Les réglages et
l'appairage sont conservés.

---

## Développement

- `./build.sh` : build debug + installation sur le téléphone branché en USB (adb Windows).
- `python tests/ui_smoke.py` : test de l'interface en mode démo.
- Publier une version : augmenter `__version__` dans `version.py`, commiter, pousser sur `main`.
  GitHub Actions (`.github/workflows/release.yml`) construit l'APK signé à chaque push sur `main`,
  et si cette version n'est pas encore publiée, crée le tag `vX.Y.Z` et la version dans « Releases ».
- `tools/ci_local.sh` : rejoue le build de la CI en local, dans un environnement vierge
  (à lancer avant de pousser une modification du build).

La clé de signature `keystore/telecommande.keystore` n'est **pas** dans git : sans elle, impossible
de publier une mise à jour installable par-dessus l'app existante. Garde-en une copie à part.
La CI la lit dans le secret GitHub `KEYSTORE_BASE64` (le fichier encodé en base64).

## Licence

Code sous licence MIT (voir `LICENSE`).
Icônes : police Material Icons de Google, sous licence Apache 2.0 (`assets/LICENSE-MaterialIcons.txt`).
