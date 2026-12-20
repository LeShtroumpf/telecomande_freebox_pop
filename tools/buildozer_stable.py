"""Lance buildozer en ignorant les préversions des build-tools Android.

Buildozer 1.6.0 installe toujours les build-tools les plus récents de la liste du
SDK, préversions comprises, et ne tient pas compte de android.build_tools_version.
Le 20/12/2026, la plus récente était « 38.0.0rc2 », que sdkmanager ne sait pas
installer : le build échouait (« Aidl not found »). On retire les préversions de
la liste avant que buildozer ne choisisse.

    python tools/buildozer_stable.py android release
"""

import sys

from buildozer.scripts.client import main
from buildozer.targets.android import TargetAndroid

_list_versions = TargetAndroid._android_list_build_tools_versions


def _stable_versions(self):
    return [v for v in _list_versions(self) if not v.is_prerelease]


TargetAndroid._android_list_build_tools_versions = _stable_versions

if __name__ == "__main__":
    sys.argv[0] = "buildozer"
    sys.exit(main())
