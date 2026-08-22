from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


class ProbeError(RuntimeError):
    pass


@dataclass(frozen=True)
class VideoInfo:
    path: Path
    duration_seconds: float
    has_audio: bool
    format_name: str
    audio_codec: str | None = None


def _duration_from_payload(payload: dict) -> float | None:
    format_duration = payload.get("format", {}).get("duration")
    if format_duration not in (None, "N/A"):
        try:
            return float(format_duration)
        except ValueError:
            pass

    durations: list[float] = []
    for stream in payload.get("streams", []):
        duration = stream.get("duration")
        if duration not in (None, "N/A"):
            try:
                durations.append(float(duration))
            except ValueError:
                continue
    return max(durations) if durations else None


def probe_video(path: Path, ffprobe_path: Path) -> VideoInfo:
    if not path.exists():
        raise ProbeError("输入文件不存在")

    command = [
        str(ffprobe_path),
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ProbeError(f"ffprobe 无法读取该视频：{detail}")

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeError("ffprobe 返回了无法解析的信息") from exc

    duration = _duration_from_payload(payload)
    if duration is None or duration <= 0:
        raise ProbeError("无法读取视频时长")

    audio_streams = [
        stream for stream in payload.get("streams", []) if stream.get("codec_type") == "audio"
    ]
    audio_codec = audio_streams[0].get("codec_name") if audio_streams else None
    format_name = payload.get("format", {}).get("format_name") or "unknown"

    return VideoInfo(
        path=path,
        duration_seconds=duration,
        has_audio=bool(audio_streams),
        format_name=format_name,
        audio_codec=audio_codec,
    )
