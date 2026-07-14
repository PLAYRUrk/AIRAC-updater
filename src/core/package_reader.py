"""AIRAC package reading and validation."""

import zipfile
import tempfile
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .airac_cycle import parse_cycle_from_header, parse_cycle_from_cycle_info


@dataclass
class PackageInfo:
    path: Path
    cycle: Optional[str]
    package_type: str  # "xplane", "msfs", "pmdg", "littlenavmap", "unknown"
    description: str
    files: List[str]
    extracted_path: Optional[Path] = None


def detect_package_type(file_list: List[str]) -> str:
    """Determine the AIRAC package type from its file list."""
    names_lower = [f.lower() for f in file_list]

    # Check for X-Plane format
    xplane_markers = ["earth_fix.dat", "earth_nav.dat", "earth_awy.dat"]
    if any(any(m in f for m in xplane_markers) for f in names_lower):
        return "xplane"

    # Check for MSFS format
    if any("manifest.json" in f for f in names_lower) and any("layout.json" in f for f in names_lower):
        return "msfs"

    # Check for IXEG format (fmc_data with wpnav files + sidstar XMLs) —
    # must be checked before PMDG, the wpnav file names overlap
    if any("sidstar" in f for f in names_lower) or any("fmc_data" in f for f in names_lower):
        return "ixeg"

    # Check for PMDG format
    pmdg_markers = ["wpnavapt.txt", "wpnavaid.txt", "wpnavfix.txt"]
    if any(any(m in f for m in pmdg_markers) for f in names_lower):
        return "pmdg"

    # Check for GNS430 / Level-D format
    gns430_markers = ["waypoints.txt", "navaids.txt", "ats.txt"]
    if sum(any(f.endswith(m) for f in names_lower) for m in gns430_markers) >= 2:
        return "gns430"

    # Check for FAA CIFP (ARINC-424)
    if any("faacifp" in f for f in names_lower):
        return "cifp"

    # Check for Little NavMap sqlite format
    if any(f.endswith(".sqlite") for f in names_lower):
        return "littlenavmap"

    return "unknown"


def extract_cycle_from_package(extracted_path: Path, package_type: str) -> Optional[str]:
    """Try to read the AIRAC cycle from extracted package files."""
    # Check for cycle_info.txt
    for f in extracted_path.rglob("cycle_info.txt"):
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
            cycle = parse_cycle_from_cycle_info(text)
            if cycle:
                return cycle
        except OSError:
            pass

    if package_type == "xplane":
        for dat_name in ["earth_fix.dat", "earth_nav.dat", "earth_awy.dat"]:
            for f in extracted_path.rglob(dat_name):
                try:
                    with open(f, "r", encoding="utf-8", errors="ignore") as fh:
                        header = ""
                        for i, line in enumerate(fh):
                            if i >= 5:
                                break
                            header += line
                    cycle = parse_cycle_from_header(header)
                    if cycle:
                        return cycle
                except OSError:
                    pass

    return None


TYPE_DESCRIPTIONS = {
    "xplane": "X-Plane навигационные данные",
    "msfs": "MSFS Community пакет",
    "pmdg": "PMDG навигационные данные",
    "littlenavmap": "Little NavMap база данных",
    "ixeg": "IXEG 737 навигационные данные",
    "gns430": "GNS430 навигационные данные",
    "cifp": "FAA CIFP (ARINC-424) для X-Plane",
    "unknown": "Неизвестный формат",
}

COMPATIBLE_TARGETS = {
    "xplane": ["xplane11", "xplane12", "toliss_a320", "toliss_a321"],
    "msfs": ["msfs2020"],
    "pmdg": ["pmdg737", "pmdg777"],
    "littlenavmap": ["littlenavmap"],
    "ixeg": ["ixeg_737"],
    "gns430": [],
    "cifp": ["xplane11", "xplane12"],
    "unknown": [],
}


def read_package(zip_path: str) -> Optional[PackageInfo]:
    """Read and analyze an AIRAC package zip file."""
    path = Path(zip_path)
    if not path.exists() or not zipfile.is_zipfile(str(path)):
        return None

    try:
        with zipfile.ZipFile(str(path), "r") as zf:
            file_list = zf.namelist()
    except zipfile.BadZipFile:
        return None

    package_type = detect_package_type(file_list)

    # Extract to temp directory
    temp_dir = Path(tempfile.mkdtemp(prefix="airac_"))
    try:
        with zipfile.ZipFile(str(path), "r") as zf:
            zf.extractall(str(temp_dir))
    except (zipfile.BadZipFile, OSError):
        shutil.rmtree(temp_dir, ignore_errors=True)
        return None

    cycle = extract_cycle_from_package(temp_dir, package_type)
    description = TYPE_DESCRIPTIONS.get(package_type, "Неизвестный формат")
    if cycle:
        description += f" — AIRAC {cycle}"

    return PackageInfo(
        path=path,
        cycle=cycle,
        package_type=package_type,
        description=description,
        files=file_list,
        extracted_path=temp_dir,
    )


def get_compatible_targets(package_type: str) -> List[str]:
    """Return list of target identifiers compatible with a package type."""
    return COMPATIBLE_TARGETS.get(package_type, [])


def cleanup_package(info: PackageInfo) -> None:
    """Remove the extracted temporary files."""
    if info.extracted_path and info.extracted_path.exists():
        shutil.rmtree(info.extracted_path, ignore_errors=True)
