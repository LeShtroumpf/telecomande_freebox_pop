#!/usr/bin/env bash
# Rejoue le build de la CI GitHub en local, dans un environnement vierge :
# copie propre du dépôt (modifications non commitées comprises), HOME vide
# (SDK/NDK retéléchargés comme sur GitHub) et venv neuf aux versions de la CI.
#
#   tools/ci_local.sh          build complet à partir de zéro (~45 min)
#   tools/ci_local.sh --keep   garde HOME et venv du dernier essai (plus rapide)
#
# Tout se passe dans .cibuild/ (ignoré par git). Journal : .cibuild/build.log
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CI="$ROOT/.cibuild"
cd "$ROOT"

if [[ "${1:-}" != "--keep" ]]; then
    rm -rf "$CI"
fi
mkdir -p "$CI/home"
# Rust : préinstallé dans HOME sur les machines GitHub ; ici on relie celui du projet
# (buildozer ne transmet pas RUSTUP_HOME / CARGO_HOME au build de cryptography).
rm -rf "$CI/home/.cargo" "$CI/home/.rustup"
ln -sfn "$ROOT/.buildhome/.cargo" "$CI/home/.cargo"
ln -sfn "$ROOT/.buildhome/.rustup" "$CI/home/.rustup"
rm -rf "$CI/repo"
mkdir -p "$CI/repo"
# Fichiers que verrait la CI : ceux suivis par git + les nouveaux non ignorés.
git ls-files -co --exclude-standard -z | xargs -0 cp --parents -t "$CI/repo"

if [[ ! -x "$CI/venv/bin/python" ]]; then
    python3 -m venv "$CI/venv"
    "$CI/venv/bin/pip" install -q $(sed -n 's/^ *BUILD_DEPS: "\(.*\)"$/\1/p' .github/workflows/release.yml)
fi

echo "Build dans $CI/repo (journal : $CI/build.log)…"
HOME="$CI/home" PATH="$CI/venv/bin:$CI/home/.cargo/bin:$PATH" VIRTUAL_ENV="$CI/venv" \
KEYSTORE="$ROOT/keystore/telecommande.keystore" \
    "$CI/repo/tools/ci_build.sh" > "$CI/build.log" 2>&1 \
    && echo "SUCCÈS : $CI/repo/dist/" \
    || { echo "ÉCHEC — fin du journal :"; tail -30 "$CI/build.log"; exit 1; }
