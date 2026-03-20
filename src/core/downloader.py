"""AIRAC navdata downloader from online sources."""

import json
import logging
import os
import re
import tempfile
import urllib.request
import urllib.error
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from .airac_cycle import parse_cycle_from_header, parse_cycle_from_cycle_info

logger = logging.getLogger(__name__)

GITHUB_RAW = "https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
GITHUB_ARCHIVE = "https://github.com/{owner}/{repo}/archive/refs/heads/{branch}.zip"


@dataclass
class DownloadableSource:
    id: str
    name: str
    description: str
    cycle: Optional[str]
    url: str
    format: str  # "xplane", "msfs", "pmdg", "littlenavmap"
    size_hint: str
    is_custom: bool = False


@dataclass
class DownloadResult:
    success: bool
    extracted_path: Optional[Path]
    cycle: Optional[str]
    message: str


# ── Built-in sources ──

BUILTIN_SOURCES = [
    {
        "id": "github_navdata",
        "name": "X-Plane Navdata (GitHub / open-source)",
        "description": "Глобальные навигационные данные (open-source, может быть устаревшим)",
        "owner": "mcantsin",
        "repo": "x-plane-navdata",
        "branch": "master",
        "type": "github",
        "format": "xplane",
    },
]


def _make_request(url: str, timeout: int = 30) -> urllib.request.Request:
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "AIRAC-Updater/1.1")
    return req


def _download_file(url: str, dest: Path, progress_cb: Optional[Callable] = None) -> bool:
    """Download a file with progress reporting."""
    try:
        req = _make_request(url, timeout=120)
        with urllib.request.urlopen(req, timeout=120) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            downloaded = 0
            block_size = 16384

            with open(dest, "wb") as f:
                while True:
                    chunk = resp.read(block_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb and total > 0:
                        progress_cb(downloaded / total)
                    elif progress_cb:
                        # Unknown size — pulse
                        progress_cb(min(downloaded / (50 * 1024 * 1024), 0.95))

        return True
    except (urllib.error.URLError, OSError) as e:
        logger.error(f"Download error for {url}: {e}")
        return False


def _read_remote_header(url: str) -> Optional[str]:
    """Read the first ~500 bytes from a remote file."""
    try:
        req = _make_request(url)
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read(500).decode("utf-8", errors="ignore")
    except (urllib.error.URLError, OSError):
        return None


# ── GitHub source ──

def _check_github_source(source: dict) -> Optional[DownloadableSource]:
    owner = source["owner"]
    repo = source["repo"]
    branch = source["branch"]

    cycle = None
    for fname in ["earth_nav.dat", "earth_fix.dat"]:
        raw_url = GITHUB_RAW.format(owner=owner, repo=repo, branch=branch, path=fname)
        header = _read_remote_header(raw_url)
        if header:
            cycle = parse_cycle_from_header(header)
            if cycle:
                break

    archive_url = GITHUB_ARCHIVE.format(owner=owner, repo=repo, branch=branch)

    return DownloadableSource(
        id=source["id"],
        name=source["name"],
        description=source["description"],
        cycle=cycle,
        url=archive_url,
        format=source["format"],
        size_hint="~15 MB",
    )


# ── Custom URL source ──

def create_custom_source(url: str, name: str = "Пользовательский источник",
                         fmt: str = "xplane") -> DownloadableSource:
    """Create a source from a user-provided direct URL."""
    return DownloadableSource(
        id="custom_url",
        name=name,
        description=f"Загрузка: {url}",
        cycle=None,
        url=url,
        format=fmt,
        size_hint="",
        is_custom=True,
    )


# ── Main API ──

def check_available_sources(custom_urls: List[dict] = None) -> List[DownloadableSource]:
    """Check all known sources. Returns list of available sources.

    custom_urls: list of {"url": "...", "name": "...", "format": "xplane"|"msfs"|...}
    """
    results: List[DownloadableSource] = []

    # Custom user URLs first
    if custom_urls:
        for cu in custom_urls:
            src = create_custom_source(
                url=cu["url"],
                name=cu.get("name", "Пользовательский источник"),
                fmt=cu.get("format", "xplane"),
            )
            results.append(src)

    # Built-in sources
    for source in BUILTIN_SOURCES:
        if source["type"] == "github":
            result = _check_github_source(source)
            if result:
                results.append(result)

    return results


def download_source(source: DownloadableSource,
                    progress_cb: Optional[Callable] = None) -> DownloadResult:
    """Download and extract navdata from a source."""
    temp_dir = Path(tempfile.mkdtemp(prefix="airac_dl_"))

    url = source.url
    is_zip = url.lower().endswith(".zip") or "archive" in url.lower() or "github" in url.lower()

    if is_zip:
        return _download_zip_source(url, temp_dir, source.cycle, progress_cb)
    else:
        # Try downloading as zip anyway (many servers don't expose extension)
        return _download_zip_source(url, temp_dir, source.cycle, progress_cb)


def _download_zip_source(url: str, temp_dir: Path, hint_cycle: Optional[str],
                         progress_cb: Optional[Callable]) -> DownloadResult:
    zip_path = temp_dir / "navdata.zip"

    if not _download_file(url, zip_path, progress_cb):
        return DownloadResult(False, None, hint_cycle, "Не удалось скачать файл")

    # Check if it's actually a zip
    if not zipfile.is_zipfile(str(zip_path)):
        # Maybe it's a single dat file or other format
        # Move to extracted dir directly
        extract_dir = temp_dir / "extracted"
        extract_dir.mkdir()
        zip_path.rename(extract_dir / "downloaded_file")
        return DownloadResult(
            True, extract_dir, hint_cycle,
            f"AIRAC {hint_cycle}" if hint_cycle else "Файл загружен (не ZIP)",
        )

    extract_dir = temp_dir / "extracted"
    try:
        with zipfile.ZipFile(str(zip_path), "r") as zf:
            zf.extractall(str(extract_dir))
    except (zipfile.BadZipFile, OSError) as e:
        return DownloadResult(False, None, hint_cycle, f"Ошибка распаковки: {e}")

    # GitHub archives have a single top-level directory
    subdirs = [d for d in extract_dir.iterdir() if d.is_dir()]
    if len(subdirs) == 1:
        actual_dir = subdirs[0]
    else:
        actual_dir = extract_dir

    # Detect cycle from files
    cycle = hint_cycle or _detect_cycle_in_dir(actual_dir)

    try:
        zip_path.unlink()
    except OSError:
        pass

    return DownloadResult(
        True, actual_dir, cycle,
        f"AIRAC {cycle}" if cycle else "Данные загружены",
    )


def _detect_cycle_in_dir(directory: Path) -> Optional[str]:
    """Try to detect AIRAC cycle from files in a directory."""
    # Check cycle_info.txt
    for f in directory.rglob("cycle_info.txt"):
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
            cycle = parse_cycle_from_cycle_info(text)
            if cycle:
                return cycle
        except OSError:
            pass

    # Check X-Plane dat files
    for dat_name in ["earth_nav.dat", "earth_fix.dat", "earth_awy.dat"]:
        for f in directory.rglob(dat_name):
            try:
                with open(f, "r", encoding="utf-8", errors="ignore") as fh:
                    header = "".join(fh.readline() for _ in range(5))
                cycle = parse_cycle_from_header(header)
                if cycle:
                    return cycle
            except OSError:
                pass

    return None
