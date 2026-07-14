"""Abstract base class for simulator targets."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, Optional
import os
import shutil
from datetime import datetime


class SimulatorTarget(ABC):
    """Base class for all simulator/tool AIRAC update targets."""

    name: str = ""
    identifier: str = ""
    icon_name: str = ""

    @abstractmethod
    def detect_install_path(self) -> Optional[Path]:
        """Find the simulator installation directory."""

    @abstractmethod
    def get_navdata_path(self) -> Optional[Path]:
        """Return the path where navdata files reside."""

    @abstractmethod
    def read_current_cycle(self) -> Optional[str]:
        """Read the currently installed AIRAC cycle identifier."""

    @abstractmethod
    def get_expected_files(self) -> list[str]:
        """Return list of expected file patterns in an AIRAC package for this target."""

    @abstractmethod
    def apply_update(self, extracted_path: Path, progress_callback: Optional[Callable] = None,
                     backup_dir: Optional[Path] = None) -> bool:
        """Install the AIRAC data from the extracted package directory.

        If backup_dir is given, files that get replaced are moved there
        first (per-file rename — instant, no extra disk I/O).
        """

    def make_backup_path(self) -> Optional[Path]:
        """Return a timestamped path next to the navdata folder to collect
        backups of replaced files. The directory is not created here — it
        appears only if something actually gets replaced."""
        navdata_path = self.get_navdata_path()
        if navdata_path is None:
            return None
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return navdata_path.parent / f"{navdata_path.name}_backup_{timestamp}"

    def _install_tree(self, source_root: Path, dest_root: Path,
                      progress_callback: Optional[Callable] = None,
                      backup_dir: Optional[Path] = None) -> bool:
        """Install all files from source_root into dest_root.

        Only files present in the package are touched. A file about to be
        replaced is first renamed into backup_dir (metadata-only operation),
        so the total disk cost is a single write pass of the package —
        the same as extracting the archive by hand.
        """
        files = [f for f in source_root.rglob("*") if f.is_file()]
        total = len(files)
        done = 0

        dest_root.mkdir(parents=True, exist_ok=True)

        for item in files:
            rel = item.relative_to(source_root)
            dest = dest_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)

            if backup_dir is not None and dest.exists():
                bdest = backup_dir / rel
                bdest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.replace(dest, bdest)
                except OSError:
                    pass  # backup is best-effort; the file will be overwritten

            try:
                # Move when source and destination share a drive (instant),
                # otherwise fall back to a copy
                os.replace(item, dest)
            except OSError:
                shutil.copy2(item, dest)

            done += 1
            if progress_callback:
                progress_callback(done / total if total > 0 else 1.0)

        return True

    def is_detected(self) -> bool:
        """Check if this simulator is installed."""
        return self.detect_install_path() is not None
