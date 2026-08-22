from video_mp3_client.services import settings
from video_mp3_client.services.settings import AppSettings, load_settings, save_settings


def test_settings_roundtrip(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "settings.json")

    save_settings(AppSettings(ark_api_key="key-123", ark_model="doubao-test-1"))

    loaded = load_settings()
    assert loaded.ark_api_key == "key-123"
    assert loaded.ark_model == "doubao-test-1"


def test_load_settings_missing_file_returns_defaults(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "nope.json")

    loaded = load_settings()
    assert loaded == AppSettings()
