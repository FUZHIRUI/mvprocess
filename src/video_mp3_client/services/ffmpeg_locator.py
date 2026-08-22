from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


class FFmpegNotFoundError(RuntimeError):
    pass


@dataclass(frozen=True)
class FFmpegPaths:
    ffmpeg: Path
    ffprobe: Path


def _tool_names() -> tuple[str, str]:
    if os.name == "nt":
        return "ffmpeg.exe", "ffprobe.exe"
    return "ffmpeg", "ffprobe"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _candidate_dirs() -> list[Path]:
    ffmpeg_name, _ = _tool_names()
    del ffmpeg_name

    dirs: list[Path] = []
    packaged_root = getattr(sys, "_MEIPASS", None)
    if packaged_root:
        root = Path(packaged_root)
        dirs.extend([root, root / "tools" / "ffmpeg" / "bin"])

    executable_dir = Path(sys.executable).resolve().parent
    dirs.extend(
        [
            executable_dir,
            executable_dir / "tools" / "ffmpeg" / "bin",
            _project_root() / "tools" / "ffmpeg" / "bin",
        ]
    )
    return dirs


def find_ffmpeg() -> FFmpegPaths | None:
    ffmpeg_name, ffprobe_name = _tool_names()

    for directory in _candidate_dirs():
        ffmpeg = directory / ffmpeg_name
        ffprobe = directory / ffprobe_name
        if ffmpeg.exists() and ffprobe.exists():
            return FFmpegPaths(ffmpeg=ffmpeg, ffprobe=ffprobe)

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    if ffmpeg_path and ffprobe_path:
        return FFmpegPaths(ffmpeg=Path(ffmpeg_path), ffprobe=Path(ffprobe_path))

    return None


def require_ffmpeg() -> FFmpegPaths:
    paths = find_ffmpeg()
    if paths is None:
        raise FFmpegNotFoundError(
            "未找到 ffmpeg/ffprobe。请将 Windows 版 ffmpeg.exe 和 ffprobe.exe "
            "放到 tools/ffmpeg/bin，或把 FFmpeg 加入系统 PATH。"
        )
    return paths
