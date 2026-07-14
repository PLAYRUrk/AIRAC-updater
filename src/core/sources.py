"""Unified AIRAC source manager — aggregates all available sources."""

import json
import logging
import re
import tempfile
import urllib.request
import urllib.error
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from .airac_cycle import parse_cycle_from_header, cycle_from_date, cycle_effective_date

logger = logging.getLogger(__name__)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"


def _http_get(url: str, timeout: int = 20, retries: int = 2) -> Optional[str]:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except (urllib.error.URLError, OSError) as e:
            logger.debug(f"GET failed {url} (attempt {attempt + 1}/{retries}): {e}")
    return None


def _http_get_json(url: str, timeout: int = 20) -> Optional[dict]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AIRAC-Updater/2.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
        logger.debug(f"API failed {url}: {e}")
        return None


def _download_file(url: str, dest: Path, progress_cb: Optional[Callable] = None) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=180) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            downloaded = 0
            with open(dest, "wb") as f:
                while True:
                    chunk = resp.read(16384)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb:
                        progress_cb(downloaded / total if total > 0 else min(downloaded / (50*1024*1024), 0.95))
        return True
    except (urllib.error.URLError, OSError) as e:
        logger.error(f"Download failed: {e}")
        return False


# ─── Data classes ───

@dataclass
class SourceFile:
    """A single downloadable file within a source."""
    name: str
    size: int
    download_url: str
    target_id: str
    cycle: Optional[str] = None


@dataclass
class AiracSource:
    """An AIRAC data source with available files."""
    id: str
    name: str
    description: str
    cycle: Optional[str]
    files: List[SourceFile] = field(default_factory=list)
    url: str = ""
    available: bool = True


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SOURCE 1: VK SiMods + Yandex Disk (primary)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

VK_GROUP_ID = "230706129"
YADISK_API = "https://cloud-api.yandex.net/v1/disk/public/resources"
YADISK_DL_API = "https://cloud-api.yandex.net/v1/disk/public/resources/download"

# filename prefix -> target id
_VK_FILE_MAP = {
    "xplane11_native": "xplane11",
    "xplane12_native": "xplane12",
    "msfs2020": "msfs2020",
    "msfs2024": "msfs2024",
    "lnm": "littlenavmap",
    "pmdg_777": "pmdg777",
    "pmdg": "pmdg737",
    "fenix_a320": "fenix_a320",
    "inibuilds_a350": "inibuilds_a350",
    "ffa320u_native": "ffa320",
    "ffb777v2_native": "ffb777",
    "navdata_native": "navdata_xplane",
}


def _vk_map_filename(name: str) -> str:
    base = re.sub(r"_\d{4}\.zip$", "", name.lower())
    for prefix, tid in sorted(_VK_FILE_MAP.items(), key=lambda x: -len(x[0])):
        if base == prefix or base.startswith(prefix):
            return tid
    return base


def check_vk_simods() -> Optional[AiracSource]:
    """Check VK SiMods for AIRAC data."""
    html = _http_get(f"https://vk.com/wall-{VK_GROUP_ID}")
    if not html:
        return None

    post_ids = sorted(set(int(p) for p in re.findall(rf"wall-{VK_GROUP_ID}_(\d+)", html)), reverse=True)

    yd_url = None
    cycle = None
    post_id = None

    for pid in post_ids[:15]:
        page = _http_get(f"https://vk.com/wall-{VK_GROUP_ID}_{pid}")
        if not page:
            continue
        desc = re.search(r'og:description.*?content="(.*?)"', page)
        if not desc or "AIRAC" not in desc.group(1).upper():
            continue
        cm = re.search(r"AIRAC\s*(\d{4})", desc.group(1), re.IGNORECASE)
        yd = re.findall(r"disk\.yandex\.\w+/d/([A-Za-z0-9_-]+)", page)
        if cm and yd:
            cycle = cm.group(1)
            yd_url = f"https://disk.yandex.ru/d/{yd[0]}"
            post_id = pid
            break

    if not yd_url:
        return None

    # List files via Yandex Disk API
    encoded = urllib.request.quote(yd_url, safe="")
    data = _http_get_json(f"{YADISK_API}?public_key={encoded}&limit=200")
    if not data:
        return AiracSource(id="vk_simods", name="SiMods VK", description="Не удалось получить список файлов",
                           cycle=cycle, url=yd_url, available=False)

    files = []
    for item in data.get("_embedded", {}).get("items", []):
        if item.get("type") != "file" or not item["name"].endswith(".zip"):
            continue
        cm = re.search(r"_(\d{4})\.zip$", item["name"])
        files.append(SourceFile(
            name=item["name"],
            size=item.get("size", 0),
            download_url=item.get("file", ""),
            target_id=_vk_map_filename(item["name"]),
            cycle=cm.group(1) if cm else cycle,
        ))

    # Determine actual cycle from filenames on disk (may be newer than VK post text)
    disk_cycles = [f.cycle for f in files if f.cycle]
    actual_cycle = max(disk_cycles) if disk_cycles else cycle

    return AiracSource(
        id="vk_simods", name="SiMods VK + Yandex Disk",
        description=f"AIRAC {actual_cycle} — {len(files)} файлов (пост #{post_id})",
        cycle=actual_cycle, files=files, url=yd_url,
    )


def download_vk_file(yadisk_url: str, file_name: str,
                     progress_cb: Optional[Callable] = None) -> Optional[Path]:
    """Download a file from Yandex Disk and extract it."""
    encoded = urllib.request.quote(yadisk_url, safe="")
    path_enc = urllib.request.quote(file_name, safe="")
    data = _http_get_json(f"{YADISK_DL_API}?public_key={encoded}&path=/{path_enc}")
    if not data or "href" not in data:
        return None

    tmp = Path(tempfile.mkdtemp(prefix="airac_"))
    zip_path = tmp / file_name

    if not _download_file(data["href"], zip_path, progress_cb):
        return None

    extract_dir = tmp / "extracted"
    extract_dir.mkdir()

    try:
        with zipfile.ZipFile(str(zip_path), "r") as zf:
            zf.extractall(str(extract_dir))
    except (zipfile.BadZipFile, OSError) as e:
        logger.error(f"Extract failed: {e}")
        return None

    try:
        zip_path.unlink()
    except OSError:
        pass
    return extract_dir


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SOURCE 2: aero.sors.fr (FSX/P3D navaids)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

AEROSORS_BASE = "https://www.aero.sors.fr"
AEROSORS_FILES = [
    ("World_FSXP3D_Package.zip", "fsx_p3d_navaids", "FSX/P3D World Navaids"),
    ("P3DV5V6_Enroute_NavData_Package.zip", "p3dv5v6_enroute", "P3Dv5/v6 En-route"),
]


def check_aerosors() -> Optional[AiracSource]:
    """Check aero.sors.fr for FSX/P3D navaids."""
    html = _http_get(f"{AEROSORS_BASE}/navaids3.html")
    if not html:
        return None

    # Extract cycle from page
    cm = re.search(r"AIRAC.*?(\d{4})", html)
    cycle = cm.group(1) if cm else None

    files = []
    for fname, tid, desc in AEROSORS_FILES:
        url = f"{AEROSORS_BASE}/hfiles/{fname}"
        files.append(SourceFile(
            name=fname, size=0,
            download_url=url, target_id=tid, cycle=cycle,
        ))

    # Also check fixes page
    fixes_html = _http_get(f"{AEROSORS_BASE}/navint.html")
    if fixes_html:
        cm2 = re.search(r"AIRAC.*?(\d{4})", fixes_html)
        for fix_name in ["WorldINT.zip", "WorldINT_T.zip"]:
            files.append(SourceFile(
                name=fix_name, size=0,
                download_url=f"{AEROSORS_BASE}/hfiles/{fix_name}",
                target_id="fsx_p3d_fixes",
                cycle=cm2.group(1) if cm2 else cycle,
            ))

    return AiracSource(
        id="aerosors", name="AeroSors.fr",
        description=f"FSX/P3D навигационные данные (AIRAC {cycle})" if cycle else "FSX/P3D навигационные данные",
        cycle=cycle, files=files, url=AEROSORS_BASE,
    )


def download_aerosors_file(file: SourceFile,
                           progress_cb: Optional[Callable] = None) -> Optional[Path]:
    """Download from aero.sors.fr."""
    tmp = Path(tempfile.mkdtemp(prefix="airac_as_"))
    zip_path = tmp / file.name

    if not _download_file(file.download_url, zip_path, progress_cb):
        return None

    if zipfile.is_zipfile(str(zip_path)):
        extract_dir = tmp / "extracted"
        extract_dir.mkdir()
        try:
            with zipfile.ZipFile(str(zip_path), "r") as zf:
                zf.extractall(str(extract_dir))
            zip_path.unlink(missing_ok=True)
            return extract_dir
        except (zipfile.BadZipFile, OSError):
            pass

    return tmp


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SOURCE 3: GitHub open-source navdata
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

GH_RAW = "https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
GH_ARCHIVE = "https://github.com/{owner}/{repo}/archive/refs/heads/{branch}.zip"

GH_REPOS = [
    {"owner": "mcantsin", "repo": "x-plane-navdata", "branch": "master"},
]


def check_github() -> Optional[AiracSource]:
    """Check GitHub for open-source X-Plane navdata."""
    for repo in GH_REPOS:
        cycle = None
        for fname in ["earth_nav.dat", "earth_fix.dat"]:
            url = GH_RAW.format(**repo, path=fname)
            header = _http_get(url)
            if header:
                cycle = parse_cycle_from_header(header[:500])
                if cycle:
                    break

        archive = GH_ARCHIVE.format(**repo)
        files = [SourceFile(
            name=f"{repo['repo']}.zip", size=0,
            download_url=archive, target_id="xplane_opensource",
            cycle=cycle,
        )]

        return AiracSource(
            id="github_opensource",
            name="GitHub Open-Source",
            description=f"X-Plane navdata ({repo['owner']}/{repo['repo']})" +
                        (f" — цикл {cycle}" if cycle else " — цикл неизвестен"),
            cycle=cycle, files=files, url=archive,
        )

    return None


def download_github_file(file: SourceFile,
                         progress_cb: Optional[Callable] = None) -> Optional[Path]:
    """Download from GitHub."""
    tmp = Path(tempfile.mkdtemp(prefix="airac_gh_"))
    zip_path = tmp / file.name

    if not _download_file(file.download_url, zip_path, progress_cb):
        return None

    extract_dir = tmp / "extracted"
    extract_dir.mkdir()
    try:
        with zipfile.ZipFile(str(zip_path), "r") as zf:
            zf.extractall(str(extract_dir))
    except (zipfile.BadZipFile, OSError):
        return None

    zip_path.unlink(missing_ok=True)

    subdirs = [d for d in extract_dir.iterdir() if d.is_dir()]
    return subdirs[0] if len(subdirs) == 1 else extract_dir


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SOURCE 4: FAA CIFP (official, US coverage)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

FAA_CIFP_PAGE = "https://www.faa.gov/air_traffic/flight_info/aeronav/digital_products/cifp/download/"
FAA_CIFP_DL = "https://aeronav.faa.gov/Upload_313-d/cifp/CIFP_{yymmdd}.zip"


def check_faa_cifp() -> Optional[AiracSource]:
    """Check the official FAA CIFP source.

    FAA publishes ARINC-424 procedure data (FAACIFP18) on the standard
    28-day AIRAC schedule. X-Plane 11/12 read the FAACIFP18 file natively
    from `Custom Data`. Official and free, but US coverage only.
    """
    yymmdd = None
    cycle = None

    # Try to parse the current file name from the download page
    html = _http_get(FAA_CIFP_PAGE)
    if html:
        m = re.search(r"CIFP_(\d{6})\.zip", html)
        if m:
            yymmdd = m.group(1)

    # Fallback: compute the effective date of the current cycle
    if yymmdd is None:
        try:
            cycle = cycle_from_date()
            yymmdd = cycle_effective_date(cycle).strftime("%y%m%d")
        except ValueError:
            return None
    else:
        try:
            from datetime import date
            eff = date(2000 + int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6]))
            cycle = cycle_from_date(eff)
        except ValueError:
            cycle = None

    fname = f"CIFP_{yymmdd}.zip"
    files = [SourceFile(
        name=fname, size=0,
        download_url=FAA_CIFP_DL.format(yymmdd=yymmdd),
        target_id="faa_cifp", cycle=cycle,
    )]

    return AiracSource(
        id="faa_cifp", name="FAA CIFP (официальный)",
        description=f"Официальные данные FAA (AIRAC {cycle}, только США/территории)" if cycle
                    else "Официальные данные FAA (только США/территории)",
        cycle=cycle, files=files, url=FAA_CIFP_PAGE,
    )


def download_faa_cifp_file(file: SourceFile,
                           progress_cb: Optional[Callable] = None) -> Optional[Path]:
    """Download and extract the FAA CIFP package (contains FAACIFP18)."""
    tmp = Path(tempfile.mkdtemp(prefix="airac_cifp_"))
    zip_path = tmp / file.name

    if not _download_file(file.download_url, zip_path, progress_cb):
        return None

    extract_dir = tmp / "extracted"
    extract_dir.mkdir()
    try:
        with zipfile.ZipFile(str(zip_path), "r") as zf:
            zf.extractall(str(extract_dir))
    except (zipfile.BadZipFile, OSError) as e:
        logger.error(f"CIFP extract failed: {e}")
        return None

    zip_path.unlink(missing_ok=True)
    return extract_dir


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Unified API
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def check_all_sources() -> List[AiracSource]:
    """Check all known AIRAC sources. Returns list sorted by priority."""
    sources = []

    # Primary: VK SiMods
    vk = check_vk_simods()
    if vk:
        sources.append(vk)

    # Secondary: aero.sors.fr
    aero = check_aerosors()
    if aero:
        sources.append(aero)

    # Tertiary: GitHub open-source
    gh = check_github()
    if gh:
        sources.append(gh)

    # Official: FAA CIFP (US coverage)
    cifp = check_faa_cifp()
    if cifp:
        sources.append(cifp)

    return sources


# Target mapping for VK SiMods files
_SIM_FILE_PREFIXES = {
    "xplane11": ["xplane11_native", "faa_cifp"],
    "xplane12": ["xplane12_native", "faa_cifp"],
    "msfs2020": ["msfs2020"],
    "littlenavmap": ["lnm"],
    "pmdg737": ["pmdg"],
    "pmdg777": ["pmdg_777"],
    "toliss_a320": ["xplane12_native"],
    "toliss_a321": ["xplane12_native"],
    "ixeg_737": ["ixeg737classic_native"],
}


def find_file_for_target(source: AiracSource, target_id: str) -> Optional[SourceFile]:
    """Find the best matching file in a source for a given target."""
    prefixes = _SIM_FILE_PREFIXES.get(target_id, [])
    for prefix in prefixes:
        for f in source.files:
            if f.target_id == prefix or f.name.lower().startswith(prefix):
                return f
    # Fallback
    for f in source.files:
        if f.target_id == target_id:
            return f
    return None


def download_file(source: AiracSource, file: SourceFile,
                  progress_cb: Optional[Callable] = None) -> Optional[Path]:
    """Download a file from any source type."""
    if source.id == "vk_simods":
        return download_vk_file(source.url, file.name, progress_cb)
    elif source.id == "aerosors":
        return download_aerosors_file(file, progress_cb)
    elif source.id == "github_opensource":
        return download_github_file(file, progress_cb)
    elif source.id == "faa_cifp":
        return download_faa_cifp_file(file, progress_cb)
    return None
