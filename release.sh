#!/usr/bin/env bash
# Publie une nouvelle version : la CI GitHub construit l'APK et le met en ligne
# (.github/workflows/release.yml) ; les téléphones la proposent au démarrage.
#
#   1. Augmenter __version__ dans version.py (ex. 0.2.0 → 0.3.0) et commiter
#   2. ./release.sh
#
# Le script crée le tag vX.Y.Z et l'envoie sur GitHub avec la branche.
# Suivi du build : onglet « Actions » du dépôt (~15 min, ~45 min la 1re fois).
set -euo pipefail
cd "$(dirname "$0")"

VERSION=$(python3 -c "import version; print(version.__version__)")
REPO=$(python3 -c "import version; print(version.GITHUB_REPO)")
TAG="v$VERSION"

[[ -z "$(git status --porcelain)" ]] || { echo "Des modifications ne sont pas commitées." >&2; exit 1; }
if git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
    echo "La version $TAG existe déjà : augmente __version__ dans version.py." >&2
    exit 1
fi

git tag -a "$TAG" -m "Version $VERSION"
git push origin HEAD "$TAG"
echo "Tag $TAG envoyé. Build en cours : https://github.com/$REPO/actions"
echo "Lien d'installation : https://github.com/$REPO/releases/latest/download/telecommande-freebox.apk"
