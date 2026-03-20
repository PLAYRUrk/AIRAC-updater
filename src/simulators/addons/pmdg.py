"""PMDG aircraft navdata targets for MSFS."""

import os
from pathlib import Path
from typing import Optional

from .base_addon import AircraftAddon


class PMDG737(AircraftAddon):
    name = "PMDG 737"
    identifier = "pmdg737"
    icon_name = "pmdg"
    parent_sim = "msfs2020"

    def __init__(self, custom_path: str = None, community_path: Path = None):
        self._custom_path = custom_path
        self._community_path = community_path
        self._install_path: Optional[Path] = None

    def detect_install_path(self) -> Optional[Path]:
        if self._custom_path:
            p = Path(self._custom_path)
            if p.exists():
                self._install_path = p
                return p

        # Search community folder
        community = self._get_community_path()
        if community is None:
            return None

        for name in community.iterdir():
            if name.is_dir() and "pmdg" in name.name.lower() and "737" in name.name.lower():
                self._install_path = name
                return name

        return None

    def _get_community_path(self) -> Optional[Path]:
        if self._community_path:
            return self._community_path

        localappdata = os.environ.get("LOCALAPPDATA", "")
        # MS Store
        ms = Path(localappdata) / "Packages" / "Microsoft.FlightSimulator_8wekyb3d8bbwe" / "LocalCache"
        if ms.exists():
            for cfg_name in ["UserCfg.opt"]:
                cfg = ms / cfg_name
                if cfg.exists():
                    try:
                        with open(cfg, "r") as f:
                            for line in f:
                                if "InstalledPackagesPath" in line:
                                    parts = line.split('"')
                                    if len(parts) >= 2:
                                        return Path(parts[1]) / "Community"
                    except OSError:
                        pass

        # Steam
        appdata = os.environ.get("APPDATA", "")
        steam_cfg = Path(appdata) / "Microsoft Flight Simulator" / "UserCfg.opt"
        if steam_cfg.exists():
            try:
                with open(steam_cfg, "r") as f:
                    for line in f:
                        if "InstalledPackagesPath" in line:
                            parts = line.split('"')
                            if len(parts) >= 2:
                                return Path(parts[1]) / "Community"
            except OSError:
                pass

        return None

    def get_navdata_path(self) -> Optional[Path]:
        install = self._install_path or self.detect_install_path()
        if install is None:
            return None

        navdata = install / "Config" / "NavData"
        if navdata.exists():
            return navdata

        # Alternative path
        navdata = install / "NavData"
        if navdata.exists():
            return navdata

        return install / "Config" / "NavData"

    def get_expected_files(self) -> list[str]:
        return ["cycle_info.txt", "wpNavAPT.txt", "wpNavAID.txt", "wpNavFIX.txt"]


class PMDG777(PMDG737):
    name = "PMDG 777"
    identifier = "pmdg777"

    def detect_install_path(self) -> Optional[Path]:
        if self._custom_path:
            p = Path(self._custom_path)
            if p.exists():
                self._install_path = p
                return p

        community = self._get_community_path()
        if community is None:
            return None

        for name in community.iterdir():
            if name.is_dir() and "pmdg" in name.name.lower() and "777" in name.name.lower():
                self._install_path = name
                return name

        return None
