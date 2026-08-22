from __future__ import annotations

import logging
import os
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices, QDragEnterEvent, QDropEvent, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import APP_DISPLAY_NAME
from .services.ffmpeg_locator import FFmpegPaths, find_ffmpeg
from .services.probe import VideoInfo
from .services.range_validation import validate_clip_range
from .services.settings import AppSettings, load_settings, save_settings
from .services.time_utils import format_timestamp, parse_timestamp
from .widgets.range_timeline import RangeTimeline
from .worker import (
    ConversionWorker,
    CoverGenerationWorker,
    MetadataWorker,
    ProbeWorker,
)

logger = logging.getLogger(__name__)

VIDEO_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".webm",
    ".flv",
    ".wmv",
    ".m4v",
    ".ts",
    ".mpg",
    ".mpeg",
}

VIDEO_FILTER = "视频文件 (*.mp4 *.mov *.mkv *.avi *.webm *.flv *.wmv *.m4v *.ts *.mpg *.mpeg);;所有文件 (*.*)"
COVER_FILTER = "图片文件 (*.jpg *.jpeg *.png *.webp *.bmp);;所有文件 (*.*)"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.resize(1040, 720)
        self.setAcceptDrops(True)

        self.ffmpeg_paths: FFmpegPaths | None = find_ffmpeg()
        self.video_path: Path | None = None
        self.video_info: VideoInfo | None = None
        self.cover_path: Path | None = None
        self.last_output_path: Path | None = None
        self.meta_info: dict | None = None
        self.settings: AppSettings = load_settings()
        self._probe_worker: ProbeWorker | None = None
        self._metadata_worker: MetadataWorker | None = None
        self._conversion_worker: ConversionWorker | None = None
        self._cover_worker: CoverGenerationWorker | None = None
        self._generated_cover_path: Path | None = None
        self._song_title: str | None = None

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)

        self._build_ui()
        self._connect_signals()
        self._apply_style()
        self._update_ready_state()

        if self.ffmpeg_paths is None:
            self.status_label.setText("未找到 FFmpeg，请将 ffmpeg.exe 和 ffprobe.exe 放到 tools/ffmpeg/bin。")
        else:
            logger.info("FFmpeg: %s", self.ffmpeg_paths.ffmpeg)
            logger.info("FFprobe: %s", self.ffmpeg_paths.ffprobe)

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)
        self.setCentralWidget(central)

        top_row = QHBoxLayout()
        self.open_button = QPushButton("打开视频")
        self.ai_settings_button = QPushButton("AI 设置")
        self.file_label = QLabel("未选择视频")
        self.file_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.file_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        top_row.addWidget(self.open_button)
        top_row.addWidget(self.file_label, 1)
        top_row.addWidget(self.ai_settings_button)
        root.addLayout(top_row)

        self.video_widget = QVideoWidget()
        self.video_widget.setMinimumHeight(320)
        self.video_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.player.setVideoOutput(self.video_widget)
        root.addWidget(self.video_widget, 1)

        self.timeline = RangeTimeline()
        root.addWidget(self.timeline)

        time_row = QHBoxLayout()
        self.play_button = QPushButton("播放")
        self.position_edit = QLineEdit("00:00:00.000")
        self.position_edit.setFixedWidth(120)
        self.position_edit.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.position_edit.setToolTip("当前播放位置，可输入时间（如 1:03.706）后回车跳转")
        self.start_label = QLabel("开始 00:00:00.000")
        self.end_label = QLabel("结束 00:00:00.000")
        self.duration_label = QLabel("总时长 00:00:00.000")
        time_row.addWidget(self.play_button)
        time_row.addWidget(QLabel("当前位置"))
        time_row.addWidget(self.position_edit)
        time_row.addStretch(1)
        time_row.addWidget(self.start_label)
        time_row.addWidget(self.end_label)
        time_row.addWidget(self.duration_label)
        root.addLayout(time_row)

        meta_row = QHBoxLayout()
        self.extract_meta_button = QPushButton("AI 提取元数据")
        self.ai_cover_button = QPushButton("AI 生成封面")
        self.ai_cover_button.setEnabled(False)
        self.ai_cover_button.setToolTip("需先完成“AI 提取元数据”，并在“AI 设置”中配置生图模型")
        self.meta_label = QLabel("元数据：未提取")
        self.meta_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.meta_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        meta_row.addWidget(self.extract_meta_button)
        meta_row.addWidget(self.ai_cover_button)
        meta_row.addWidget(self.meta_label, 1)
        root.addLayout(meta_row)

        form = QGridLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(10)

        self.output_edit = QLineEdit()
        self.output_button = QPushButton("选择输出")
        form.addWidget(QLabel("输出文件"), 0, 0)
        form.addWidget(self.output_edit, 0, 1)
        form.addWidget(self.output_button, 0, 2)

        cover_row = QHBoxLayout()
        self.cover_preview = QLabel("无封面")
        self.cover_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_preview.setFixedSize(84, 84)
        self.cover_button = QPushButton("选择封面")
        self.clear_cover_button = QPushButton("清除封面")
        cover_row.addWidget(self.cover_preview)
        cover_row.addWidget(self.cover_button)
        cover_row.addWidget(self.clear_cover_button)
        cover_row.addStretch(1)
        form.addWidget(QLabel("音频封面"), 1, 0)
        form.addLayout(cover_row, 1, 1, 1, 2)
        root.addLayout(form)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        root.addWidget(divider)

        action_row = QHBoxLayout()
        self.convert_button = QPushButton("转换为 MP3")
        self.cancel_button = QPushButton("取消")
        self.open_folder_button = QPushButton("打开所在文件夹")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.status_label = QLabel("请选择视频文件")
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        action_row.addWidget(self.convert_button)
        action_row.addWidget(self.cancel_button)
        action_row.addWidget(self.open_folder_button)
        action_row.addWidget(self.progress_bar, 1)
        root.addLayout(action_row)
        root.addWidget(self.status_label)

    def _connect_signals(self) -> None:
        self.open_button.clicked.connect(self._select_video)
        self.ai_settings_button.clicked.connect(self._open_settings_dialog)
        self.extract_meta_button.clicked.connect(self._extract_metadata)
        self.ai_cover_button.clicked.connect(self._generate_cover_clicked)
        self.output_button.clicked.connect(self._select_output)
        self.cover_button.clicked.connect(self._select_cover)
        self.clear_cover_button.clicked.connect(self._clear_cover)
        self.convert_button.clicked.connect(self._start_conversion)
        self.cancel_button.clicked.connect(self._cancel_conversion)
        self.open_folder_button.clicked.connect(self._open_output_folder)
        self.play_button.clicked.connect(self._toggle_playback)

        self.player.positionChanged.connect(self._on_player_position_changed)
        self.player.playbackStateChanged.connect(self._on_playback_state_changed)
        self.position_edit.returnPressed.connect(self._on_position_edited)
        self.timeline.positionChanged.connect(self._on_timeline_position_changed)
        self.timeline.rangeChanged.connect(self._on_timeline_range_changed)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow { background: #F8FAFC; color: #111827; }
            QVideoWidget { background: #0F172A; border-radius: 6px; }
            QPushButton {
                background: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 7px 12px;
            }
            QPushButton:hover { background: #F1F5F9; }
            QPushButton:disabled { color: #94A3B8; background: #F8FAFC; }
            QLineEdit {
                background: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 7px 9px;
            }
            QLabel { color: #111827; }
            QProgressBar {
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                background: #FFFFFF;
                min-height: 18px;
                text-align: center;
            }
            QProgressBar::chunk {
                background: #2563EB;
                border-radius: 5px;
            }
            """
        )
        self.cover_preview.setStyleSheet(
            "background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 6px; color: #64748B;"
        )

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._event_has_video_file(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if self._is_supported_video(path):
                self._load_video(path)
                event.acceptProposedAction()
                return
        event.ignore()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._conversion_worker is not None and self._conversion_worker.isRunning():
            response = QMessageBox.question(
                self,
                "正在转换",
                "转换仍在进行，是否取消并退出？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if response != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._conversion_worker.cancel()
            self._conversion_worker.wait(5000)
        self._cleanup_generated_cover()
        event.accept()

    def _event_has_video_file(self, event: QDragEnterEvent) -> bool:
        return any(self._is_supported_video(Path(url.toLocalFile())) for url in event.mimeData().urls())

    def _is_supported_video(self, path: Path) -> bool:
        return path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS

    def _ensure_ffmpeg(self) -> bool:
        self.ffmpeg_paths = find_ffmpeg()
        if self.ffmpeg_paths is None:
            QMessageBox.warning(
                self,
                "缺少 FFmpeg",
                "未找到 ffmpeg/ffprobe。请将 ffmpeg.exe 和 ffprobe.exe 放到 tools/ffmpeg/bin，或加入系统 PATH。",
            )
            self.status_label.setText("未找到 FFmpeg，无法读取和转换视频。")
            return False
        return True

    def _select_video(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(self, "选择视频", "", VIDEO_FILTER)
        if file_name:
            self._load_video(Path(file_name))

    def _load_video(self, path: Path) -> None:
        if not self._is_supported_video(path):
            QMessageBox.warning(self, "不支持的文件", "请选择常见视频格式文件。")
            return
        if not self._ensure_ffmpeg() or self.ffmpeg_paths is None:
            return

        logger.info("Loading video: %s", path)
        self.video_path = path
        self.video_info = None
        self.meta_info = None
        self._song_title = None
        if self._generated_cover_path is not None:
            self.cover_path = None
            self.cover_preview.clear()
            self.cover_preview.setText("无封面")
            self._cleanup_generated_cover()
        self.meta_label.setText("元数据：未提取")
        self.file_label.setText(str(path))
        self.status_label.setText("正在读取视频信息...")
        self.convert_button.setEnabled(False)
        self.progress_bar.setValue(0)
        self.player.stop()
        self.player.setSource(QUrl.fromLocalFile(str(path)))

        self._probe_worker = ProbeWorker(self.ffmpeg_paths.ffprobe, path)
        self._probe_worker.succeeded.connect(self._on_probe_succeeded)
        self._probe_worker.failed.connect(self._on_probe_failed)
        self._probe_worker.finished.connect(self._clear_probe_worker)
        self._probe_worker.start()

    def _on_probe_succeeded(self, info: VideoInfo) -> None:
        logger.info("Video probed: duration=%s has_audio=%s", info.duration_seconds, info.has_audio)
        self.video_info = info
        self.timeline.set_duration(info.duration_seconds)
        self.duration_label.setText(f"总时长 {format_timestamp(info.duration_seconds)}")
        self.position_edit.setText("00:00:00.000")
        if self.video_path is not None:
            self.output_edit.setText(str(self.video_path.with_suffix(".mp3")))

        if not info.has_audio:
            self.status_label.setText("该视频没有可转换的音频流。")
            QMessageBox.warning(self, "没有音频流", "该视频没有可转换的音频流。")
        else:
            codec = f"，音频编码 {info.audio_codec}" if info.audio_codec else ""
            self.status_label.setText(f"视频已载入，格式 {info.format_name}{codec}。")
        self._update_ready_state()

    def _on_probe_failed(self, message: str) -> None:
        self.video_info = None
        self.status_label.setText(message)
        QMessageBox.warning(self, "读取失败", message)
        self._update_ready_state()

    def _clear_probe_worker(self) -> None:
        self._probe_worker = None

    def _select_output(self) -> None:
        default_path = self.output_edit.text().strip()
        if not default_path and self.video_path is not None:
            default_path = str(self.video_path.with_suffix(".mp3"))
        file_name, _ = QFileDialog.getSaveFileName(self, "选择输出文件", default_path, "MP3 音频 (*.mp3)")
        if file_name:
            output_path = Path(file_name)
            if output_path.suffix.lower() != ".mp3":
                output_path = output_path.with_suffix(".mp3")
            self.output_edit.setText(str(output_path))

    def _select_cover(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(self, "选择封面图片", "", COVER_FILTER)
        if not file_name:
            return
        self.cover_path = Path(file_name)
        pixmap = QPixmap(str(self.cover_path))
        if pixmap.isNull():
            QMessageBox.warning(self, "封面无效", "该图片无法作为封面预览。")
            self.cover_path = None
            return
        self.cover_preview.setPixmap(
            pixmap.scaled(
                self.cover_preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.status_label.setText(f"已选择封面：{self.cover_path.name}")

    def _clear_cover(self) -> None:
        self.cover_path = None
        self.cover_preview.clear()
        self.cover_preview.setText("无封面")
        self._cleanup_generated_cover()

    def _open_settings_dialog(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("AI 设置")
        dialog.setModal(True)

        api_key_edit = QLineEdit(self.settings.ark_api_key)
        api_key_edit.setPlaceholderText("ARK API Key")
        api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        model_edit = QLineEdit(self.settings.ark_model)
        model_edit.setPlaceholderText("如 doubao-seed-2-1-pro-260628")
        image_model_edit = QLineEdit(self.settings.ark_image_model)
        image_model_edit.setPlaceholderText("如 doubao-seedream-5-0-pro-260628，留空则不自动生成封面")

        form = QFormLayout(dialog)
        form.addRow("ARK API Key", api_key_edit)
        form.addRow("ARK 模型", model_edit)
        form.addRow("生图模型", image_model_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        form.addRow(buttons)

        def on_accepted() -> None:
            self.settings.ark_api_key = api_key_edit.text().strip()
            self.settings.ark_model = model_edit.text().strip()
            self.settings.ark_image_model = image_model_edit.text().strip()
            save_settings(self.settings)
            self.status_label.setText("AI 设置已保存")

        buttons.accepted.connect(on_accepted)
        buttons.rejected.connect(dialog.reject)
        dialog.exec()

    def _extract_metadata(self) -> None:
        if self.video_path is None or self.video_info is None:
            QMessageBox.warning(self, "未选择视频", "请先选择并载入一个视频。")
            return
        if not self.settings.ark_api_key or not self.settings.ark_model:
            QMessageBox.warning(
                self,
                "缺少 AI 设置",
                "请先点击右上角“AI 设置”填写 ARK API Key 和模型名称。",
            )
            return
        if self._metadata_worker is not None and self._metadata_worker.isRunning():
            return

        self.extract_meta_button.setEnabled(False)
        self.status_label.setText("正在通过 AI 提取元数据...")
        self._metadata_worker = MetadataWorker(
            api_key=self.settings.ark_api_key,
            model=self.settings.ark_model,
            filename=self.video_path.name,
        )
        self._metadata_worker.succeeded.connect(self._on_metadata_succeeded)
        self._metadata_worker.failed.connect(self._on_metadata_failed)
        self._metadata_worker.finished.connect(self._clear_metadata_worker)
        self._metadata_worker.start()

    def _on_metadata_succeeded(self, meta: dict) -> None:
        self.meta_info = meta
        parts = [meta.get(k) for k in ("title", "artist", "album") if meta.get(k)]
        year = meta.get("date")
        if year:
            parts.append(f"({year})")
        text = "、".join(parts)
        self.meta_label.setText(f"元数据：{text}" if text else "元数据：（空）")
        self.status_label.setText("AI 元数据提取完成，转换时将写入 MP3 标签并按歌名命名。")

        title = meta.get("title") or ""
        self._song_title = title or None
        if title and self.video_path is not None:
            safe = lambda s: s.replace("/", "／").replace("\\", "＼").replace(":", "：").replace("*", "＊")
            self.output_edit.setText(str(self.video_path.parent / f"{safe(title)}.mp3"))
        self._update_ready_state()

    def _generate_cover_clicked(self) -> None:
        if not self._song_title:
            QMessageBox.warning(self, "缺少歌名", "请先点击“AI 提取元数据”获取歌名。")
            return
        if not self.settings.ark_image_model:
            QMessageBox.warning(self, "缺少生图模型", "请在“AI 设置”中填写生图模型后再生成封面。")
            return
        self._start_cover_generation(self._song_title)

    def _start_cover_generation(self, title: str) -> None:
        if not title or not self.settings.ark_image_model:
            return
        if not self.settings.ark_api_key:
            return
        if self._cover_worker is not None and self._cover_worker.isRunning():
            return
        if self.ffmpeg_paths is None:
            return

        self.status_label.setText(f"正在根据歌名《{title}》生成 AI 封面...")
        self._cover_worker = CoverGenerationWorker(
            api_key=self.settings.ark_api_key,
            text_model=self.settings.ark_model,
            image_model=self.settings.ark_image_model,
            title=title,
            ffmpeg_path=self.ffmpeg_paths.ffmpeg,
        )
        self._cover_worker.succeeded.connect(self._on_cover_generated)
        self._cover_worker.failed.connect(self._on_cover_generation_failed)
        self._cover_worker.finished.connect(self._clear_cover_worker)
        self._cover_worker.start()

    def _on_cover_generated(self, cover_path: str) -> None:
        self._cleanup_generated_cover()
        self._generated_cover_path = Path(cover_path)
        self.cover_path = self._generated_cover_path
        pixmap = QPixmap(str(self.cover_path))
        if pixmap.isNull():
            self.status_label.setText("AI 封面已生成，但预览失败，仍将用于 MP3 封面。")
            return
        self.cover_preview.setPixmap(
            pixmap.scaled(
                self.cover_preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.status_label.setText("AI 封面生成完成，已作为 MP3 封面。")

    def _on_cover_generation_failed(self, message: str) -> None:
        self.status_label.setText(f"AI 封面生成失败（{message}），可手动选择封面。")

    def _clear_cover_worker(self) -> None:
        self._cover_worker = None

    def _cleanup_generated_cover(self) -> None:
        if self._generated_cover_path is not None:
            self._generated_cover_path.unlink(missing_ok=True)
            self._generated_cover_path = None

    def _on_metadata_failed(self, message: str) -> None:
        self.meta_info = None
        self.status_label.setText("AI 元数据提取失败")
        QMessageBox.warning(self, "AI 提取失败", message)

    def _clear_metadata_worker(self) -> None:
        self._metadata_worker = None
        self._update_ready_state()

    def _toggle_playback(self) -> None:
        if self.video_path is None:
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _on_playback_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        self.play_button.setText("暂停" if state == QMediaPlayer.PlaybackState.PlayingState else "播放")

    def _on_player_position_changed(self, position_ms: int) -> None:
        # 拖动播放头定位时忽略播放器的位置更新，避免播放头被拉回播放时序。
        if self.timeline.is_scrubbing:
            return
        seconds = position_ms / 1000
        self.timeline.set_position(seconds)
        self._update_position_edit(seconds)

    def _update_position_edit(self, seconds: float) -> None:
        # 用户正在输入时间时不要覆盖输入内容
        if self.position_edit.hasFocus():
            return
        self.position_edit.setText(format_timestamp(seconds))

    def _on_position_edited(self) -> None:
        if self.video_path is None or self.video_info is None:
            return
        try:
            seconds = parse_timestamp(self.position_edit.text())
        except ValueError as exc:
            self.status_label.setText(f"时间格式无效：{exc}")
            return
        seconds = min(seconds, self.video_info.duration_seconds)
        self._seek_to(seconds)

    def _on_timeline_position_changed(self, seconds: float) -> None:
        self._seek_to(seconds)

    def _seek_to(self, seconds: float) -> None:
        self.player.setPosition(int(seconds * 1000))
        self.timeline.set_position(seconds)
        self._update_position_edit(seconds)

    def _on_timeline_range_changed(self, start_seconds: float, end_seconds: float) -> None:
        self.start_label.setText(f"开始 {format_timestamp(start_seconds)}")
        self.end_label.setText(f"结束 {format_timestamp(end_seconds)}")

    def _start_conversion(self) -> None:
        if self.video_path is None or self.video_info is None:
            QMessageBox.warning(self, "未选择视频", "请先选择一个带音频流的视频文件。")
            return
        if not self.video_info.has_audio:
            QMessageBox.warning(self, "没有音频流", "该视频没有可转换的音频流。")
            return
        if not self._ensure_ffmpeg() or self.ffmpeg_paths is None:
            return

        output_text = self.output_edit.text().strip()
        if not output_text:
            QMessageBox.warning(self, "缺少输出文件", "请选择输出 MP3 文件路径。")
            return
        output_path = Path(output_text)
        if output_path.suffix.lower() != ".mp3":
            output_path = output_path.with_suffix(".mp3")
            self.output_edit.setText(str(output_path))

        if not output_path.parent.exists():
            QMessageBox.warning(self, "输出目录不存在", "请选择一个已存在的输出目录。")
            return
        if not os.access(output_path.parent, os.W_OK):
            QMessageBox.warning(self, "输出目录不可写", "当前输出目录不可写。")
            return

        try:
            clip_range = validate_clip_range(
                self.timeline.start_seconds,
                self.timeline.end_seconds,
                self.video_info.duration_seconds,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "时间范围无效", str(exc))
            return

        if output_path.exists():
            response = QMessageBox.question(
                self,
                "覆盖文件",
                f"{output_path.name} 已存在，是否覆盖？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if response != QMessageBox.StandardButton.Yes:
                return

        self.last_output_path = output_path
        self.progress_bar.setValue(0)
        self.status_label.setText("正在转换...")
        logger.info("Starting conversion: %s -> %s (metadata=%s)", self.video_path, output_path, self.meta_info)
        self._set_busy(True)

        self._conversion_worker = ConversionWorker(
            ffmpeg_path=self.ffmpeg_paths.ffmpeg,
            input_path=self.video_path,
            output_path=output_path,
            start_seconds=clip_range.start_seconds,
            end_seconds=clip_range.end_seconds,
            total_duration_seconds=self.video_info.duration_seconds,
            cover_path=self.cover_path,
            metadata=self.meta_info,
        )
        self._conversion_worker.progress_changed.connect(self.progress_bar.setValue)
        self._conversion_worker.succeeded.connect(self._on_conversion_succeeded)
        self._conversion_worker.failed.connect(self._on_conversion_failed)
        self._conversion_worker.cancelled.connect(self._on_conversion_cancelled)
        self._conversion_worker.finished.connect(self._clear_conversion_worker)
        self._conversion_worker.start()

    def _cancel_conversion(self) -> None:
        if self._conversion_worker is not None and self._conversion_worker.isRunning():
            self.status_label.setText("正在取消转换...")
            self._conversion_worker.cancel()

    def _on_conversion_succeeded(self, output_path: str) -> None:
        self.progress_bar.setValue(100)
        self.status_label.setText(f"转换完成：{output_path}")
        self.last_output_path = Path(output_path)
        self._cleanup_after_conversion()
        self._set_busy(False)
        QMessageBox.information(self, "转换完成", f"MP3 已生成：\n{output_path}")

    def _on_conversion_failed(self, message: str) -> None:
        self.status_label.setText("转换失败")
        self._cleanup_after_conversion()
        self._set_busy(False)
        QMessageBox.warning(self, "转换失败", message)

    def _on_conversion_cancelled(self, message: str) -> None:
        self.progress_bar.setValue(0)
        self.status_label.setText(message)
        self._cleanup_after_conversion()
        self._set_busy(False)

    def _cleanup_after_conversion(self) -> None:
        """转换结束后清理临时 AI 封面缓存，避免残留临时文件。"""
        if self._generated_cover_path is not None:
            self.cover_path = None
            self.cover_preview.clear()
            self.cover_preview.setText("无封面")
            self._cleanup_generated_cover()

    def _clear_conversion_worker(self) -> None:
        self._conversion_worker = None
        self._update_ready_state()

    def _open_output_folder(self) -> None:
        if self.last_output_path is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_output_path.parent)))

    def _set_busy(self, busy: bool) -> None:
        self.open_button.setEnabled(not busy)
        self.output_edit.setEnabled(not busy)
        self.output_button.setEnabled(not busy)
        self.cover_button.setEnabled(not busy)
        self.clear_cover_button.setEnabled(not busy)
        self.timeline.setEnabled(not busy)
        self.extract_meta_button.setEnabled((not busy) and self.video_info is not None)
        self.ai_cover_button.setEnabled((not busy) and self._song_title is not None and bool(self.settings.ark_image_model))
        self.convert_button.setEnabled(False if busy else self._can_convert())
        self.cancel_button.setEnabled(busy)
        self.open_folder_button.setEnabled((not busy) and self.last_output_path is not None)

    def _can_convert(self) -> bool:
        return self.video_info is not None and self.video_info.has_audio

    def _update_ready_state(self) -> None:
        busy = self._conversion_worker is not None and self._conversion_worker.isRunning()
        if busy:
            return
        self.convert_button.setEnabled(self._can_convert())
        self.cancel_button.setEnabled(False)
        self.open_folder_button.setEnabled(self.last_output_path is not None)
        self.play_button.setEnabled(self.video_path is not None)
        self.ai_cover_button.setEnabled(self._song_title is not None and bool(self.settings.ark_image_model))
        self.position_edit.setEnabled(self.video_path is not None)
        self.timeline.setEnabled(self.video_info is not None)
        self.extract_meta_button.setEnabled(self.video_info is not None)
