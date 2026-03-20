"""Little NavMap navigation database target."""

import logging
import os
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Optional
import shutil

from .base import SimulatorTarget
from ..core.airac_cycle import parse_cycle_from_cycle_info

logger = logging.getLogger(__name__)


class LittleNavMap(SimulatorTarget):
    name = "Little NavMap"
    identifier = "littlenavmap"
    icon_name = "lnm"

    def __init__(self, custom_path: str = None):
        self._custom_path = custom_path
        self._install_path: Optional[Path] = None

    def detect_install_path(self) -> Optional[Path]:
        if self._custom_path:
            p = Path(self._custom_path)
            if p.exists():
                self._install_path = p
                return p

        appdata = os.environ.get("APPDATA", "")
        lnm_db = Path(appdata) / "ABarthel" / "little_navmap_db"
        if lnm_db.exists():
            self._install_path = lnm_db
            return lnm_db

        return None

    def get_navdata_path(self) -> Optional[Path]:
        install = self._install_path or self.detect_install_path()
        if install is None:
            return None
        return install

    def read_current_cycle(self) -> Optional[str]:
        navdata = self.get_navdata_path()
        if navdata is None:
            return None

        for db_name in ["little_navmap_navigraph.sqlite", "little_navmap_nav.sqlite"]:
            db_path = navdata / db_name
            if db_path.exists():
                try:
                    conn = sqlite3.connect(str(db_path))
                    cursor = conn.cursor()
                    # Try metadata table
                    for query in [
                        "SELECT value FROM metadata WHERE key='cycle' OR key='airac_cycle' LIMIT 1",
                        "SELECT value FROM metadata WHERE key LIKE '%cycle%' LIMIT 1",
                    ]:
                        try:
                            cursor.execute(query)
                            row = cursor.fetchone()
                            if row:
                                val = str(row[0])
                                conn.close()
                                cycle = parse_cycle_from_cycle_info(val)
                                return cycle if cycle else val
                        except sqlite3.OperationalError:
                            pass
                    conn.close()
                except (sqlite3.Error, OSError):
                    pass

        # Check for cycle_info.txt
        cycle_info = navdata / "cycle_info.txt"
        if cycle_info.exists():
            try:
                text = cycle_info.read_text(encoding="utf-8")
                return parse_cycle_from_cycle_info(text)
            except OSError:
                pass

        return None

    def get_expected_files(self) -> list[str]:
        return [".sqlite", ".exe"]

    def apply_update(self, extracted_path: Path, progress_callback: Optional[Callable] = None) -> bool:
        navdata = self.get_navdata_path()
        if navdata is None:
            return False

        navdata.mkdir(parents=True, exist_ok=True)

        if progress_callback:
            progress_callback(0.1)

        # Strategy 1: Look for .sqlite files directly
        sqlite_files = list(extracted_path.rglob("*.sqlite"))
        if sqlite_files:
            return self._install_sqlite(sqlite_files, navdata, progress_callback)

        # Strategy 2: Look for Inno Setup .exe installer — run in silent mode
        exe_files = list(extracted_path.rglob("*.exe"))
        for exe in exe_files:
            if self._try_inno_silent_install(exe, navdata, progress_callback):
                return True

        # Strategy 3: Copy all files as-is (fallback)
        all_files = [f for f in extracted_path.rglob("*") if f.is_file()]
        if all_files:
            return self._copy_all_files(all_files, extracted_path, navdata, progress_callback)

        return False

    def _install_sqlite(self, sqlite_files, navdata, progress_callback):
        """Install .sqlite database files directly."""
        total = len(sqlite_files)
        for i, src in enumerate(sqlite_files):
            dest = navdata / src.name
            if "navigraph" not in src.name.lower() and "navmap" not in src.name.lower():
                dest = navdata / "little_navmap_navigraph.sqlite"
            shutil.copy2(src, dest)
            if progress_callback:
                progress_callback((i + 1) / total)
        return True

    def _try_inno_silent_install(self, exe_path: Path, navdata: Path,
                                 progress_callback: Optional[Callable]) -> bool:
        """Run Inno Setup installer in silent mode to extract navdata."""
        # Verify it's actually an Inno Setup installer
        try:
            with open(exe_path, "rb") as f:
                data = f.read(1024 * 1024)  # read first 1MB
                if b"Inno Setup" not in data and b"InnoSetup" not in data:
                    return False
        except OSError:
            return False

        if progress_callback:
            progress_callback(0.2)

        # Create temp directory for extraction
        temp_extract = Path(tempfile.mkdtemp(prefix="lnm_inno_"))

        try:
            # Run installer in very silent mode with custom output directory
            # /VERYSILENT = no UI at all
            # /SUPPRESSMSGBOXES = suppress all message boxes
            # /DIR= = installation directory
            # /NOICONS = don't create shortcuts
            # /NORESTART = don't restart
            cmd = [
                str(exe_path),
                "/VERYSILENT",
                "/SUPPRESSMSGBOXES",
                f"/DIR={temp_extract}",
                "/NOICONS",
                "/NORESTART",
                "/CURRENTUSER",
            ]

            logger.info(f"Running Inno Setup: {' '.join(cmd)}")

            if progress_callback:
                progress_callback(0.3)

            result = subprocess.run(
                cmd, capture_output=True, timeout=120,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0,
            )

            if progress_callback:
                progress_callback(0.7)

            if result.returncode != 0:
                logger.warning(f"Inno Setup exited with code {result.returncode}")
                # Still try to check if files were extracted

            # Find .sqlite files in the temp extraction
            sqlite_files = list(temp_extract.rglob("*.sqlite"))
            if sqlite_files:
                return self._install_sqlite(sqlite_files, navdata, progress_callback)

            # Maybe installer put them directly in navdata (if it auto-detected the path)
            # Check navdata dir for freshly modified files
            logger.info(f"Extracted files: {list(temp_extract.rglob('*'))[:20]}")

            # Copy ALL files that could be relevant
            all_files = list(temp_extract.rglob("*"))
            relevant = [f for f in all_files
                        if f.is_file() and f.suffix.lower() in (".sqlite", ".db", ".dat")]
            if relevant:
                for src in relevant:
                    dest = navdata / src.name
                    shutil.copy2(src, dest)
                if progress_callback:
                    progress_callback(1.0)
                return True

        except subprocess.TimeoutExpired:
            logger.error("Inno Setup installer timed out")
        except OSError as e:
            logger.error(f"Failed to run installer: {e}")
        finally:
            shutil.rmtree(temp_extract, ignore_errors=True)

        return False

    def _copy_all_files(self, files, extracted_path, navdata, progress_callback):
        """Fallback: copy all files to navdata directory."""
        total = len(files)
        for i, src in enumerate(files):
            rel = src.relative_to(extracted_path)
            dest = navdata / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            if progress_callback:
                progress_callback((i + 1) / total)
        return True
