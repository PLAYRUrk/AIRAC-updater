"""Abstract base class for simulator targets."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, Optional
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
    def apply_update(self, extracted_path: Path, progress_callback: Optional[Callable] = None) -> bool:
        """Install the AIRAC data from the extracted package directory."""

    def backup_current(self) -> Optional[Path]:
        """Backup current navdata before updating. Returns backup path."""
        navdata_path = self.get_navdata_path()
        if navdata_path is None or not navdata_path.exists():
            return None

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = navdata_path.parent / f"{navdata_path.name}_backup_{timestamp}"
        shutil.copytree(navdata_path, backup_path)
        return backup_path

    def is_detected(self) -> bool:
        """Check if this simulator is installed."""
        return self.detect_install_path() is not None
