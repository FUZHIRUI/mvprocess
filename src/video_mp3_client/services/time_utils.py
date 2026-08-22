from __future__ import annotations


def format_timestamp(seconds: float) -> str:
    total_ms = int(max(0.0, seconds) * 1000 + 0.5)
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def parse_timestamp(value: str) -> float:
    """解析时间字符串，支持 SS.mmm / MM:SS.mmm / HH:MM:SS.mmm 三种精度，返回秒数。"""
    text = value.strip()
    if not text:
        raise ValueError("时间不能为空")

    parts = text.split(":")
    if len(parts) > 3:
        raise ValueError("时间格式必须是 HH:MM:SS.mmm")
    try:
        values = [float(part) for part in parts]
    except ValueError as exc:
        raise ValueError("时间格式必须是 HH:MM:SS.mmm") from exc

    # 从右往左依次是秒、分、时；缺省的补 0
    while len(values) < 3:
        values.insert(0, 0.0)
    hours, minutes, seconds = values
    if hours < 0:
        raise ValueError("时间值超出范围")
    # 单段格式（无冒号）按纯秒解析，秒数不受 0-59 限制
    if len(parts) > 1 and (minutes >= 60 or seconds >= 60):
        raise ValueError("时间值超出范围")

    return hours * 3600 + minutes * 60 + seconds


def format_seconds_arg(seconds: float) -> str:
    return f"{max(0.0, seconds):.3f}"
