"""Application configuration persistence."""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional


DEFAULT_CONFIG = {
    "custom_paths": {},
    "last_package_dir": "",
    "window_geometry": "1000x650",
    "disabled_targets": [],
    "backup_enabled": True,
}


def get_config_dir() -> Path:
    appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
    config_dir = Path(appdata) / "AIRAC-Updater"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


def load_config() -> Dict[str, Any]:
    path = get_config_path()
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Merge with defaults for any missing keys
            merged = {**DEFAULT_CONFIG, **data}
            return merged
        except (json.JSONDecodeError, OSError):
            pass
    return dict(DEFAULT_CONFIG)


def save_config(config: Dict[str, Any]) -> None:
    path = get_config_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)


def get_custom_path(config: Dict, target_id: str) -> Optional[str]:
    return config.get("custom_paths", {}).get(target_id)


def set_custom_path(config: Dict, target_id: str, path: str) -> None:
    if "custom_paths" not in config:
        config["custom_paths"] = {}
    config["custom_paths"][target_id] = path
