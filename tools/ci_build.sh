#!/usr/bin/env bash
# Construction de l'APK signé, commune à la CI GitHub et au test local (tools/ci_local.sh).
#
# Prérequis : Python avec les paquets de BUILD_DEPS ci-dessous, Java 17, Rust (rustup)
# et la clé de signature dans $KEYSTORE (chemin du fichier .keystore).
# Résultat : dist/<APK_NAME>
set -euo pipefail
cd "$(dirname "$0")/.."

[[ -f "${KEYSTORE:-}" ]] || { echo "KEYSTORE : clé de signature introuvable (${KEYSTORE:-non défini})" >&2; exit 1; }
rustup target add aarch64-linux-android

# Clé de débogage Android d'origine : mots de passe par défaut « android ».
export P4A_RELEASE_KEYSTORE="$KEYSTORE" P4A_RELEASE_KEYSTORE_PASSWD=android
export P4A_RELEASE_KEYALIAS=androiddebugkey P4A_RELEASE_KEYALIAS_PASSWD=android
python tools/buildozer_stable.py android release

APK_NAME=$(python -c "import version; print(version.APK_NAME)")
mkdir -p dist
cp "$(ls -t bin/*release*.apk | head -1)" "dist/$APK_NAME"
echo "APK : dist/$APK_NAME"
