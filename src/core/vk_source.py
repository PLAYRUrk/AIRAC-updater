"""VK community + Yandex Disk AIRAC source.

Parses the SiMods VK community wall for AIRAC posts,
extracts Yandex Disk public links, lists available files via
Yandex Disk public API, and downloads the required packages.
"""

import json
import logging
import re
import tempfile
import urllib.request
import urllib.error
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from .airac_cycle import parse_cycle_from_header

logger = logging.getLogger(__name__)

VK_GROUP_ID = "230706129"
VK_WALL_URL = "https://vk.com/wall-{group}_{post_id}"
VK_COMMUNITY_URL = "https://vk.com/wall-{group}"

YADISK_API = "https://cloud-api.yandex.net/v1/disk/public/resources"
YADISK_DOWNLOAD_API = "https://cloud-api.yandex.net/v1/disk/public/resources/download"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

# Mapping: file name pattern -> target identifier
FILE_TARGET_MAP = {
    "xplane11_native": "xplane11",
    "xplane12_native": "xplane12",
    "xplane_customdata_native": "xplane_customdata",
    "msfs2020": "msfs2020",
    "msfs2024": "msfs2024",
    "lnm": "littlenavmap",
    "pmdg_2": "pmdg737",  # pmdg_2602.zip etc
    "pmdg_777": "pmdg777",
    "fenix_a320": "fenix_a320",
    "inibuilds_a350": "inibuilds_a350",
    "ffa320u_native": "ffa320",
    "ffb777v2_native": "ffb777",
    "toliss": "toliss",
    "navdata_native": "navdata_xplane",
}


@dataclass
class YaDiskFile:
    """A file available on Yandex Disk."""
    name: str
    size: int
    download_url: str
    target_id: str  # mapped target identifier
    cycle: Optional[str] = None


@dataclass
class VKAiracPost:
    """An AIRAC post found on VK."""
    post_id: int
    cycle: str
    yadisk_key: str  # public key from disk.yandex.ru/d/<key>
    yadisk_url: str
    description: str = ""


@dataclass
class AiracOnlineData:
    """Full info about available AIRAC from VK/YaDisk."""
    cycle: str
    post_id: int
    yadisk_url: str
    files: List[YaDiskFile] = field(default_factory=list)


def _http_get(url: str, timeout: int = 20) -> Optional[str]:
    try:
        req = urllib.request.Request(url)
        req.add_header("User-Agent", UA)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except (urllib.error.URLError, OSError) as e:
        logger.warning(f"HTTP GET failed for {url}: {e}")
        return None


def _http_get_json(url: str, timeout: int = 20) -> Optional[dict]:
    try:
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "AIRAC-Updater/1.1")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
        logger.warning(f"API request failed for {url}: {e}")
        return None


def _download_file(url: str, dest: Path,
                   progress_cb: Optional[Callable] = None) -> bool:
    try:
        req = urllib.request.Request(url)
        req.add_header("User-Agent", UA)
        with urllib.request.urlopen(req, timeout=120) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            downloaded = 0
            with open(dest, "wb") as f:
                while True:
                    chunk = resp.read(16384)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb and total > 0:
                        progress_cb(downloaded / total)
        return True
    except (urllib.error.URLError, OSError) as e:
        logger.error(f"Download failed: {e}")
        return False


# ── VK Parsing ──

def _find_airac_posts_on_wall() -> List[VKAiracPost]:
    """Scan VK community wall page for AIRAC posts."""
    url = VK_COMMUNITY_URL.format(group=VK_GROUP_ID)
    html = _http_get(url)
    if not html:
        return []

    # Collect all post IDs from the wall page
    post_ids = re.findall(r"wall-{}_(\d+)".format(VK_GROUP_ID), html)
    post_ids = sorted(set(int(p) for p in post_ids), reverse=True)

    results = []
    # Check the most recent posts (limit to avoid too many requests)
    for pid in post_ids[:15]:
        post = _check_post_for_airac(pid)
        if post:
            results.append(post)

    return results


def _check_post_for_airac(post_id: int) -> Optional[VKAiracPost]:
    """Check a single VK post for AIRAC content and Yandex Disk link."""
    url = VK_WALL_URL.format(group=VK_GROUP_ID, post_id=post_id)
    html = _http_get(url)
    if not html:
        return None

    # Extract og:description
    desc_match = re.search(r'og:description.*?content="(.*?)"', html)
    if not desc_match:
        return None

    desc = desc_match.group(1)
    if "AIRAC" not in desc.upper():
        return None

    # Extract AIRAC cycle number
    cycle_match = re.search(r"AIRAC\s*(\d{4})", desc, re.IGNORECASE)
    if not cycle_match:
        return None
    cycle = cycle_match.group(1)

    # Extract Yandex Disk key
    yd_match = re.findall(r"disk\.yandex\.\w+/d/([A-Za-z0-9_-]+)", html)
    if not yd_match:
        return None

    yd_key = yd_match[0]
    yd_url = f"https://disk.yandex.ru/d/{yd_key}"

    return VKAiracPost(
        post_id=post_id,
        cycle=cycle,
        yadisk_key=yd_key,
        yadisk_url=yd_url,
        description=desc[:200],
    )


# ── Yandex Disk API ──

def _map_filename_to_target(filename: str) -> str:
    """Map a navdata filename to a target identifier."""
    name_lower = filename.lower().replace(".zip", "")
    # Remove cycle suffix (e.g. _2602)
    name_clean = re.sub(r"_\d{4}$", "", name_lower)

    for pattern, target_id in FILE_TARGET_MAP.items():
        if name_clean == pattern or name_clean.startswith(pattern):
            return target_id

    return name_clean


def _list_yadisk_files(public_url: str) -> List[YaDiskFile]:
    """List files in a public Yandex Disk folder via API."""
    params = urllib.request.quote(public_url, safe="")
    api_url = f"{YADISK_API}?public_key={params}&limit=200"

    data = _http_get_json(api_url)
    if not data:
        return []

    items = data.get("_embedded", {}).get("items", [])
    files = []

    for item in items:
        if item.get("type") != "file":
            continue

        name = item.get("name", "")
        if not name.endswith(".zip"):
            continue

        target_id = _map_filename_to_target(name)

        # Extract cycle from filename
        cycle_match = re.search(r"_(\d{4})\.zip$", name)
        cycle = cycle_match.group(1) if cycle_match else None

        files.append(YaDiskFile(
            name=name,
            size=item.get("size", 0),
            download_url=item.get("file", ""),
            target_id=target_id,
            cycle=cycle,
        ))

    return files


def _get_yadisk_download_url(public_url: str, file_path: str) -> Optional[str]:
    """Get a direct download URL for a file in a public Yandex Disk folder."""
    params = urllib.request.quote(public_url, safe="")
    path_param = urllib.request.quote(file_path, safe="")
    api_url = f"{YADISK_DOWNLOAD_API}?public_key={params}&path=/{path_param}"

    data = _http_get_json(api_url)
    if data and "href" in data:
        return data["href"]
    return None


# ── Public API ──

def check_vk_source() -> Optional[AiracOnlineData]:
    """Check VK community for the latest AIRAC post and list available files.

    Returns None if no AIRAC post found or network error.
    """
    posts = _find_airac_posts_on_wall()
    if not posts:
        return None

    # Take the post with the highest cycle number
    posts.sort(key=lambda p: p.cycle, reverse=True)
    latest = posts[0]

    # List files on Yandex Disk
    files = _list_yadisk_files(latest.yadisk_url)

    # Determine actual cycle from filenames on disk (may be newer than VK post text)
    disk_cycles = [f.cycle for f in files if f.cycle]
    actual_cycle = max(disk_cycles) if disk_cycles else latest.cycle

    return AiracOnlineData(
        cycle=actual_cycle,
        post_id=latest.post_id,
        yadisk_url=latest.yadisk_url,
        files=files,
    )


def download_yadisk_file(yadisk_url: str, file_name: str,
                         progress_cb: Optional[Callable] = None) -> Optional[Path]:
    """Download a single file from Yandex Disk and extract it.

    Returns the path to the extracted directory, or None on failure.
    """
    # Get direct download URL via API
    download_url = _get_yadisk_download_url(yadisk_url, file_name)
    if not download_url:
        logger.error(f"Could not get download URL for {file_name}")
        return None

    temp_dir = Path(tempfile.mkdtemp(prefix="airac_yd_"))
    zip_path = temp_dir / file_name

    if not _download_file(download_url, zip_path, progress_cb):
        return None

    # Extract
    extract_dir = temp_dir / "extracted"
    extract_dir.mkdir()

    try:
        with zipfile.ZipFile(str(zip_path), "r") as zf:
            zf.extractall(str(extract_dir))
    except (zipfile.BadZipFile, OSError) as e:
        logger.error(f"Extraction failed: {e}")
        return None

    try:
        zip_path.unlink()
    except OSError:
        pass

    return extract_dir


# ── Target matching helpers ──

# Which YaDisk files correspond to which simulator targets
SIMTARGET_FILE_MAP = {
    "xplane11": ["xplane11_native"],
    "xplane12": ["xplane12_native"],
    "msfs2020": ["msfs2020"],
    "littlenavmap": ["lnm"],
    "pmdg737": ["pmdg"],
    "pmdg777": ["pmdg_777"],
    "toliss_a320": ["xplane12_native"],  # uses same navdata
    "toliss_a321": ["xplane12_native"],
}


def find_file_for_target(files: List[YaDiskFile], target_id: str) -> Optional[YaDiskFile]:
    """Find the best matching YaDisk file for a simulator target."""
    prefixes = SIMTARGET_FILE_MAP.get(target_id, [])

    for prefix in prefixes:
        for f in files:
            if f.target_id == prefix or f.name.lower().startswith(prefix):
                return f

    # Fallback: try matching by target_id directly
    for f in files:
        if f.target_id == target_id:
            return f

    return None
