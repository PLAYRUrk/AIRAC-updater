"""X-Plane 12 simulator target."""

from pathlib import Path
from typing import Optional

from .xplane11 import XPlane11


COMMON_PATHS_12 = [
    "C:/X-Plane 12",
    "D:/X-Plane 12",
    "E:/X-Plane 12",
    "C:/Games/X-Plane 12",
    "D:/Games/X-Plane 12",
]

STEAM_APP_ID_12 = "2014780"


class XPlane12(XPlane11):
    """X-Plane 12 — same navdata structure as XP11, different install paths."""

    name = "X-Plane 12"
    identifier = "xplane12"
    icon_name = "xp12"

    def detect_install_path(self) -> Optional[Path]:
        if self._custom_path:
            p = Path(self._custom_path)
            if p.exists() and (p / "X-Plane.exe").exists():
                self._install_path = p
                return p

        # Check Steam
        try:
            steam_path = self._find_steam_path()
            if steam_path:
                xp_path = self._find_in_steam_libraries(steam_path, STEAM_APP_ID_12, "X-Plane 12")
                if xp_path:
                    self._install_path = xp_path
                    return xp_path
        except (ImportError, OSError):
            pass

        for p in COMMON_PATHS_12:
            path = Path(p)
            if path.exists() and (path / "X-Plane.exe").exists():
                self._install_path = path
                return path

        return None
