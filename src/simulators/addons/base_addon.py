"""Base class for aircraft add-on navdata targets."""

from pathlib import Path
from typing import Callable, Optional
import shutil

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
