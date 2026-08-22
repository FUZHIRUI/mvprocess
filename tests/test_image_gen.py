import json
import time
from unittest import mock

import pytest

from video_mp3_client.services import image_gen
from video_mp3_client.services.image_gen import (
    ImageGenError,
    download_image_with_retry,
    generate_cover_prompt,
    submit_image_generation,
)


def _fake_response(payload: dict):
    response = mock.Mock()
    response.read.return_value = json.dumps(payload).encode("utf-8")
    return response


def test_generate_cover_prompt_parses_output(monkeypatch) -> None:
    payload = {
        "output": [
            {
                "type": "message",
                "content": [
                    {
                        "type": "output_text",
                        "text": (
                            "fresh romantic illustration album cover, 爱情讯息 in bubble "
                            "letters, 1:1 square, high detail, 1k"
                        ),
                    }
                ],
            }
        ]
    }
    opener = mock.Mock()
    opener.open.return_value.__enter__ = lambda self: _fake_response(payload)
    opener.open.return_value.__exit__ = lambda *a: None
    monkeypatch.setattr("urllib.request.urlopen", opener.open)

    prompt = generate_cover_prompt("key", "text-model", "爱情讯息")

    assert prompt.startswith("fresh romantic")
    request = opener.open.call_args[0][0]
    sent = json.loads(request.data.decode("utf-8"))
    assert sent["model"] == "text-model"
    assert "爱情讯息" in sent["input"][1]["content"][0]["text"]
    assert "tools" not in sent
    assert request.headers["Authorization"] == "Bearer key"


def test_generate_cover_prompt_requires_key_and_model() -> None:
    with pytest.raises(ImageGenError, match="API Key"):
        generate_cover_prompt("", "m", "晴天")
    with pytest.raises(ImageGenError, match="模型"):
        generate_cover_prompt("key", "", "晴天")


def test_submit_image_generation_returns_url(monkeypatch) -> None:
    payload = {"data": [{"url": "https://example.com/gen.png"}]}
    opener = mock.Mock()
    opener.open.return_value.__enter__ = lambda self: _fake_response(payload)
    opener.open.return_value.__exit__ = lambda *a: None
    monkeypatch.setattr("urllib.request.urlopen", opener.open)

    url = submit_image_generation("key", "seedream-model", "some prompt")

    assert url == "https://example.com/gen.png"
    request = opener.open.call_args[0][0]
    sent = json.loads(request.data.decode("utf-8"))
    assert sent["model"] == "seedream-model"
    assert sent["prompt"] == "some prompt"
    assert sent["size"] == "1K"
    assert sent["output_format"] == "png"
    assert sent["response_format"] == "url"
    assert sent["watermark"] is False
    assert request.full_url == image_gen.IMAGES_GENERATIONS_URL


def test_submit_image_generation_missing_url(monkeypatch) -> None:
    opener = mock.Mock()
    opener.open.return_value.__enter__ = lambda self: _fake_response({"data": []})
    opener.open.return_value.__exit__ = lambda *a: None
    monkeypatch.setattr("urllib.request.urlopen", opener.open)

    with pytest.raises(ImageGenError, match="未返回图片 URL"):
        submit_image_generation("key", "seedream-model", "prompt")


def test_download_image_with_retry_succeeds_on_retry(monkeypatch) -> None:
    import urllib.error

    calls = {"n": 0}

    def flaky_open(url, timeout=30):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError("url", 503, "Service Unavailable", None, None)
        response = mock.Mock()
        response.read.return_value = b"image-bytes"
        return mock.MagicMock(
            __enter__=lambda self: response,
            __exit__=lambda *a: None,
        )

    monkeypatch.setattr("urllib.request.urlopen", flaky_open)
    monkeypatch.setattr(image_gen.time, "sleep", lambda s: None)

    data = download_image_with_retry("https://example.com/gen.png", timeout_seconds=30)
    assert data == b"image-bytes"
    assert calls["n"] == 2


def test_download_image_with_retry_times_out(monkeypatch) -> None:
    import urllib.error

    def always_fail(url, timeout=30):
        raise urllib.error.HTTPError("url", 503, "Service Unavailable", None, None)

    counter = [0.0]

    def fake_monotonic():
        counter[0] += 1
        return counter[0]

    monkeypatch.setattr("urllib.request.urlopen", always_fail)
    monkeypatch.setattr(image_gen.time, "sleep", lambda s: None)
    monkeypatch.setattr(image_gen.time, "monotonic", fake_monotonic)

    with pytest.raises(ImageGenError, match="超时"):
        download_image_with_retry("https://example.com/gen.png", timeout_seconds=0.001)


def test_download_image_with_retry_empty_body_retries(monkeypatch) -> None:
    calls = {"n": 0}

    def empty_then_data(url, timeout=30):
        calls["n"] += 1
        response = mock.Mock()
        response.read.return_value = b"" if calls["n"] == 1 else b"ok"
        return mock.MagicMock(
            __enter__=lambda self: response,
            __exit__=lambda *a: None,
        )

    monkeypatch.setattr("urllib.request.urlopen", empty_then_data)
    monkeypatch.setattr(image_gen.time, "sleep", lambda s: None)

    data = download_image_with_retry("https://example.com/gen.png", timeout_seconds=30)
    assert data == b"ok"
