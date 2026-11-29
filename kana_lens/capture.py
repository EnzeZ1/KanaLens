"""Frozen-screen selection with explicit logical-to-physical coordinate mapping."""
from __future__ import annotations

import math

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QKeyEvent, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .i18n import tr


def crop_image(image: QImage, logical_size: QSize, rect: QRect, language: str = "zh") -> QImage:
    """Convert screen-local Qt DIPs to original image pixels at any DPI scale."""
    bounds = QRect(QPoint(0, 0), logical_size)
    rect = rect.intersected(bounds)
    if image.isNull() or logical_size.isEmpty() or rect.isEmpty():
        raise ValueError(tr(language, "框选区域为空，请重新选择。"))
    sx, sy = image.width() / logical_size.width(), image.height() / logical_size.height()
    left, top = math.floor(rect.x() * sx), math.floor(rect.y() * sy)
    right = min(image.width(), math.ceil((rect.x() + rect.width()) * sx))
    bottom = min(image.height(), math.ceil((rect.y() + rect.height()) * sy))
    result = image.copy(left, top, right - left, bottom - top)
    result.setDevicePixelRatio(1.0)
    if result.isNull():
        raise ValueError(tr(language, "没有截取到画面；请试试游戏的无边框窗口模式。"))
    return result


def image_to_png(image: QImage, language: str = "zh") -> bytes:
    """Keep small glyphs legible, bound upload size, and encode only the crop."""
    image = image.copy()
    image.setDevicePixelRatio(1.0)
    if max(image.width(), image.height()) > 2048:
        image = image.scaled(2048, 2048, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    elif image.height() < 110 and image.width() < 1024:
        image = image.scaled(image.width() * 2, image.height() * 2,
                             Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    data = QByteArray()
    buffer = QBuffer(data)
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, "PNG"):
        raise ValueError(tr(language, "截图编码失败，请重新框选。"))
    buffer.close()
    return bytes(data)


class SelectionOverlay(QWidget):
    selected = Signal(QImage, QPoint)
    cancelled = Signal()

    def __init__(self, image: QImage, screen_geometry: QRect, language: str = "zh") -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.image = image
        self.screen_geometry = screen_geometry
        self.language = language
        self.help_text = tr(language, "按住鼠标左键拖动，框住要查询的日语\n松开即查询 · Esc / 右键取消")
        self.origin: QPoint | None = None
        self.pointer: QPoint | None = None
        self.finished = False
        self.setGeometry(screen_geometry)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _selection(self) -> QRect:
        if self.origin is None or self.pointer is None or self.pointer == self.origin:
            return QRect()
        # QRect's inclusive edge convention makes normalizing a negative
        # width subtly asymmetric. Sort the endpoints before construction.
        top_left = QPoint(min(self.origin.x(), self.pointer.x()),
                          min(self.origin.y(), self.pointer.y()))
        bottom_right = QPoint(max(self.origin.x(), self.pointer.x()),
                              max(self.origin.y(), self.pointer.y()))
        return QRect(top_left, bottom_right).intersected(self.rect())

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.drawImage(self.rect(), self.image)
        painter.fillRect(self.rect(), QColor(8, 16, 18, 145))
        selection = self._selection()
        if not selection.isEmpty():
            painter.save()
            painter.setClipRect(selection)
            painter.drawImage(self.rect(), self.image)
            painter.restore()
            painter.setPen(QPen(QColor("#67e3c4"), 2))
            painter.drawRect(selection.adjusted(0, 0, -1, -1))
        help_width = min(580, self.width() - 32)
        help_rect = QRect((self.width() - help_width) // 2, 22, help_width, 72)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(18, 33, 37, 235))
        painter.drawRoundedRect(help_rect, 14, 14)
        painter.setPen(QColor("#ffffff"))
        font = QFont(self.font())
        font.setPointSize(11)
        painter.setFont(font)
        painter.drawText(help_rect, Qt.AlignmentFlag.AlignCenter,
                         self.help_text)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self._cancel()
        elif event.button() == Qt.MouseButton.LeftButton:
            self.origin = event.position().toPoint()
            self.pointer = self.origin
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.origin is not None:
            self.pointer = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.finished or self.origin is None:
            return
        self.pointer = event.position().toPoint()
        rect = self._selection()
        if rect.width() < 8 or rect.height() < 8:
            self.origin = None
            self.pointer = None
            self.update()
            return
        crop = crop_image(self.image, self.size(), rect, language=self.language)
        anchor = self.screen_geometry.topLeft() + rect.bottomRight()
        self.finished = True
        self.hide()
        self.selected.emit(crop, anchor)
        self.close()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
        else:
            super().keyPressEvent(event)

    def _cancel(self) -> None:
        if not self.finished:
            self.finished = True
            self.hide()
            self.cancelled.emit()
            self.close()

    def closeEvent(self, event) -> None:
        if not self.finished:
            self.finished = True
            self.cancelled.emit()
        event.accept()
