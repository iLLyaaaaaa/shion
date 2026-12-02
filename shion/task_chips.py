"""Task labels and screen placement shared by the live window and snapshots."""
from __future__ import annotations

from html import escape
import re

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from shion.badge import CheckpointPanel, PauseBadge, badge_geometry, checkpoint_geometry, label_font
from shion.pet_window import LEGACY_JUMP_HEIGHT
from shion.bubble import BG, BORDER, FG
from shion.v3_display import desired_side
from shion.windowing import raise_without_activation, set_topmost

WIDTH, ROW, SPACING, GAP = 192, 26, 4, 10
USAGE_ROW = 18
TOOLTIP_WIDTH = 360
BADGES = {"claude_code": "CC", "claude_chat": "Claude", "chatgpt": "GPT"}
DOTS = {"waiting": QColor("#855314"), "working": QColor("#75B9F8")}
DONE_MARK = QColor("#82CF9A")
UNFINISHED_MARK = QColor("#E0A050")  # 一轮结束但清单没做完：琥珀色 ⏸（两条竖线，不靠字体）
MARK_PEN = 2.5
USAGE_COLORS = {"near": QColor("#FFC36A"), "over": QColor("#FF827B")}
WAITING_USAGE_COLORS = {"near": QColor("#855314"), "over": QColor("#9E231E")}
GEOMETRY_EVENTS = (QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide)
PROGRESS_COLORS = {False: QColor("#B8A99A"), True: QColor("#8A6A3A")}  # 普通 / 等待（黄底）
PROGRESS_GAP = 6  # 进度文字和状态点之间
DOT_RIGHT_INSET = 14 + 5  # 状态点（最大半径 5）左边缘离芯片右边的距离
PLAN_MARKS = {"done": ("✓", "#82CF9A"), "current": ("▶", "#75B9F8"), "pending": ("○", "#8C8C8C")}


def _wrap(text: str) -> str:
    # Qt rich-text tables expand for unbreakable text, even with a fixed width.
    return escape(re.sub(r"\S{16}(?=\S)", r"\g<0>" + "\u200b", text)).replace("\n", "<br>")


def tooltip_html(chip, ui) -> str:
    """悬停提示的富文本。没有清单也没有子代理时与 3.3 逐字相同。"""
    if chip.source != "claude_code":
        return "<qt>" + escape(chip.tooltip).replace("\n", "<br>") + "</qt>"
    parts = []
    if chip.plan_header:
        parts.append(_wrap(chip.plan_header))
    if chip.unfinished:
        parts.append(_wrap(ui("task_board_unfinished", n=chip.unfinished)))
    if chip.plan_header:
        for mark, title in chip.plan_items:
            symbol, color = PLAN_MARKS[mark]
            parts.append(f'<span style="color:{color}">{symbol}</span> {_wrap(title)}')
        if chip.plan_items and chip.plan_more > 0:
            parts.append(_wrap(ui("task_board_plan_more", n=chip.plan_more)))
    if chip.subagents:
        parts.append(_wrap(ui("task_board_subagents", n=chip.subagents)))
    parts.append(_wrap(chip.tooltip))
    return (f'<qt><table width="{TOOLTIP_WIDTH}" cellspacing="0" cellpadding="0">'
            f"<tr><td>{'<br>'.join(parts)}</td></tr></table></qt>")


def place_chips(body: QRect, pet_bounds: QRect, size: QSize, avail: QRect,
                obstacles: tuple[QRect, ...], side: str, reserve: tuple[QRect, ...] = ()) -> QRect | None:
    """Find the closest free vertical slot on either side, preserving side priority.

    reserve：道具气泡的固定保留区。首选位置会碰到它时整列移到它外侧；外侧放不下再当普通障碍上下找。"""
    if size.width() > avail.width() or size.height() > avail.height():
        return None
    height = size.height()
    min_y, max_y = avail.top(), avail.bottom() - height + 1
    preferred_y = body.center().y() + body.height() // 8 - height // 2
    clamp_y = lambda y: min(max_y, max(min_y, y))
    for candidate in (side, "left" if side == "right" else "right"):
        near = (pet_bounds.left() - GAP - size.width() if candidate == "left"
                else pet_bounds.right() + 1 + GAP)
        preferred = QRect(near, clamp_y(preferred_y), size.width(), height)
        hit = [rect for rect in reserve if preferred.intersects(rect.adjusted(-GAP, -GAP, GAP, GAP))]
        columns = [near]
        if hit:
            columns.insert(0, min(near, *(r.left() - GAP - size.width() for r in hit)) if candidate == "left"
                           else max(near, *(r.right() + 1 + GAP for r in hit)))
        for left in columns:
            if left < avail.left() or left + size.width() - 1 > avail.right():
                continue
            strip = QRect(left, avail.top(), size.width(), avail.height())
            blocked = [rect.adjusted(-GAP, -GAP, GAP, GAP) for rect in (*obstacles, *reserve)]
            blocked = [rect for rect in blocked if strip.intersects(rect)]
            # A nearest free slot starts at the preferred position, a screen edge, or an obstacle edge.
            ys = {clamp_y(preferred_y), min_y, max_y}
            for rect in blocked:
                ys.update((clamp_y(rect.top() - height), clamp_y(rect.bottom() + 1)))
            for y in sorted(ys, key=lambda y: (abs(y - preferred_y), y)):
                rect = QRect(left, y, size.width(), height)
                if not any(rect.intersects(other) for other in blocked):
                    return rect
    return None


class TaskChips(QWidget):
    chip_clicked = Signal(object)
    budget_menu_requested = Signal(object, QPoint)
    clear_clicked = Signal()

    def __init__(self, pet, *, available=None):
        super().__init__(pet, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.pet = pet
        self._available = available if available is not None else pet._screen_avail
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_AlwaysShowToolTips)  # 从不激活的窗口默认不弹悬停提示
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.setContextMenuPolicy(Qt.PreventContextMenu)
        set_topmost(self, bool(pet.windowFlags() & Qt.WindowStaysOnTopHint))
        self.view = None
        self.expanded = False
        self._offset = 0
        self._limit = 4
        self._side = "right"
        self._config = ()
        self._appearance = ()
        self._rows = ()
        self._row_rects = ()
        self._shown_chips = ()
        self._obstacles = ()
        self._scene_overlay = None
        self._pressed = None
        self._right_pressed = None
        self._ui = None
        self._relayout = QTimer(self, singleShot=True, interval=0)
        self._relayout.timeout.connect(self.follow)
        pet.installEventFilter(self)
        pet.visible_sprite_bounds_changed.connect(self.follow)

    def present(self, view, ui, fallback=(), obstacles=()):
        self.view = view
        self._ui = ui
        config = (tuple(fallback), ui("task_board_clear"), ui("task_board_collapse"))
        appearance = tuple((chip.key, chip.name, chip.status, chip.wait_reason, chip.activity,
                            chip.usage_text, chip.usage_color, chip.progress, chip.unfinished)
                           for chip in view.all_chips)
        if config != self._config or appearance != self._appearance:
            QToolTip.hideText()
            self._pressed = None
            self._right_pressed = None
            if config != self._config:
                self.setFont(label_font(fallback))
            self._config = config
            self._appearance = appearance
        if not view.overflow_count:
            self.expanded = False
            self._offset = 0
        if obstacles != self._obstacles:
            for widget in self._obstacles:
                if widget not in obstacles:
                    widget.removeEventFilter(self)
            self._obstacles = tuple(obstacles)
            for widget in self._obstacles:
                widget.installEventFilter(self)
        self.follow()

    def withdraw(self):
        if self.isVisible():
            QToolTip.hideText()
            self.hide()
        self._pressed = None
        self._right_pressed = None
        self.expanded = False
        self._offset = 0

    def _layout(self, avail, body, pet_bounds, obstacles, reserve=()):
        view = self.view
        for limit in range(min(7, len(view.all_chips)), 0, -1) if self.expanded else (len(view.visible_chips),):
            if self.expanded:
                offset = min(self._offset, len(view.all_chips) - limit)
                chips = view.all_chips[offset:offset + limit]
            else:
                chips = view.visible_chips
            count = len(chips) + bool(view.overflow_count) + view.show_clear_done
            extra = USAGE_ROW * sum(bool(chip.usage_text) for chip in chips)
            size = QSize(WIDTH, count * (ROW + SPACING) - SPACING + extra)
            rect = place_chips(body, pet_bounds, size, avail, obstacles, self._side, reserve)
            if rect is not None:
                self._limit = limit
                if self.expanded:
                    self._offset = offset
                return rect, chips
        return None, ()

    def follow(self):
        pet = self.pet
        if (self.view is None or not self.view.all_chips or not pet.isVisible()
                or pet.is_dragging or pet.is_falling or pet.lifting):
            self.withdraw()
            return
        body = QRect(*pet.body_rect())
        avail = self._available(body.center())
        self._side = desired_side(body.center().x(), avail.x(), avail.width(), self._side)
        overlay = getattr(pet, "_v3_scene_overlay", None)
        if overlay is not self._scene_overlay:
            self._scene_overlay = overlay
            if overlay is not None:
                overlay.installEventFilter(self)
        bounds = pet.resting_sprite_bounds()
        obstacles = tuple(self._obstacle_bounds(widget, body, avail) for widget in self._obstacles
                          if widget.isVisible())
        reserve = getattr(pet, "work_bubble_reserve", tuple)()
        rect, chips = self._layout(avail, body, bounds, obstacles, reserve)
        if rect is None or rect.intersects(pet.visible_sprite_bounds()):
            self.withdraw()
            return
        rows = [(f"{chip.activity} · {chip.name}" if chip.activity else chip.name,
                 BADGES[chip.source], chip.status, chip.usage_text, chip.usage_color, chip.progress,
                 chip.unfinished)
                for chip in chips]
        if self.view.overflow_count:
            rows.append((self._config[2] if self.expanded else f"+{self.view.overflow_count}",
                         "", "toggle", "", "", "", 0))
        if self.view.show_clear_done:
            rows.append((self._config[1], "", "clear", "", "", "", 0))
        self._shown_chips = chips
        if self._rows != rows:
            self._rows = rows
            y, positions = 0, []
            for _, _, _, usage, *_ in rows:
                height = ROW + (USAGE_ROW if usage else 0)
                positions.append(QRect(0, y, WIDTH, height))
                y += height + SPACING
            self._row_rects = positions
            self.update()
        if self.geometry() != rect:
            self.setGeometry(rect)
        if not self.isVisible():
            self.show()
            raise_without_activation(self)

    @staticmethod
    def _obstacle_bounds(widget, body, avail):
        if isinstance(widget, (PauseBadge, CheckpointPanel)):
            layout = badge_geometry if isinstance(widget, PauseBadge) else checkpoint_geometry
            size = (widget.width(), widget.height())
            x, y = layout(body.getRect(), size, avail.getRect())
            top = layout(body.getRect(), size, avail.getRect(), LEGACY_JUMP_HEIGHT)[1]
            return QRect(x, top, size[0], y - top + size[1])
        return widget.geometry()

    def eventFilter(self, watched, event):
        if event.type() in GEOMETRY_EVENTS:
            if watched is self.pet and event.type() == QEvent.Hide:
                self.withdraw()
            elif event.type() != QEvent.Hide and self.isVisible():
                bounds = (self.pet.visible_sprite_bounds()
                          if watched is self.pet or watched is self._scene_overlay else watched.geometry())
                if self.geometry().intersects(bounds):
                    # A moved/resized surface can enter the old label rectangle before relayout.
                    self.hide()
            self._relayout.start()
        return False

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(self.font())
        metrics = QFontMetrics(self.font())
        for (name, badge, status, usage, level, progress, unfinished), row in zip(self._rows, self._row_rects):
            title = QRect(row.x(), row.y(), row.width(), ROW)
            waiting = status == "waiting"
            painter.setPen(QColor("#D1A351") if waiting else BORDER)
            painter.setBrush(QColor("#FFE6A8") if waiting else BG)
            painter.drawRoundedRect(row.adjusted(1, 1, -1, -1), ROW / 2, ROW / 2)
            fg = QColor("#542F0E") if waiting else FG
            painter.setPen(fg)
            if not badge:
                painter.drawText(row, Qt.AlignCenter, name)
                continue
            painter.drawText(title.adjusted(10, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, badge)
            x = 10 + metrics.horizontalAdvance(badge) + 9
            text = title.adjusted(x, 0, -27, 0)
            if progress:
                width = metrics.horizontalAdvance(progress)
                right = WIDTH - DOT_RIGHT_INSET - PROGRESS_GAP
                painter.setPen(PROGRESS_COLORS[waiting])
                painter.drawText(QRect(right - width, title.y(), width, ROW),
                                 Qt.AlignVCenter | Qt.AlignRight, progress)
                painter.setPen(fg)
                text.adjust(0, 0, -(width + PROGRESS_GAP), 0)
            painter.drawText(text, Qt.AlignVCenter | Qt.AlignLeft,
                             metrics.elidedText(name, Qt.ElideRight, text.width()))
            if usage:
                palette = WAITING_USAGE_COLORS if waiting else USAGE_COLORS
                painter.setPen(palette.get(level, fg))
                text = QRect(x, row.y() + ROW - 4, WIDTH - x - 9, USAGE_ROW)
                painter.drawText(text, Qt.AlignVCenter | Qt.AlignLeft,
                                 metrics.elidedText(usage, Qt.ElideRight, text.width()))
            center = QPoint(WIDTH - 14, title.center().y())
            if status == "done" and unfinished:
                # 上下沿对齐进度数字的字形（AlignVCenter 的基线 + 数字的紧包围盒），和前面的字平行
                top, bottom = center.y() - 4.0, center.y() + 4.0
                if progress:
                    baseline = title.y() + (ROW - metrics.height()) / 2 + metrics.ascent()
                    glyphs = metrics.tightBoundingRect(progress)
                    half_pen = MARK_PEN / 2  # 圆头会伸出半个线宽
                    top, bottom = baseline + glyphs.top() + half_pen, baseline + glyphs.bottom() - half_pen
                painter.setPen(QPen(UNFINISHED_MARK, MARK_PEN, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                for dx in (-2.5, 2.5):
                    painter.drawLine(QPointF(center.x() + dx, top), QPointF(center.x() + dx, bottom))
            elif status == "done":
                painter.setPen(QPen(DONE_MARK, MARK_PEN, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.drawPolyline([center + QPoint(-5, 0), center + QPoint(-2, 3), center + QPoint(5, -4)])
            else:
                painter.setPen(Qt.NoPen)
                painter.setBrush(DOTS[status])
                radius = 5 if status == "working" else 3
                painter.drawEllipse(center, radius, radius)

    def _row_at(self, pos):
        return next((i for i, rect in enumerate(self._row_rects) if rect.contains(pos)), -1)

    def _budget_chip_at(self, pos):
        index = self._row_at(pos)
        if 0 <= index < len(self._shown_chips):
            chip = self._shown_chips[index]
            if chip.source == "claude_code":
                return chip
        return None

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            index = self._row_at(event.pos())
            if 0 <= index < len(self._shown_chips):
                text = tooltip_html(self._shown_chips[index], self._ui)
                QToolTip.showText(event.globalPos(), text, self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            chip = self._budget_chip_at(event.position().toPoint())
            self._right_pressed = chip.key if chip else None
            event.accept()
            return
        self._pressed = self._action_at(event.position().toPoint()) if event.button() == Qt.LeftButton else None
        event.setAccepted(self._pressed is not None)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.RightButton:
            chip = self._budget_chip_at(event.position().toPoint())
            pressed, self._right_pressed = self._right_pressed, None
            event.accept()
            if chip is not None and chip.key == pressed:
                QToolTip.hideText()
                self.budget_menu_requested.emit(chip, event.globalPosition().toPoint())
            return
        action = self._action_at(event.position().toPoint()) if event.button() == Qt.LeftButton else None
        clicked = action is not None and action == self._pressed
        self._pressed = None
        event.setAccepted(clicked)
        if not clicked:
            return
        if action == "toggle":
            self.expanded = not self.expanded
            self._offset = 0
            self.follow()
        elif action == "clear":
            self.clear_clicked.emit()
        else:
            chip = self._shown_chips[self._row_at(event.position().toPoint())]
            self.chip_clicked.emit(chip)

    def _action_at(self, pos):
        index = self._row_at(pos)
        if 0 <= index < len(self._shown_chips):
            chip = self._shown_chips[index]
            if chip.status != "working":
                return chip.key, chip.status, chip.wait_reason
        elif 0 <= index < len(self._rows):
            return self._rows[index][2]
        return None

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if not self.expanded or not delta:
            event.ignore()
            return
        offset = self._offset + (1 if delta < 0 else -1)
        self._offset = max(0, min(len(self.view.all_chips) - self._limit, offset))
        self.follow()
        event.accept()
