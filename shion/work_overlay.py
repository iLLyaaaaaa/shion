"""工作时的思考气泡：圆气泡里放道具，或三个点逐个亮。独立的点穿小窗，不受主窗口遮罩裁剪。

坐标以 260 高的人物为基准，原点在静止时的头顶中心；气泡总在远离屏幕边缘的一侧。
side 是诗音鼓脸颊的一侧："left"（在屏幕右半边）时气泡在头左；"right"（在屏幕左半边）时
气泡在头右。两侧同一高度、基本镜像；头右有花饰，所以那一侧稍微靠外、尾巴角度略有不同。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from shion.work_motion import Motion
from v3proto.render import DEFAULT_RIG

BASE_FIGURE = 260
# x 正方向指“远离屏幕边缘”（side == "left" 时朝头左，side == "right" 时朝头右），y 向下。
BUBBLE_R = 26                       # 大气泡半径
PROP_SIZE = 32                      # 道具长边
BUBBLE_FAR = (98, 32)               # 没有花饰的一侧（side == "left"，气泡在头左）
BUBBLE_FLOWER = (102, 32)           # 花饰一侧（side == "right"，气泡在头右）
# 小泡泡指向的点（只用来定尾巴方向）。三个圆在各种头姿下都不碰人物轮廓（tests/test_work_overlay.py）
TAIL_FROM = {BUBBLE_FAR: (85.64, 70.04), BUBBLE_FLOWER: (95.05, 71.39)}
# 两个小泡泡：(半径, 与大气泡边缘的间距)，沿圆心 → 指向点排开；彼此和大气泡之间都留缝，粗描边不粘连
TAIL = ((4.6, 4.5), (3.0, 17.5))
BUBBLE_FILL, BUBBLE_LINE, BUBBLE_LINE_WIDTH = "#FFFFFF", "#A96F6E", 3.0   # 玫瑰棕
DOT_COLOR, DOT_R, DOT_STEP = "#88596B", 3.4, 18.7   # 三点横排在气泡圆心，分量和道具差不多
PAD = BUBBLE_LINE_WIDTH / 2 + 1.5   # 小窗在气泡外框外多留的边（描边、抗锯齿）

PROPS_DIR = DEFAULT_RIG.parent / "props"


def prop_path(name: str):
    return PROPS_DIR / f"{name}.png"


def placement(side: str):
    """(圆心, 头侧点, 方向)。方向 +1：基准 x 朝右；side == "left" 时气泡在头左。"""
    center = BUBBLE_FAR if side == "left" else BUBBLE_FLOWER
    return center, TAIL_FROM[center], (-1 if side == "left" else 1)


def circles(side: str, scale: float = 1.0):
    """[(cx, cy, r)]，基准单位，相对头顶中心；第一个是大气泡。弹出缩放以大气泡圆心为中心。"""
    (ax, ay), (hx, hy), d = placement(side)
    out = [(d * ax, ay, BUBBLE_R * scale)]
    vx, vy = hx - ax, hy - ay
    length = math.hypot(vx, vy)
    for radius, gap in TAIL:
        dist = (BUBBLE_R + gap + radius) * scale
        out.append((d * (ax + vx / length * dist), ay + vy / length * dist, radius * scale))
    return out


def bubble_bounds(side: str, scale: float) -> QRect:
    """气泡小窗的外框（逻辑像素，相对头顶中心）。只由哪一侧和人物大小决定，和有没有在显示无关。"""
    shapes = circles(side)
    x0 = math.floor((min(cx - r for cx, _, r in shapes) - PAD) * scale)
    y0 = math.floor((min(cy - r for _, cy, r in shapes) - PAD) * scale)
    x1 = math.ceil((max(cx + r for cx, _, r in shapes) + PAD) * scale)
    y1 = math.ceil((max(cy + r for _, cy, r in shapes) + PAD) * scale)
    return QRect(x0, y0, x1 - x0, y1 - y0)


class WorkBubble(QWidget):
    def __init__(self, pet):
        super().__init__(pet)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowTransparentForInput
                            | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.dots = 0
        self.prop: str | None = None
        self.pop, self.alpha, self.hop = 1.0, 1.0, 0.0
        self.side = "left"
        self.scale = 1.0
        self.origin = QPointF()        # 小窗左上角相对头顶中心（逻辑像素）
        self._pixmaps: dict[str, QPixmap] = {}
        self._pixmap_key = None

    @property
    def mirrored(self) -> bool:
        """气泡在头右侧（诗音鼓右脸颊、在屏幕左半边）。"""
        return self.side == "right"

    @property
    def active(self) -> bool:
        return self.dots > 0 or self.prop is not None

    def place(self, head_top: QPoint, scale: float, side: str) -> None:
        """head_top：人物头顶中心（全局坐标）；scale：人物高度 / 260。"""
        if (scale, side) != (self.scale, self.side):
            self.scale, self.side = scale, side
            self.update()
        bounds = bubble_bounds(side, scale)
        self.origin = QPointF(bounds.topLeft())
        self.setFixedSize(bounds.size())
        self.move(head_top + bounds.topLeft())

    def show_motion(self, motion: Motion) -> None:
        content = (motion.dots, motion.prop, motion.prop_scale, motion.prop_alpha, motion.prop_hop)
        if content != (self.dots, self.prop, self.pop, self.alpha, self.hop):
            self.dots, self.prop, self.pop, self.alpha, self.hop = content
            self.update()
        self.setVisible(self.active and self.parentWidget().isVisible())

    def pixmap(self, name: str) -> QPixmap:
        """道具图按当前人物大小和像素密度缩好缓存；大小一变就整批丢掉。"""
        ratio = self.devicePixelRatioF()
        key = (self.scale, ratio)
        if key != self._pixmap_key:
            self._pixmap_key, self._pixmaps = key, {}
        if name not in self._pixmaps:
            edge = max(1, round(PROP_SIZE * self.scale * ratio))
            image = QPixmap(str(prop_path(name))).scaled(edge, edge, Qt.KeepAspectRatio,
                                                         Qt.SmoothTransformation)
            image.setDevicePixelRatio(ratio)
            self._pixmaps[name] = image
        return self._pixmaps[name]

    def draw(self, painter: QPainter) -> None:
        if not self.active:
            return
        k = self.scale
        pop = self.pop if self.prop else 1.0

        def point(x: float, y: float) -> QPointF:
            return QPointF(x * k - self.origin.x(), y * k - self.origin.y())

        shapes = circles(self.side, pop)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setOpacity(painter.opacity() * (self.alpha if self.prop else 1.0))
        painter.setPen(QPen(QColor(BUBBLE_LINE), BUBBLE_LINE_WIDTH * k))
        painter.setBrush(QColor(BUBBLE_FILL))
        for cx, cy, r in reversed(shapes):
            painter.drawEllipse(point(cx, cy), r * k, r * k)
        cx, cy, _ = shapes[0]
        if self.prop:
            image = self.pixmap(self.prop)
            size = image.deviceIndependentSize() * pop
            center = point(cx, cy - self.hop)
            painter.drawPixmap(QRectF(center.x() - size.width() / 2, center.y() - size.height() / 2,
                                      size.width(), size.height()), image, QRectF(image.rect()))
        else:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(DOT_COLOR))
            for i in range(self.dots):
                painter.drawEllipse(point(cx + (i - 1) * DOT_STEP, cy), DOT_R * k, DOT_R * k)
        painter.restore()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        self.draw(painter)
        painter.end()
