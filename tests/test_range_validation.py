import pytest

from video_mp3_client.services.range_validation import validate_clip_range


def test_valid_range_returns_duration() -> None:
    clip = validate_clip_range(1.0, 5.5, 10.0)

    assert clip.start_seconds == 1.0
    assert clip.end_seconds == 5.5
    assert clip.duration_seconds == 4.5


def test_start_cannot_be_negative() -> None:
    with pytest.raises(ValueError, match="开始时间"):
        validate_clip_range(-0.1, 5.0, 10.0)


def test_end_cannot_exceed_duration() -> None:
    with pytest.raises(ValueError, match="结束时间"):
        validate_clip_range(0.0, 11.0, 10.0)


def test_range_must_have_positive_duration() -> None:
    with pytest.raises(ValueError, match="结束时间"):
        validate_clip_range(3.0, 3.0, 10.0)
