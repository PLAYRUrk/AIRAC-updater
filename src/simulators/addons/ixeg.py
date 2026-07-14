"""IXEG 737-300 (X-Plane) navdata target.

The IXEG 737 Classic keeps its FMS navdata inside the aircraft folder:
`<aircraft>/fmc_data/navdata` (wpnavaid.txt, wpnavapt.txt, wpnavfix.txt,
wpnavrte.txt, cycle_info.txt) plus `<aircraft>/fmc_data/sidstar` with
per-airport XML procedures. AIRAC packages for it ship the same
`fmc_data/...` layout.
"""

from pathlib import Path
from typing import Callable, Optional
import shutil

from .base_addon import AircraftAddon
from ...core.airac_cycle import parse_cycle_from_cycle_info


class IXEG737(AircraftAddon):
    name = "IXEG 737-300"
    identifier = "ixeg_737"
    icon_name = "ixeg"
    parent_sim = "xplane11"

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

        for folder in aircraft_dir.rglob("*"):
            if folder.is_dir() and "ixeg" in folder.name.lower():
                self._install_path = folder
                return folder

        return None

    def get_navdata_path(self) -> Optional[Path]:
        install = self._install_path or self.detect_install_path()
        if install is None:
            return None
        return install / "fmc_data"

    def read_current_cycle(self) -> Optional[str]:
        fmc_data = self.get_navdata_path()
        if fmc_data is None:
            return None

        cycle_info = fmc_data / "navdata" / "cycle_info.txt"
        if cycle_info.exists():
            try:
                text = cycle_info.read_text(encoding="utf-8", errors="ignore")
                return parse_cycle_from_cycle_info(text)
            except OSError:
                pass
        return None

    def get_expected_files(self) -> list[str]:
        return ["wpnavaid.txt", "wpnavapt.txt", "wpnavfix.txt", "wpnavrte.txt"]

    def apply_update(self, extracted_path: Path, progress_callback: Optional[Callable] = None) -> bool:
        fmc_data = self.get_navdata_path()
        if fmc_data is None:
            return False

        source_root = self._find_fmc_data_root(extracted_path)
        if source_root is None:
            return False

        fmc_data.mkdir(parents=True, exist_ok=True)

        files = [f for f in source_root.rglob("*") if f.is_file()]
        total = len(files)
        done = 0

        for item in files:
            rel = item.relative_to(source_root)
            dest = fmc_data / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)
            done += 1
            if progress_callback:
                progress_callback(done / total if total > 0 else 1.0)

        return True

    @staticmethod
    def _find_fmc_data_root(extracted_path: Path) -> Optional[Path]:
        """Locate the fmc_data content inside an extracted package.

        Accepts `fmc_data/...` at any depth, or a package whose root
        already holds the `navdata`/`sidstar` folders.
        """
        if (extracted_path / "fmc_data").is_dir():
            return extracted_path / "fmc_data"

        if (extracted_path / "navdata").is_dir() or (extracted_path / "sidstar").is_dir():
            return extracted_path

        for folder in extracted_path.rglob("fmc_data"):
            if folder.is_dir():
                return folder

        return None
