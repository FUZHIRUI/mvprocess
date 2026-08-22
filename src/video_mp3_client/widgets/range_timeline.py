from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget


class RangeTimeline(QWidget):
    positionChanged = Signal(float)
    rangeChanged = Signal(float, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._duration = 0.0
        self._position = 0.0
        self._start = 0.0
        self._end = 0.0
        self._active_handle: str | None = None
        self._margin = 18
        self._min_gap = 0.05

        self.setMinimumHeight(58)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    @property
    def duration(self) -> float:
        return self._duration

    @property
    def start_seconds(self) -> float:
        return self._start

    @property
    def end_seconds(self) -> float:
        return self._end

    @property
    def is_scrubbing(self) -> bool:
        """是否正在拖动播放头（拖动定位）。"""
        return self._active_handle == "playhead"

    def set_duration(self, duration_seconds: float) -> None:
        self._duration = max(0.0, duration_seconds)
        self._position = 0.0
        self._start = 0.0
        self._end = self._duration
        self.update()
        self.rangeChanged.emit(self._start, self._end)

    def set_position(self, position_seconds: float) -> None:
        self._position = self._clamp(position_seconds)
        self.update()

    def set_range(self, start_seconds: float, end_seconds: float) -> None:
        if self._duration <= 0:
            return
        start = self._clamp(start_seconds)
        end = self._clamp(end_seconds)
        if end - start < self._min_gap:
            end = min(self._duration, start + self._min_gap)
            start = max(0.0, end - self._min_gap)
        self._start = start
        self._end = end
        self.update()
        self.rangeChanged.emit(self._start, self._end)

    def paintEvent(self, event) -> None:  # noqa: ANN001 - Qt signature
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        track = self._track_rect()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#D6DEE8"))
        painter.drawRoundedRect(track, 4, 4)

        if self._duration > 0:
            selected = QRectF(
                self._seconds_to_x(self._start),
                track.y(),
                self._seconds_to_x(self._end) - self._seconds_to_x(self._start),
                track.height(),
            )
            painter.setBrush(QColor("#3B82F6"))
            painter.drawRoundedRect(selected, 4, 4)

            progress = QRectF(
                track.x(),
                track.y(),
                max(0.0, self._seconds_to_x(self._position) - track.x()),
                track.height(),
            )
            painter.setBrush(QColor(59, 130, 246, 80))
            painter.drawRoundedRect(progress, 4, 4)

            self._draw_handle(painter, self._seconds_to_x(self._start), QColor("#2563EB"))
            self._draw_handle(painter, self._seconds_to_x(self._end), QColor("#2563EB"))
            self._draw_playhead(painter, self._seconds_to_x(self._position))

        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._duration <= 0:
            return
        x = event.position().x()
        self._active_handle = self._hit_test(x)
        self._apply_drag(x)
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._active_handle is None:
            return
        self._apply_drag(event.position().x())
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._active_handle = None
            event.accept()

    def _track_rect(self) -> QRectF:
        width = max(1, self.width() - self._margin * 2)
        y = self.height() / 2 - 4
        return QRectF(self._margin, y, width, 8)

    def _clamp(self, seconds: float) -> float:
        return min(self._duration, max(0.0, seconds))

    def _seconds_to_x(self, seconds: float) -> float:
        track = self._track_rect()
        if self._duration <= 0:
            return track.x()
        return track.x() + (self._clamp(seconds) / self._duration) * track.width()

    def _x_to_seconds(self, x: float) -> float:
        track = self._track_rect()
        ratio = (x - track.x()) / track.width()
        return self._clamp(ratio * self._duration)

    def _hit_test(self, x: float) -> str:
        handles = {
            "start": self._seconds_to_x(self._start),
            "end": self._seconds_to_x(self._end),
            "playhead": self._seconds_to_x(self._position),
        }
        closest = min(handles, key=lambda key: abs(handles[key] - x))
        if abs(handles[closest] - x) <= 12:
            return closest
        return "playhead"

    def _apply_drag(self, x: float) -> None:
        seconds = self._x_to_seconds(x)
        if self._active_handle == "start":
            self._start = min(seconds, self._end - self._min_gap)
            self.rangeChanged.emit(self._start, self._end)
        elif self._active_handle == "end":
            self._end = max(seconds, self._start + self._min_gap)
            self.rangeChanged.emit(self._start, self._end)
        else:
            self._position = seconds
            self.positionChanged.emit(self._position)
        self.update()

    def _draw_handle(self, painter: QPainter, x: float, color: QColor) -> None:
        track = self._track_rect()
        painter.setPen(QPen(QColor("#FFFFFF"), 2))
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(x - 5, track.y() - 10, 10, 28), 4, 4)

    def _draw_playhead(self, painter: QPainter, x: float) -> None:
        track = self._track_rect()
        painter.setPen(QPen(QColor("#111827"), 2))
        painter.drawLine(int(x), int(track.y() - 14), int(x), int(track.y() + track.height() + 14))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#111827"))
        painter.drawEllipse(QRectF(x - 5, track.y() - 20, 10, 10))
