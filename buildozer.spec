[app]
title = Télécommande Freebox
package.name = telecommandefree
package.domain = org.perso
source.dir = .
source.include_exts = py,kv,png,jpg,atlas,ttf
source.exclude_dirs = .venv,venv,.idea,bin,.buildozer,.buildhome,tools,junks,data,.kivy,tests,recipes,keystore,dist
# Version lue dans version.py (__version__).
version.regex = __version__ = ['"](.*)['"]
version.filename = %(source.dir)s/version.py

# Dépendances embarquées dans l'APK (recettes python-for-android + pip).
# Python épinglé sur la version du projet (.python-version) ; p4a prendrait 3.14 par défaut.
requirements = python3==3.13.6,hostpython3==3.13.6,kivy,androidtvremote2,aiofiles,protobuf,cryptography,certifi

orientation = portrait
fullscreen = 0

android.permissions = INTERNET,ACCESS_NETWORK_STATE,ACCESS_WIFI_STATE
android.api = 34
android.minapi = 24
# NDK figé (même version en local et dans la CI). Les build-tools, eux, sont choisis
# par buildozer : lancé via tools/buildozer_stable.py pour écarter les préversions.
android.ndk = 28c
android.archs = arm64-v8a
android.accept_sdk_license = True
# « buildozer android release » produit un APK (installable à la main), pas un AAB.
android.release_artifact = apk

# python-for-android figé (même version en local et dans la CI GitHub).
p4a.commit = v2026.05.09
# Recettes python-for-android propres au projet (voir recipes/).
p4a.local_recipes = ./recipes

[buildozer]
log_level = 2
warn_on_root = 1
