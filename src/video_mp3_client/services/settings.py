from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

APP_DIR_NAME = "VideoMp3Client"


@dataclass
class AppSettings:
    ark_api_key: str = ""
    ark_model: str = ""
    ark_image_model: str = ""


def _config_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP_DIR_NAME


def settings_path() -> Path:
    return _config_dir() / "settings.json"


def load_settings() -> AppSettings:
    path = settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return AppSettings()
    return AppSettings(
        ark_api_key=str(data.get("ark_api_key") or ""),
        ark_model=str(data.get("ark_model") or ""),
        ark_image_model=str(data.get("ark_image_model") or ""),
    )


def save_settings(settings: AppSettings) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(settings), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Settings saved to %s", path)
