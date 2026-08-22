from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from threading import Event

from PySide6.QtCore import QThread, Signal

from .services.ark_metadata import MetadataError, extract_song_metadata
from .services.converter import (
    ConversionCancelled,
    ConversionRequest,
    run_conversion,
)
from .services.cover import CoverError, normalize_cover, resize_cover_square
from .services.image_gen import (
    ImageGenError,
    download_image_with_retry,
    generate_cover_prompt,
    submit_image_generation,
)
from .services.probe import probe_video

logger = logging.getLogger(__name__)


class ProbeWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, ffprobe_path: Path, video_path: Path) -> None:
        super().__init__()
        self.ffprobe_path = ffprobe_path
        self.video_path = video_path

    def run(self) -> None:
        try:
            self.succeeded.emit(probe_video(self.video_path, self.ffprobe_path))
        except Exception as exc:  # noqa: BLE001 - errors are surfaced through the UI
            logger.exception("Probe failed")
            self.failed.emit(str(exc))


class MetadataWorker(QThread):
    succeeded = Signal(dict)
    failed = Signal(str)

    def __init__(self, api_key: str, model: str, filename: str) -> None:
        super().__init__()
        self.api_key = api_key
        self.model = model
        self.filename = filename

    def run(self) -> None:
        try:
            meta = extract_song_metadata(self.api_key, self.model, self.filename)
            self.succeeded.emit(meta)
        except MetadataError as exc:
            logger.warning("Metadata extraction failed: %s", exc)
            self.failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - errors are surfaced through the UI
            logger.exception("Metadata extraction failed")
            self.failed.emit(str(exc))


class CoverGenerationWorker(QThread):
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        *,
        api_key: str,
        text_model: str,
        image_model: str,
        title: str,
        ffmpeg_path: Path,
    ) -> None:
        super().__init__()
        self.api_key = api_key
        self.text_model = text_model
        self.image_model = image_model
        self.title = title
        self.ffmpeg_path = ffmpeg_path

    def run(self) -> None:
        downloaded: Path | None = None
        try:
            prompt = generate_cover_prompt(self.api_key, self.text_model, self.title)
            logger.info("Generated cover prompt: %s", prompt)

            url = submit_image_generation(self.api_key, self.image_model, prompt)
            logger.info("Image generation submitted, waiting for url: %s", url)

            data = download_image_with_retry(url)
            with tempfile.NamedTemporaryFile(
                prefix="video_mp3_ai_src_",
                suffix=".png",
                delete=False,
            ) as tmp:
                tmp.write(data)
                downloaded = Path(tmp.name)

            resized = resize_cover_square(self.ffmpeg_path, downloaded)
            self.succeeded.emit(str(resized))
        except (ImageGenError, CoverError) as exc:
            logger.warning("Cover generation failed: %s", exc)
            self.failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - errors are surfaced through the UI
            logger.exception("Cover generation failed")
            self.failed.emit(str(exc))
        finally:
            if downloaded is not None:
                downloaded.unlink(missing_ok=True)


class ConversionWorker(QThread):
    progress_changed = Signal(int)
    succeeded = Signal(str)
    failed = Signal(str)
    cancelled = Signal(str)

    def __init__(
        self,
        *,
        ffmpeg_path: Path,
        input_path: Path,
        output_path: Path,
        start_seconds: float,
        end_seconds: float,
        total_duration_seconds: float,
        cover_path: Path | None = None,
        metadata: dict | None = None,
    ) -> None:
        super().__init__()
        self.ffmpeg_path = ffmpeg_path
        self.input_path = input_path
        self.output_path = output_path
        self.start_seconds = start_seconds
        self.end_seconds = end_seconds
        self.total_duration_seconds = total_duration_seconds
        self.cover_path = cover_path
        self.metadata = metadata
        self._cancel_event = Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        normalized_cover: Path | None = None
        try:
            if self.cover_path is not None:
                normalized_cover = normalize_cover(self.ffmpeg_path, self.cover_path)

            request = ConversionRequest(
                input_path=self.input_path,
                output_path=self.output_path,
                start_seconds=self.start_seconds,
                duration_seconds=self.end_seconds - self.start_seconds,
                total_duration_seconds=self.total_duration_seconds,
                cover_path=normalized_cover,
                metadata=self.metadata,
            )
            run_conversion(
                self.ffmpeg_path,
                request,
                on_progress=self.progress_changed.emit,
                should_cancel=self._cancel_event.is_set,
            )
            self.succeeded.emit(str(self.output_path))
        except ConversionCancelled as exc:
            logger.info("Conversion cancelled")
            self.output_path.unlink(missing_ok=True)
            self.cancelled.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - errors are surfaced through the UI
            logger.exception("Conversion failed")
            self.failed.emit(str(exc))
        finally:
            if normalized_cover is not None:
                normalized_cover.unlink(missing_ok=True)
