from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path


class CoverError(RuntimeError):
    pass


SUPPORTED_COVER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def validate_cover_path(path: Path) -> None:
    if not path.exists():
        raise CoverError("封面图片不存在")
    if not path.is_file():
        raise CoverError("封面路径不是文件")
    if path.suffix.lower() not in SUPPORTED_COVER_EXTENSIONS:
        raise CoverError("封面图片仅支持 JPG、PNG、WEBP、BMP")


def resize_cover_square(ffmpeg_path: Path, cover_path: Path, size: int = 800, temp_dir: Path | None = None) -> Path:
    """把封面居中裁剪并缩放为 size×size 方形 JPG（用于 AI 生成的 1:1 封面）。"""
    validate_cover_path(cover_path)

    temp_file = tempfile.NamedTemporaryFile(
        prefix="video_mp3_ai_cover_",
        suffix=".jpg",
        dir=temp_dir,
        delete=False,
    )
    resized_path = Path(temp_file.name)
    temp_file.close()

    command = [
        str(ffmpeg_path),
        "-hide_banner",
        "-y",
        "-i",
        str(cover_path),
        "-vf",
        f"scale={size}:{size}:force_original_aspect_ratio=increase,crop={size}:{size},format=yuvj420p",
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(resized_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        resized_path.unlink(missing_ok=True)
        detail = result.stderr.strip() or result.stdout.strip()
        raise CoverError(f"封面图片无法处理：{detail}")

    return resized_path


def normalize_cover(ffmpeg_path: Path, cover_path: Path, temp_dir: Path | None = None) -> Path:
    validate_cover_path(cover_path)

    temp_file = tempfile.NamedTemporaryFile(
        prefix="video_mp3_cover_",
        suffix=".jpg",
        dir=temp_dir,
        delete=False,
    )
    normalized_path = Path(temp_file.name)
    temp_file.close()

    command = [
        str(ffmpeg_path),
        "-hide_banner",
        "-y",
        "-i",
        str(cover_path),
        "-vf",
        "scale='min(1400,iw)':'min(1400,ih)':force_original_aspect_ratio=decrease,format=yuvj420p",
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(normalized_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        normalized_path.unlink(missing_ok=True)
        detail = result.stderr.strip() or result.stdout.strip()
        raise CoverError(f"封面图片无法处理：{detail}")

    return normalized_path
