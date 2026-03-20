"""Microsoft Flight Simulator target."""

import os
from pathlib import Path
from typing import Callable, Optional
import shutil
import json

from .base import SimulatorTarget
from ..core.airac_cycle import parse_cycle_from_cycle_info


class MSFS(SimulatorTarget):
    name = "MSFS 2020"
    identifier = "msfs2020"
    icon_name = "msfs"

    def __init__(self, custom_path: str = None):
        self._custom_path = custom_path
        self._install_path: Optional[Path] = None
        self._community_path: Optional[Path] = None

    def detect_install_path(self) -> Optional[Path]:
        if self._custom_path:
            p = Path(self._custom_path)
            if p.exists():
                self._install_path = p
                return p

        # Try MS Store version
        localappdata = os.environ.get("LOCALAPPDATA", "")
        ms_store = Path(localappdata) / "Packages" / "Microsoft.FlightSimulator_8wekyb3d8bbwe" / "LocalCache"
        if ms_store.exists():
            self._install_path = ms_store
            return ms_store

        # Try Steam version
        appdata = os.environ.get("APPDATA", "")
        steam_cfg = Path(appdata) / "Microsoft Flight Simulator"
        if steam_cfg.exists():
            self._install_path = steam_cfg
            return steam_cfg

        return None

    def _find_community_path(self) -> Optional[Path]:
        if self._community_path:
            return self._community_path

        install = self._install_path or self.detect_install_path()
        if install is None:
            return None

        # Try to read UserCfg.opt for InstalledPackagesPath
        for cfg_name in ["UserCfg.opt", "usercfg.opt"]:
            cfg_file = install / cfg_name
            if cfg_file.exists():
                try:
                    with open(cfg_file, "r", encoding="utf-8") as f:
                        for line in f:
                            if "InstalledPackagesPath" in line:
                                # Format: InstalledPackagesPath "C:\path\to\packages"
                                parts = line.split('"')
                                if len(parts) >= 2:
                                    pkg_path = Path(parts[1])
                                    community = pkg_path / "Community"
                                    if community.exists():
                                        self._community_path = community
                                        return community
                except OSError:
                    pass

        # Fallback: check common locations
        for base in [install, install.parent]:
            community = base / "Packages" / "Community"
            if community.exists():
                self._community_path = community
                return community

        return None

    def get_navdata_path(self) -> Optional[Path]:
        community = self._find_community_path()
        if community is None:
            return None

        # Look for navigraph navdata package
        for name in ["navigraph-navdata", "navigraph-navdata-base"]:
            navdata = community / name
            if navdata.exists():
                return navdata

        # Return community path if no navdata package found yet
        return community

    def read_current_cycle(self) -> Optional[str]:
        community = self._find_community_path()
        if community is None:
            return None

        for pkg_name in ["navigraph-navdata", "navigraph-navdata-base"]:
            pkg = community / pkg_name
            if not pkg.exists():
                continue

            # Check cycle_info.txt
            cycle_info = pkg / "cycle_info.txt"
            if cycle_info.exists():
                try:
                    text = cycle_info.read_text(encoding="utf-8")
                    cycle = parse_cycle_from_cycle_info(text)
                    if cycle:
                        return cycle
                except OSError:
                    pass

            # Check manifest.json for cycle info
            manifest = pkg / "manifest.json"
            if manifest.exists():
                try:
                    with open(manifest, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    # Some manifests store cycle in title or description
                    for field in ["title", "description", "package_version"]:
                        if field in data:
                            cycle = parse_cycle_from_cycle_info(str(data[field]))
                            if cycle:
                                return cycle
                except (OSError, json.JSONDecodeError):
                    pass

        return None

    def get_expected_files(self) -> list[str]:
        return ["manifest.json", "layout.json"]

    def apply_update(self, extracted_path: Path, progress_callback: Optional[Callable] = None) -> bool:
        community = self._find_community_path()
        if community is None:
            return False

        # Look for the navdata package directory in extracted files
        source = extracted_path
        # If the extracted path contains a navigraph folder, use it
        for name in ["navigraph-navdata", "navigraph-navdata-base"]:
            candidate = extracted_path / name
            if candidate.exists():
                source = candidate
                break

        dest = community / source.name if source != extracted_path else community / "navigraph-navdata"

        if dest.exists():
            shutil.rmtree(dest)

        files = list(source.rglob("*"))
        total = len([f for f in files if f.is_file()])
        done = 0

        dest.mkdir(parents=True, exist_ok=True)

        for item in files:
            if item.is_file():
                rel = item.relative_to(source)
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)
                done += 1
                if progress_callback:
                    progress_callback(done / total if total > 0 else 1.0)

        return True
