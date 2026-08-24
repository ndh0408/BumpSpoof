"""
resources.py — locate bundled files across the three install layouts.

The same BumpSpoof code runs from a git checkout, a `pip install .` copy and a
PyInstaller one-folder build, and the bundled Companion APK has to be found in
all three without hardcoding a working directory:

  * checkout      -> <repo>/core/resources/android/
  * wheel         -> <site-packages>/core/resources/android/   (package data)
  * frozen (PyInstaller) -> <_internal>/core/resources/android/

Keeping the APK inside the `core` package tree is what makes the wheel case
work: setuptools copies package-data verbatim, so the installed layout matches
the checkout layout and one candidate list covers everything.
"""

from __future__ import annotations

import os
import sys

COMPANION_APK_NAME = "bumpspoof-companion.apk"


def app_root() -> str:
    """
    The directory that holds bundled resources in this layout.

    Frozen builds unpack data next to the executable (`sys._MEIPASS` during
    bootstrap, the `_internal` folder afterwards); both are covered here.
    """
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass and os.path.isdir(meipass):
            return meipass
        return os.path.dirname(os.path.abspath(sys.executable))
    # core/resources.py -> core/ -> <root that contains core/>
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def companion_apk_path() -> str:
    """Canonical location of the bundled companion APK (may not exist yet)."""
    return os.path.join(app_root(), "core", "resources", "android",
                        COMPANION_APK_NAME)


def find_companion_apk() -> "str | None":
    """Path to a shipped companion APK, or None when this build has none."""
    path = companion_apk_path()
    return path if os.path.isfile(path) else None
