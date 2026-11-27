"""思考中的小气泡（头旁三个点逐个亮）。独立的点穿小窗，不受主窗口遮罩裁剪。

形状和位置照 tools/work_motion_preview.draw_thinking：下面的坐标以 260 高的人物为基准，
原点在头顶中心，画在头右侧；mirrored（鼓右脸颊、诗音在屏幕左半边）时翻到左侧。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from shion.work_motion import THINK_DOT_COUNT

BASE_FIGURE = 260
LEFT, TOP = 92, 26                     # 小窗左上角相对头顶中心
WIDTH, HEIGHT = 68, 44
TAIL = ((94, 63, 99, 68), (100, 55, 107, 62))
CLOUD = (108, 28, 124 + 11 * THINK_DOT_COUNT, 57)
CLOUD_RADIUS = 11
DOT_X, DOT_STEP, DOT_Y, DOT_R = 121, 11, 42, 2


class ThinkingDots(QWidget):
    def __init__(self, pet):
        super().__init__(pet)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowTransparentForInput
                            | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.dots = 0
        self.mirrored = False
        self.scale = 1.0

    def place(self, head_top: QPoint, scale: float, mirrored: bool) -> None:
        """head_top：人物头顶中心（全局坐标）；scale：人物高度 / 260。"""
        if (scale, mirrored) != (self.scale, self.mirrored):
            self.scale, self.mirrored = scale, mirrored
            self.update()
        self.setFixedSize(math.ceil(WIDTH * scale), math.ceil(HEIGHT * scale))
        x = -(LEFT + WIDTH) if mirrored else LEFT
        self.move(head_top.x() + round(x * scale), head_top.y() + round(TOP * scale))

    def show_dots(self, dots: int) -> None:
        if dots != self.dots:
            self.dots = dots
            self.update()
        self.setVisible(dots > 0 and self.parentWidget().isVisible())

    def _rect(self, x0: float, y0: float, x1: float, y1: float) -> QRectF:
        """基准坐标 → 小窗内坐标。"""
        if self.mirrored:
            x0, x1 = -x1 + LEFT + WIDTH, -x0 + LEFT + WIDTH
        else:
            x0, x1 = x0 - LEFT, x1 - LEFT
        k = self.scale
        return QRectF(x0 * k, (y0 - TOP) * k, (x1 - x0) * k, (y1 - y0) * k)

    def draw(self, painter: QPainter) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#DFCCC2"))
        for circle in TAIL:
            painter.drawEllipse(self._rect(*circle))
        painter.setPen(QPen(QColor("#DCC8BB"), self.scale))
        painter.setBrush(QColor("#FFFFFF"))
        radius = CLOUD_RADIUS * self.scale
        painter.drawRoundedRect(self._rect(*CLOUD), radius, radius)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#88596B"))
        for i in range(self.dots):
            # 点的顺序不镜像：两侧都从左往右亮
            index = THINK_DOT_COUNT - 1 - i if self.mirrored else i
            x = DOT_X + index * DOT_STEP
            painter.drawEllipse(self._rect(x - DOT_R, DOT_Y - DOT_R, x + DOT_R, DOT_Y + DOT_R))
        painter.restore()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        self.draw(painter)
        painter.end()
