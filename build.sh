#!/usr/bin/env bash
# Construit l'APK et l'installe sur le téléphone branché en USB.
#
#   ./build.sh          build debug + installation + lancement
#   ./build.sh build    build seulement
#
# Tout reste dans le projet : Buildozer met SDK/NDK/caches dans $HOME/.buildozer
# Gradle dans $HOME/.gradle, Rust (pour cryptography) dans $HOME/.cargo et
# $HOME/.rustup : on pointe donc HOME sur .buildhome/.
# Le téléphone est branché sur Windows : on passe par l'adb Windows (tools/).
set -euo pipefail
cd "$(dirname "$0")"

ADB=tools/platform-tools-windows/adb.exe
PACKAGE=org.perso.telecommandefree

mkdir -p .buildhome
HOME="$PWD/.buildhome" PATH="$PWD/venv/bin:$PWD/.buildhome/.cargo/bin:$PATH" VIRTUAL_ENV="$PWD/venv" python tools/buildozer_stable.py android debug

[[ "${1:-}" == "build" ]] && exit 0

APK=$(ls -t bin/*.apk | head -1)
echo "Installation de $APK…"
# adb.exe est un programme Windows : il faut lui donner un chemin Windows.
"$ADB" install -r "$(wslpath -w "$APK")"
"$ADB" shell monkey -p "$PACKAGE" -c android.intent.category.LAUNCHER 1 >/dev/null
echo "App lancée sur le téléphone."
