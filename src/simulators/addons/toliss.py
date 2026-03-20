"""ToLiss aircraft navdata targets for X-Plane."""

from pathlib import Path
from typing import Optional

from .base_addon import AircraftAddon


class ToLissA320(AircraftAddon):
    name = "ToLiss A320"
    identifier = "toliss_a320"
    icon_name = "toliss"
    parent_sim = "xplane12"

    def __init__(self, custom_path: str = None, xplane_path: Path = None):
        self._custom_path = custom_path
        self._xplane_path = xplane_path
        self._install_path: Optional[Path] = None

    def detect_install_path(self) -> Optional[Path]:
        if self._custom_path:
            p = Path(self._custom_path)
            if p.exists():
                self._install_path = p
                return p

        if self._xplane_path is None:
            return None

        aircraft_dir = self._xplane_path / "Aircraft"
        if not aircraft_dir.exists():
            return None

        # Search for ToLiss A320 in aircraft folders
        for folder in aircraft_dir.rglob("*"):
            if folder.is_dir() and "toliss" in folder.name.lower() and "320" in folder.name.lower():
                self._install_path = folder
                return folder

        return None

    def get_navdata_path(self) -> Optional[Path]:
        install = self._install_path or self.detect_install_path()
        if install is None:
            return None

        # ToLiss uses Custom Data in aircraft folder
        navdata = install / "Custom Data"
        return navdata

    def get_expected_files(self) -> list[str]:
        return ["earth_fix.dat", "earth_nav.dat"]


class ToLissA321(ToLissA320):
    name = "ToLiss A321"
    identifier = "toliss_a321"

    def detect_install_path(self) -> Optional[Path]:
        if self._custom_path:
            p = Path(self._custom_path)
            if p.exists():
                self._install_path = p
                return p

        if self._xplane_path is None:
            return None

        aircraft_dir = self._xplane_path / "Aircraft"
        if not aircraft_dir.exists():
            return None

        for folder in aircraft_dir.rglob("*"):
            if folder.is_dir() and "toliss" in folder.name.lower() and "321" in folder.name.lower():
                self._install_path = folder
                return folder

        return None
