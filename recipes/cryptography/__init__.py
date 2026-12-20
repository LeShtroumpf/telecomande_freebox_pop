"""Recette python-for-android de cryptography, avec lien explicite vers libpython.

La recette officielle ne lie pas le module Rust (_rust.abi3.so) à libpython :
sur Android, le chargeur refuse alors de l'ouvrir au démarrage de l'app
(« cannot locate symbol PyExc_TypeError »). On ajoute -lpython3.X aux options
de lien Rust ; le reste est inchangé.
"""

from pythonforandroid.recipes.cryptography import CryptographyRecipe


class LinkedCryptographyRecipe(CryptographyRecipe):
    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)
        env["RUSTFLAGS"] += " -Clink-arg=-lpython{}".format(self.python_major_minor_version)
        return env


recipe = LinkedCryptographyRecipe()
