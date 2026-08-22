from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ClipRange:
    start_seconds: float
    end_seconds: float

    @property
    def duration_seconds(self) -> float:
        return self.end_seconds - self.start_seconds


def validate_clip_range(
    start_seconds: float,
    end_seconds: float,
    total_duration_seconds: float,
    *,
    min_duration_seconds: float = 0.05,
) -> ClipRange:
    if total_duration_seconds <= 0:
        raise ValueError("视频时长无效")
    if start_seconds < 0:
        raise ValueError("开始时间不能小于 0")
    if end_seconds > total_duration_seconds + 0.001:
        raise ValueError("结束时间不能超过视频总时长")
    if end_seconds - start_seconds < min_duration_seconds:
        raise ValueError("结束时间必须晚于开始时间")
    return ClipRange(start_seconds=start_seconds, end_seconds=min(end_seconds, total_duration_seconds))
