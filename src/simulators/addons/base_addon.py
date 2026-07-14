"""Base class for aircraft add-on navdata targets."""

from pathlib import Path
from typing import Callable, Optional

from ..base import SimulatorTarget
from ...core.airac_cycle import parse_cycle_from_cycle_info


class AircraftAddon(SimulatorTarget):
    """Base for aircraft add-ons that need separate navdata updates."""

    parent_sim: str = ""  # identifier of parent simulator

    def read_current_cycle(self) -> Optional[str]:
        navdata = self.get_navdata_path()
        if navdata is None:
            return None

        cycle_info = navdata / "cycle_info.txt"
        if cycle_info.exists():
            try:
                text = cycle_info.read_text(encoding="utf-8")
                return parse_cycle_from_cycle_info(text)
            except OSError:
                pass
        return None

    def apply_update(self, extracted_path: Path, progress_callback: Optional[Callable] = None,
                     backup_dir: Optional[Path] = None) -> bool:
        navdata = self.get_navdata_path()
        if navdata is None:
            return False

        return self._install_tree(extracted_path, navdata, progress_callback, backup_dir)
