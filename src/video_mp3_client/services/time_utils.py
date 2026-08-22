from __future__ import annotations


def format_timestamp(seconds: float) -> str:
    total_ms = int(max(0.0, seconds) * 1000 + 0.5)
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def parse_timestamp(value: str) -> float:
    parts = value.strip().split(":")
    if len(parts) != 3:
        raise ValueError("时间格式必须是 HH:MM:SS.mmm")

    hours = int(parts[0])
    minutes = int(parts[1])
    seconds = float(parts[2])
    if hours < 0 or not 0 <= minutes < 60 or not 0 <= seconds < 60:
        raise ValueError("时间值超出范围")

    return hours * 3600 + minutes * 60 + seconds


def format_seconds_arg(seconds: float) -> str:
    return f"{max(0.0, seconds):.3f}"
