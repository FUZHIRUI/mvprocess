from video_mp3_client.services.time_utils import format_seconds_arg, format_timestamp, parse_timestamp


def test_format_timestamp_includes_milliseconds() -> None:
    assert format_timestamp(0) == "00:00:00.000"
    assert format_timestamp(61.234) == "00:01:01.234"
    assert format_timestamp(3661.235) == "01:01:01.235"


def test_parse_timestamp() -> None:
    assert parse_timestamp("01:02:03.500") == 3723.5


def test_format_seconds_arg_uses_three_decimals() -> None:
    assert format_seconds_arg(1.2) == "1.200"
    assert format_seconds_arg(-1) == "0.000"
