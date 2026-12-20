"""Version de l'app et dépôt GitHub où sont publiées les mises à jour.

buildozer.spec lit __version__ ici (version.regex) : c'est la seule chose à
changer pour publier une nouvelle version : la CI la publie au push sur main.
"""

__version__ = "0.2.0"

# Dépôt GitHub public « propriétaire/nom » qui héberge les versions (GitHub Releases).
GITHUB_REPO = "LeShtroumpf/telecomande_freebox_pop"
# Nom du fichier APK joint à chaque version : le lien de téléchargement reste fixe,
# https://github.com/<GITHUB_REPO>/releases/latest/download/<APK_NAME>
APK_NAME = "telecommande-freebox.apk"
