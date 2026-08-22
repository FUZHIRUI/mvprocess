from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .range_validation import validate_clip_range
from .time_utils import format_seconds_arg

logger = logging.getLogger(__name__)


class ConversionError(RuntimeError):
    pass


class ConversionCancelled(RuntimeError):
    pass


@dataclass(frozen=True)
class ConversionRequest:
    input_path: Path
    output_path: Path
    start_seconds: float
    duration_seconds: float
    total_duration_seconds: float
    cover_path: Path | None = None
    metadata: dict | None = None

    @property
    def end_seconds(self) -> float:
        return self.start_seconds + self.duration_seconds


def validate_conversion_request(request: ConversionRequest) -> None:
    if not request.input_path.exists():
        raise ConversionError("输入视频不存在")
    if request.output_path.suffix.lower() != ".mp3":
        raise ConversionError("输出文件必须是 .mp3")
    if not request.output_path.parent.exists():
        raise ConversionError("输出目录不存在")
    validate_clip_range(
        request.start_seconds,
        request.end_seconds,
        request.total_duration_seconds,
    )
    if request.cover_path is not None and not request.cover_path.exists():
        raise ConversionError("封面图片不存在")


def build_ffmpeg_command(ffmpeg_path: str | Path, request: ConversionRequest) -> list[str]:
    command = [
        str(ffmpeg_path),
        "-hide_banner",
        "-y",
        "-ss",
        format_seconds_arg(request.start_seconds),
        "-t",
        format_seconds_arg(request.duration_seconds),
        "-i",
        str(request.input_path),
    ]

    if request.cover_path is not None:
        command.extend(["-i", str(request.cover_path)])

    command.extend(
        [
            "-map",
            "0:a:0",
        ]
    )

    if request.cover_path is not None:
        command.extend(
            [
                "-map",
                "1:v:0",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "320k",
                "-c:v",
                "mjpeg",
                "-disposition:v",
                "attached_pic",
                "-metadata:s:v",
                "title=Album cover",
                "-metadata:s:v",
                "comment=Cover (front)",
            ]
        )
    else:
        command.extend(
            [
                "-vn",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "320k",
            ]
        )

    metadata_args: list[str] = []
    if request.metadata:
        for key in ("title", "artist", "album", "date"):
            value = request.metadata.get(key)
            if value:
                metadata_args.extend(["-metadata", f"{key}={value}"])

    command.extend(
        [
            "-id3v2_version",
            "3",
            "-write_id3v1",
            "1",
            *metadata_args,
            "-progress",
            "pipe:1",
            "-nostats",
            str(request.output_path),
        ]
    )
    return command


def parse_ffmpeg_time(value: str) -> float | None:
    if value in {"N/A", ""}:
        return None
    parts = value.split(":")
    if len(parts) != 3:
        return None
    try:
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = float(parts[2])
    except ValueError:
        return None
    return hours * 3600 + minutes * 60 + seconds


def progress_seconds_from_line(line: str) -> float | None:
    line = line.strip()
    if "=" not in line:
        return None
    key, value = line.split("=", 1)
    if key in {"out_time_ms", "out_time_us"}:
        try:
            return int(value) / 1_000_000
        except ValueError:
            return None
    if key == "out_time":
        return parse_ffmpeg_time(value)
    return None


def run_conversion(
    ffmpeg_path: Path,
    request: ConversionRequest,
    *,
    on_progress: Callable[[int], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> None:
    validate_conversion_request(request)
    command = build_ffmpeg_command(ffmpeg_path, request)
    output_lines: list[str] = []

    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )

    assert process.stdout is not None
    for line in process.stdout:
        output_lines.append(line.rstrip())
        if len(output_lines) > 200:
            output_lines.pop(0)

        progress_seconds = progress_seconds_from_line(line)
        if progress_seconds is not None and request.duration_seconds > 0 and on_progress:
            percent = min(99, max(0, int(progress_seconds / request.duration_seconds * 100)))
            on_progress(percent)

        if should_cancel and should_cancel():
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            raise ConversionCancelled("转换已取消")

    return_code = process.wait()
    if return_code != 0:
        detail = "\n".join(output_lines[-30:]).strip()
        raise ConversionError(f"FFmpeg 转换失败，退出码 {return_code}。\n{detail}")

    if on_progress:
        on_progress(100)
