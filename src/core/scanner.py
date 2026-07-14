"""Simulator detection and scanning."""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from ..core.airac_cycle import cycle_from_date, is_cycle_expired, is_cycle_current
from ..core.config import load_config, get_custom_path
from ..simulators.base import SimulatorTarget
from ..simulators.xplane11 import XPlane11
from ..simulators.xplane12 import XPlane12
from ..simulators.msfs import MSFS
from ..simulators.little_navmap import LittleNavMap
from ..simulators.addons.pmdg import PMDG737, PMDG777
from ..simulators.addons.toliss import ToLissA320, ToLissA321
from ..simulators.addons.ixeg import IXEG737


@dataclass
class DetectedTarget:
    target: SimulatorTarget
    install_path: Optional[Path]
    navdata_path: Optional[Path]
    current_cycle: Optional[str]
    status: str  # "current", "outdated", "unknown", "not_found"


def get_status(cycle: Optional[str]) -> str:
    if cycle is None:
        return "unknown"
    if is_cycle_current(cycle):
        return "current"
    if is_cycle_expired(cycle):
        return "outdated"
    return "current"


def scan_all(config: dict = None) -> List[DetectedTarget]:
    """Detect all installed simulators and their AIRAC status."""
    if config is None:
        config = load_config()

    results: List[DetectedTarget] = []

    # Create all target instances with custom paths from config
    targets: List[SimulatorTarget] = [
        XPlane11(custom_path=get_custom_path(config, "xplane11")),
        XPlane12(custom_path=get_custom_path(config, "xplane12")),
        MSFS(custom_path=get_custom_path(config, "msfs2020")),
        LittleNavMap(custom_path=get_custom_path(config, "littlenavmap")),
    ]

    # Scan main simulators first
    xp11_path = None
    xp12_path = None
    msfs_community = None

    for target in targets:
        install_path = target.detect_install_path()
        if install_path is None:
            results.append(DetectedTarget(
                target=target,
                install_path=None,
                navdata_path=None,
                current_cycle=None,
                status="not_found",
            ))
            continue

        # Track paths for add-on scanning
        if target.identifier == "xplane11":
            xp11_path = install_path
        elif target.identifier == "xplane12":
            xp12_path = install_path

        navdata_path = target.get_navdata_path()
        cycle = target.read_current_cycle()
        status = get_status(cycle)

        results.append(DetectedTarget(
            target=target,
            install_path=install_path,
            navdata_path=navdata_path,
            current_cycle=cycle,
            status=status,
        ))

    # Scan add-ons
    addons: List[SimulatorTarget] = []

    # PMDG add-ons (MSFS)
    addons.append(PMDG737(custom_path=get_custom_path(config, "pmdg737")))
    addons.append(PMDG777(custom_path=get_custom_path(config, "pmdg777")))

    # ToLiss add-ons (X-Plane)
    xp_path = xp12_path or xp11_path
    if xp_path:
        addons.append(ToLissA320(
            custom_path=get_custom_path(config, "toliss_a320"),
            xplane_path=xp_path
        ))
        addons.append(ToLissA321(
            custom_path=get_custom_path(config, "toliss_a321"),
            xplane_path=xp_path
        ))

    # IXEG 737-300 (X-Plane 11)
    ixeg_xp = xp11_path or xp12_path
    if ixeg_xp or get_custom_path(config, "ixeg_737"):
        addons.append(IXEG737(
            custom_path=get_custom_path(config, "ixeg_737"),
            xplane_path=ixeg_xp
        ))

    for addon in addons:
        install_path = addon.detect_install_path()
        if install_path is None:
            continue  # Don't show add-ons that aren't installed

        navdata_path = addon.get_navdata_path()
        cycle = addon.read_current_cycle()
        status = get_status(cycle)

        results.append(DetectedTarget(
            target=addon,
            install_path=install_path,
            navdata_path=navdata_path,
            current_cycle=cycle,
            status=status,
        ))

    return results
