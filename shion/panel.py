"""带输入框/按钮的终端风格小面板（和气泡同样的配色和字体）。

用途：InputPanel 写“有问题”的反馈（一行输入框，用户主动打开，所以可以拿键盘焦点）；
PermissionPanel 接管同意/否决（自动弹出，不抢焦点）。
"""
from __future__ import annotations

import time
from typing import Callable, Optional

from PySide6.QtCore import QRect, QTimer, Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from shion.bubble import BG, BORDER, FG, FONT_PX
from shion.permission_text import COMMAND_TOOLS, command_needs_warning
from shion.windowing import position_dialog

PANEL_WIDTH = 300
STYLE = f"""
QWidget#panel {{ background: {BG.name()}; border: 1px solid {BORDER.name()}; border-radius: 4px; }}
QLabel {{ color: {FG.name()}; font-size: {FONT_PX}px; }}
QLineEdit {{ background: #1A1A1A; color: {FG.name()}; border: 1px solid #555; padding: 3px;
            font-size: {FONT_PX}px; selection-background-color: {BORDER.name()}; }}
QPushButton {{ background: #1A1A1A; color: {FG.name()}; border: 1px solid {BORDER.name()};
              border-radius: 3px; padding: 4px 14px; font-size: {FONT_PX}px; }}
QPushButton:hover {{ background: {BORDER.name()}; color: #0A0A0A; }}
"""


class InputPanel(QWidget):
    """一行输入框 + 发送/取消。Enter 发送，Esc 取消；内容可留空。"""

    submitted = Signal(str)
    cancelled = Signal()

    def __init__(self, font_family: str = "Consolas"):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setObjectName("panel")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(PANEL_WIDTH)
        self.setStyleSheet(STYLE + f"* {{ font-family: '{font_family}'; }}")

        self._title = QLabel()
        self._title.setTextFormat(Qt.PlainText)
        self._title.setWordWrap(True)
        self._edit = QLineEdit()
        self._edit.setMaxLength(200)
        self._ok = QPushButton()
        self._cancel = QPushButton()
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self._cancel)
        buttons.addWidget(self._ok)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.addWidget(self._title)
        layout.addWidget(self._edit)
        layout.addLayout(buttons)

        self._ok.clicked.connect(self._submit)
        self._cancel.clicked.connect(self._cancel_clicked)
        self._edit.returnPressed.connect(self._submit)

    def open(self, title: str, ok_text: str, cancel_text: str,
             body: tuple[int, int, int, int]) -> None:
        """显示在 body（精灵本体矩形）旁；清空上次输入。"""
        self._title.setText(title)
        self._ok.setText(ok_text)
        self._cancel.setText(cancel_text)
        self._edit.clear()
        self.adjustSize()
        position_dialog(self, body)
        self.show()
        self.raise_()
        self.activateWindow()
        self._edit.setFocus()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self._cancel_clicked()
        else:
            super().keyPressEvent(event)

    def _submit(self) -> None:
        text = self._edit.text()
        self.hide()
        self.submitted.emit(text)

    def _cancel_clicked(self) -> None:
        self.hide()
        self.cancelled.emit()


ARM_DELAY = 0.6  # 面板出现（或换成下一条）后，这么久之内按钮点了也不算，防误点
COLLAPSED_H = 112
EXPANDED_H = 300
PERMISSION_WIDTH = 400


class MouseOnlyButton(QPushButton):
    """只响应鼠标点击：空格/回车等按键一律忽略，不可能被误按键“同意”。"""

    def keyPressEvent(self, event) -> None:
        event.ignore()

    def keyReleaseEvent(self, event) -> None:
        event.ignore()


class ConnectionPanel(QWidget):
    """首次引导/连接确认共用的鼠标面板，不接收键盘焦点。"""
    selected = Signal(bool)

    def __init__(self, font_family: str = "Consolas", clock: Callable[[], float] = time.monotonic):
        super().__init__()
        self._clock = clock
        self._armed_at = 0.0
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("panel")
        self.setFixedWidth(420)
        self.setStyleSheet(STYLE + f"* {{ font-family: '{font_family}'; }}")
        self._title, self._detail = QLabel(), QLabel()
        for label in (self._title, self._detail):
            label.setWordWrap(True)
            label.setTextFormat(Qt.PlainText)
            label.setFocusPolicy(Qt.NoFocus)
            label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self._connect, self._later = MouseOnlyButton(), MouseOnlyButton()
        for button in (self._connect, self._later):
            button.setFocusPolicy(Qt.NoFocus)
            button.setMinimumHeight(32)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self._later)
        row.addWidget(self._connect)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.addWidget(self._title)
        layout.addWidget(self._detail)
        layout.addLayout(row)
        self._connect.clicked.connect(lambda: self._choose(True))
        self._later.clicked.connect(lambda: self._choose(False))

    def open(self, texts: dict[str, str], body) -> None:
        self.refresh(texts)
        self.follow(body)
        self.show()

    def refresh(self, texts: dict[str, str]) -> None:
        self.setWindowTitle(texts["title"])
        self._title.setText(texts["title"])
        self._detail.setText(texts["body"])
        self._connect.setText(texts["connect"])
        self._connect.setVisible(bool(texts["connect"]))  # 空字符串：这种情况点“连接”也办不到
        self._later.setText(texts["later"])
        # 首次显示前 Qt 的 word-wrap sizeHint 会低估长正文高度；按实际宽度定高。
        self.ensurePolished()
        for label in (self._title, self._detail):
            label.ensurePolished()
            label.setFixedWidth(self.width() - 24)
            label.setFixedHeight(label.heightForWidth(label.width()))
        self.layout().activate()
        self.setFixedHeight(self.layout().sizeHint().height())

    def follow(self, body) -> None:
        position_dialog(self, body)

    def hold(self, seconds: float) -> None:
        """这么久之内点“连接”不算（别处刚点过按钮、面板正好弹在鼠标下时用）。"""
        self._armed_at = self._clock() + seconds

    def _choose(self, connect: bool) -> None:
        if connect and self._clock() < self._armed_at:
            return
        self.hide()
        self.selected.emit(connect)


class PermissionPanel(QWidget):
    """同意/否决面板：显示要执行的命令或要改的文件，两个大按钮，一次只显示一条。

    决定只会从这两个按钮的点击里产生（signal decided）。面板不抢键盘焦点，不响应任何键盘操作，
    所以你在 CC 里打字时不会被它打断，也不会被一次回车误确认。
    """

    decided = Signal(str, bool)  # 请求 id，True = 同意

    def __init__(self, font_family: str = "Consolas", clock: Callable[[], float] = time.monotonic):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("panel")
        self.setFixedWidth(PERMISSION_WIDTH)
        self.setStyleSheet(
            STYLE + f"""
            * {{ font-family: '{font_family}'; }}
            QPlainTextEdit {{ background: #141414; color: {FG.name()}; border: 1px solid #444;
                              font-size: {FONT_PX}px; }}
            QPushButton#allow {{ background: {BORDER.name()}; color: #0A0A0A; font-weight: bold; }}
            QPushButton#allow:disabled, QPushButton#deny:disabled {{ background: #333; color: #777;
                                                                    border-color: #444; }}
            QPushButton#toggle {{ padding: 1px 8px; }}
            QLabel#commandWarning {{ background: #6a231d; color: #fff3e9; font-weight: bold;
                                    padding: 4px 6px; }}
            """
        )
        self._clock = clock
        self._rid: Optional[str] = None
        self._armed_at = 0.0
        self._expanded = False
        self._body = (0, 0, 100, 100)
        self._texts: dict[str, str] = {}
        self._more = 0

        self._title = QLabel()
        self._title.setTextFormat(Qt.PlainText)  # 会话名来自外部，按纯文本显示
        self._title.setWordWrap(True)
        self._summary_text = ""
        self._summary = QPlainTextEdit()
        self._command = QPlainTextEdit()
        self._detail = QPlainTextEdit()
        self._command_risky = False
        self._command_warning = QLabel()
        self._command_warning.setObjectName("commandWarning")
        self._command_warning.setTextFormat(Qt.PlainText)
        self._command_warning.setWordWrap(True)
        self._command_warning.hide()
        self._command.hide()
        for text in (self._summary, self._command, self._detail):
            text.setReadOnly(True)
            text.setFocusPolicy(Qt.NoFocus)
            text.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self._toggle = QPushButton()
        self._toggle.setObjectName("toggle")
        self._toggle.setFocusPolicy(Qt.NoFocus)
        self._more_label = QLabel()
        self._observation_hint = QLabel()
        self._observation_hint.setTextFormat(Qt.PlainText)
        self._observation_hint.setWordWrap(True)
        self._observation_hint.hide()
        self._allow = MouseOnlyButton()
        self._allow.setObjectName("allow")
        self._deny = MouseOnlyButton()
        self._deny.setObjectName("deny")
        for b in (self._allow, self._deny):
            b.setFocusPolicy(Qt.NoFocus)
            b.setMinimumHeight(36)

        top = QHBoxLayout()
        top.addWidget(self._title, 1)
        top.addWidget(self._toggle)
        bottom = QHBoxLayout()
        bottom.addWidget(self._more_label, 1)
        bottom.addWidget(self._deny)
        bottom.addWidget(self._allow)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.addLayout(top)
        layout.addWidget(self._summary)
        layout.addWidget(self._command_warning)
        layout.addWidget(self._command)
        layout.addWidget(self._detail)
        layout.addLayout(bottom)
        layout.addWidget(self._observation_hint)

        self._allow.clicked.connect(lambda: self._click(True))
        self._deny.clicked.connect(lambda: self._click(False))
        self._toggle.clicked.connect(self._toggle_expanded)

        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self.refresh_enabled)

    # ---- 对外 ----
    @property
    def request_id(self) -> Optional[str]:
        return self._rid

    def armed(self) -> bool:
        return self._clock() >= self._armed_at

    def show_request(self, rid: str, tool: str, detail: str, more: int, texts: dict[str, str],
                     body: tuple[int, int, int, int], *, summary: str) -> None:
        """显示一条请求（出现或换成下一条都从这里进来）；按钮 ARM_DELAY 秒后才生效。"""
        self._rid = rid
        self._armed_at = self._clock() + ARM_DELAY
        self._expanded = False
        is_command = tool in COMMAND_TOOLS
        self._command_risky = command_needs_warning(tool, detail)
        # Keep the full hook payload visible. Its final "# ..." can be a
        # description or part of the original command, so never strip it here.
        self._set_panel_text(self._command, detail if is_command else "", COLLAPSED_H)
        self._command.moveCursor(QTextCursor.Start)
        self._command.setVisible(is_command)
        self._set_panel_text(self._detail, f"{tool}\n{detail}", COLLAPSED_H if is_command else EXPANDED_H)
        self._detail.moveCursor(QTextCursor.Start)
        self.refresh_texts(texts, summary)
        self._refresh_command_warning()
        self.set_more(more)
        self._apply_height()
        self.refresh_enabled()
        self.follow(body)
        if not self.isVisible():
            self.show()
        self.raise_()
        self._timer.start()

    def refresh_texts(self, texts: dict[str, str], summary: str) -> None:
        """Refresh an active request without changing its arm time or expanded state."""
        if texts != self._texts or summary != self._summary_text:
            self._summary_text = summary
            self._texts = texts
            self._title.setText(texts["title"])
            self._allow.setText(texts["allow"])
            self._deny.setText(texts["deny"])
            self._set_panel_text(self._summary, summary, COLLAPSED_H)
            self._summary.moveCursor(QTextCursor.Start)
            self._refresh_command_warning()
            self.set_more(self._more)
            self._apply_height()
            self.follow(self._body)

    def _refresh_command_warning(self) -> None:
        self._command_warning.setText(self._texts.get("command_warning", ""))
        self._command_warning.setVisible(self._command_risky)

    def set_more(self, n: int) -> None:
        self._more = n
        self._more_label.setText(self._texts["more"].format(n=n) if n > 0 else "")

    def set_observation_hint(self, text):
        self._observation_hint.setText(text)
        self._observation_hint.setVisible(bool(text))
        self.adjustSize()
        self.follow(self._body)

    def follow(self, body: tuple[int, int, int, int]) -> None:
        self._body = body
        position_dialog(self, body)

    def hide_request(self) -> None:
        self._rid = None
        self._timer.stop()
        self.hide()

    def refresh_enabled(self) -> None:
        on = self._rid is not None and self.armed()
        self._allow.setEnabled(on)
        self._deny.setEnabled(on)

    # ---- 内部 ----
    @staticmethod
    def _set_panel_text(widget, text: str, max_height: int) -> None:
        widget.ensurePolished()
        widget.setPlainText(text)
        # Leave space for the frame, margins and a scrollbar when wrapping long text.
        area = QRect(0, 0, PERMISSION_WIDTH - 48, 0)
        metrics = widget.fontMetrics()
        height = metrics.boundingRect(area, Qt.TextWordWrap, text).height() + 12
        widget.setFixedHeight(min(max_height, max(metrics.lineSpacing() + 12, height)))

    def _apply_height(self) -> None:
        self._detail.setVisible(self._expanded)
        self._toggle.setText(self._texts["collapse" if self._expanded else "expand"])
        self.adjustSize()

    def _toggle_expanded(self) -> None:
        self._expanded = not self._expanded
        self._apply_height()
        self.follow(self._body)

    def _click(self, allow: bool) -> None:
        # 防误点：刚出现/刚换成下一条的 ARM_DELAY 内，即使按钮事件进来了也不算
        if self._rid is None or not self.armed():
            return
        self.decided.emit(self._rid, allow)
