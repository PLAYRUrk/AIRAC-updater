"""X-Plane 11 simulator target."""

import os
from pathlib import Path
from typing import Callable, Optional
import shutil

from .base import SimulatorTarget
from ..core.airac_cycle import parse_cycle_from_header


COMMON_PATHS = [
    "C:/X-Plane 11",
    "D:/X-Plane 11",
    "E:/X-Plane 11",
    "C:/Games/X-Plane 11",
    "D:/Games/X-Plane 11",
]

STEAM_APP_ID = "269950"

NAVDATA_FILES = [
    "earth_fix.dat",
    "earth_nav.dat",
    "earth_awy.dat",
    "earth_hold.dat",
    "earth_mora.dat",
]


class XPlane11(SimulatorTarget):
    name = "X-Plane 11"
    identifier = "xplane11"
    icon_name = "xp11"

    def __init__(self, custom_path: str = None):
        self._custom_path = custom_path
        self._install_path: Optional[Path] = None

    def detect_install_path(self) -> Optional[Path]:
        if self._custom_path:
            p = Path(self._custom_path)
            if p.exists() and (p / "X-Plane.exe").exists():
                self._install_path = p
                return p

        # Check Steam via registry
        try:
            import winreg
            steam_path = self._find_steam_path()
            if steam_path:
                xp_path = self._find_in_steam_libraries(steam_path, STEAM_APP_ID, "X-Plane 11")
                if xp_path:
                    self._install_path = xp_path
                    return xp_path
        except (ImportError, OSError):
            pass

        # Check common paths
        for p in COMMON_PATHS:
            path = Path(p)
            if path.exists() and (path / "X-Plane.exe").exists():
                self._install_path = path
                return path

        return None

    def get_navdata_path(self) -> Optional[Path]:
        install = self._install_path or self.detect_install_path()
        if install is None:
            return None
        custom_data = install / "Custom Data"
        if custom_data.exists():
            return custom_data
        # Fallback to default navdata
        default_data = install / "Resources" / "default data"
        if default_data.exists():
            return default_data
        return custom_data  # Return even if doesn't exist yet

    def read_current_cycle(self) -> Optional[str]:
        navdata = self.get_navdata_path()
        if navdata is None:
            return None

        for fname in NAVDATA_FILES:
            fpath = navdata / fname
            if fpath.exists():
                try:
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        # Read first 5 lines for header
                        header = ""
                        for i, line in enumerate(f):
                            if i >= 5:
                                break
                            header += line
                    cycle = parse_cycle_from_header(header)
                    if cycle:
                        return cycle
                except OSError:
                    continue
        return None

    def get_expected_files(self) -> list[str]:
        return NAVDATA_FILES

    def apply_update(self, extracted_path: Path, progress_callback: Optional[Callable] = None) -> bool:
        navdata = self.get_navdata_path()
        if navdata is None:
            return False

        navdata.mkdir(parents=True, exist_ok=True)

        files = list(extracted_path.rglob("*"))
        total = len([f for f in files if f.is_file()])
        done = 0

        for item in files:
            if item.is_file():
                rel = item.relative_to(extracted_path)
                dest = navdata / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dest)
                done += 1
                if progress_callback:
                    progress_callback(done / total if total > 0 else 1.0)

        return True

    @staticmethod
    def _find_steam_path() -> Optional[Path]:
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SOFTWARE\WOW6432Node\Valve\Steam")
            val, _ = winreg.QueryValueEx(key, "InstallPath")
            winreg.CloseKey(key)
            return Path(val)
        except (ImportError, OSError):
            return None

    @staticmethod
    def _find_in_steam_libraries(steam_path: Path, app_id: str, folder_name: str) -> Optional[Path]:
        # Check main steamapps
        common = steam_path / "steamapps" / "common" / folder_name
        if common.exists():
            return common

        # Check library folders
        vdf = steam_path / "steamapps" / "libraryfolders.vdf"
        if vdf.exists():
            try:
                with open(vdf, "r", encoding="utf-8") as f:
                    content = f.read()
                import re
                paths = re.findall(r'"path"\s+"([^"]+)"', content)
                for lib_path in paths:
                    candidate = Path(lib_path) / "steamapps" / "common" / folder_name
                    if candidate.exists():
                        return candidate
            except OSError:
                pass
        return None
