from pathlib import Path

from video_mp3_client.services.converter import (
    ConversionRequest,
    build_ffmpeg_command,
    progress_seconds_from_line,
)


def test_build_command_without_cover_uses_320k_cbr() -> None:
    request = ConversionRequest(
        input_path=Path("input video.mp4"),
        output_path=Path("out.mp3"),
        start_seconds=1.25,
        duration_seconds=8.5,
        total_duration_seconds=20.0,
    )

    command = build_ffmpeg_command("ffmpeg", request)

    assert command[:9] == [
        "ffmpeg",
        "-hide_banner",
        "-y",
        "-ss",
        "1.250",
        "-t",
        "8.500",
        "-i",
        "input video.mp4",
    ]
    assert "-vn" in command
    assert ["-c:a", "libmp3lame"] == command[command.index("-c:a") : command.index("-c:a") + 2]
    assert ["-b:a", "320k"] == command[command.index("-b:a") : command.index("-b:a") + 2]
    assert "-q:a" not in command
    assert command[-1] == "out.mp3"


def test_build_command_with_cover_attaches_picture() -> None:
    request = ConversionRequest(
        input_path=Path("video.mkv"),
        output_path=Path("song.mp3"),
        start_seconds=0,
        duration_seconds=60,
        total_duration_seconds=60,
        cover_path=Path("cover.jpg"),
    )

    command = build_ffmpeg_command("ffmpeg", request)

    assert command.count("-i") == 2
    assert ["-map", "0:a:0"] == command[command.index("-map") : command.index("-map") + 2]
    assert "1:v:0" in command
    assert ["-c:v", "mjpeg"] == command[command.index("-c:v") : command.index("-c:v") + 2]
    assert ["-disposition:v", "attached_pic"] == command[
        command.index("-disposition:v") : command.index("-disposition:v") + 2
    ]
    assert "title=Album cover" in command
    assert "comment=Cover (front)" in command


def test_progress_seconds_from_line() -> None:
    assert progress_seconds_from_line("out_time_ms=2500000") == 2.5
    assert progress_seconds_from_line("out_time=00:00:03.750000") == 3.75
    assert progress_seconds_from_line("progress=continue") is None
