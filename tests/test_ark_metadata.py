import json
from unittest import mock

import pytest

from video_mp3_client.services.ark_metadata import (
    SYSTEM_PROMPT,
    MetadataError,
    _extract_json,
    build_prompt,
    extract_song_metadata,
)


def test_build_prompt_contains_filename() -> None:
    prompt = build_prompt("周杰伦-晴天-专辑.mp4")
    assert "周杰伦-晴天-专辑.mp4" in prompt
    assert "title" in SYSTEM_PROMPT
    assert "web_search" in SYSTEM_PROMPT


def test_extract_json_parses_plain_object() -> None:
    assert _extract_json('{"title": "晴天", "artist": "周杰伦"}') == {
        "title": "晴天",
        "artist": "周杰伦",
    }


def test_extract_json_extracts_from_wrapped_text() -> None:
    assert _extract_json('说明如下：\n{"title": "晴天", "artist": "周杰伦", "album": ""}') == {
        "title": "晴天",
        "artist": "周杰伦",
        "album": "",
    }


def test_extract_json_rejects_invalid() -> None:
    with pytest.raises(MetadataError):
        _extract_json("没有 JSON 内容")


def _fake_response(payload: dict):
    response = mock.Mock()
    response.read.return_value = json.dumps(payload).encode("utf-8")
    return response


def test_extract_song_metadata_parses_output_message(monkeypatch) -> None:
    payload = {
        "model": "m",
        "output": [
            {
                "type": "message",
                "role": "assistant",
                "content": [
                    {
                        "type": "output_text",
                        "text": '{"title": "晴天", "artist": "周杰伦", "album": "叶惠美", "year": "2003"}',
                    }
                ],
            }
        ],
    }
    opener = mock.Mock()
    opener.open.return_value.__enter__ = lambda self: _fake_response(payload)
    opener.open.return_value.__exit__ = lambda *a: None
    monkeypatch.setattr("urllib.request.urlopen", opener.open)

    meta = extract_song_metadata("key", "model", "video.mp4")

    assert meta == {"title": "晴天", "artist": "周杰伦", "album": "叶惠美", "date": "2003"}
    request = opener.open.call_args[0][0]
    sent = json.loads(request.data.decode("utf-8"))
    assert sent["model"] == "model"
    assert sent["input"][0]["content"][0]["text"]
    assert request.headers["Authorization"] == "Bearer key"
    assert sent["tools"] == [{"type": "web_search", "max_keyword": 3}]
    assert sent["max_tool_calls"] == 3


def test_extract_song_metadata_requires_key_and_model() -> None:
    with pytest.raises(MetadataError, match="API Key"):
        extract_song_metadata("", "model", "a.mp4")
    with pytest.raises(MetadataError, match="模型"):
        extract_song_metadata("key", "", "a.mp4")


def test_extract_song_metadata_handles_http_error(monkeypatch) -> None:
    import urllib.error

    def raise_http(*args, **kwargs):
        raise urllib.error.HTTPError("url", 401, "Unauthorized", None, None)

    monkeypatch.setattr("urllib.request.urlopen", raise_http)
    with pytest.raises(MetadataError, match="401"):
        extract_song_metadata("key", "model", "a.mp4")
