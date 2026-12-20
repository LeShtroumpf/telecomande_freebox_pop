#!/usr/bin/env bash
# Publie une nouvelle version de l'app sur GitHub (les téléphones la proposent au démarrage).
#
#   1. Augmenter __version__ dans version.py (ex. 0.2.0 → 0.3.0)
#   2. ./release.sh "Ce qui change dans cette version"
#
# Construit l'APK signé avec keystore/telecommande.keystore (la même clé que les
# versions déjà installées : sinon Android refuse la mise à jour), puis crée la
# version vX.Y.Z sur GitHub avec l'APK joint sous un nom fixe, pour que le lien
# …/releases/latest/download/telecommande-freebox.apk pointe toujours sur la dernière.
set -euo pipefail
cd "$(dirname "$0")"

NOTES="${1:-}"
VERSION=$(python3 -c "import version; print(version.__version__)")
REPO=$(python3 -c "import version; print(version.GITHUB_REPO)")
APK_NAME=$(python3 -c "import version; print(version.APK_NAME)")
TAG="v$VERSION"
KEYSTORE="$PWD/keystore/telecommande.keystore"
GH=$(command -v gh || echo "$PWD/tools/gh/bin/gh")

[[ -f "$KEYSTORE" ]] || { echo "Clé de signature absente : $KEYSTORE" >&2; exit 1; }
[[ -x "$GH" ]] || { echo "GitHub CLI (gh) introuvable : installe-le dans tools/gh/." >&2; exit 1; }
[[ -z "$(git status --porcelain)" ]] || { echo "Des modifications ne sont pas commitées." >&2; exit 1; }
if git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
    echo "La version $TAG existe déjà : augmente __version__ dans version.py." >&2
    exit 1
fi

echo "== Construction de $TAG"
mkdir -p .buildhome dist
# Clé de débogage Android d'origine (mots de passe par défaut « android ») : c'est celle
# qui signe les APK déjà installés, on la garde pour que les mises à jour passent.
HOME="$PWD/.buildhome" PATH="$PWD/venv/bin:$PWD/.buildhome/.cargo/bin:$PATH" VIRTUAL_ENV="$PWD/venv" \
P4A_RELEASE_KEYSTORE="$KEYSTORE" P4A_RELEASE_KEYSTORE_PASSWD=android \
P4A_RELEASE_KEYALIAS=androiddebugkey P4A_RELEASE_KEYALIAS_PASSWD=android \
    buildozer android release

APK=$(ls -t bin/*-"$VERSION"-*release*.apk | head -1)
cp "$APK" "dist/$APK_NAME"
echo "APK : dist/$APK_NAME"

echo "== Publication sur GitHub ($REPO)"
git tag "$TAG"
git push origin HEAD "$TAG"
"$GH" release create "$TAG" "dist/$APK_NAME" --repo "$REPO" --title "Version $VERSION" --notes "${NOTES:-Version $VERSION}"
echo "Publié. Lien d'installation : https://github.com/$REPO/releases/latest/download/$APK_NAME"
