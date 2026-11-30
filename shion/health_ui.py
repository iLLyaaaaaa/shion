"""连接体检面板：每项一行“图标 + 一句话 + 可选按钮”，底部“重新检查 / 关闭”。

风格同 ConnectionPanel：无边框、置顶、不抢焦点、只响应鼠标。面板本身只显示；
按钮只发出动作名（action_clicked），真正做什么由 controller 决定。
"""
from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from shion.health import HealthItem
from shion.panel import ARM_DELAY, STYLE, MouseOnlyButton
from shion.windowing import position_dialog

HEALTH_WIDTH = 460


class HealthPanel(QWidget):
    action_clicked = Signal(str)
    recheck_clicked = Signal()
    closed = Signal()

    def __init__(self, font_family: str = "Consolas", clock: Callable[[], float] = time.monotonic):
        super().__init__()
        self._clock = clock
        self._armed_at = 0.0  # 刚重画完的这之前，行内按钮点了不算
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("panel")
        self.setFixedWidth(HEALTH_WIDTH)
        self.setStyleSheet(STYLE + f"""
            * {{ font-family: '{font_family}'; }}
            QPushButton#rowAction {{ padding: 2px 10px; }}
        """)
        self._title = QLabel()
        self._title.setTextFormat(Qt.PlainText)
        self._title.setFocusPolicy(Qt.NoFocus)
        self._rows = QGridLayout()
        self._rows.setHorizontalSpacing(8)
        self._rows.setVerticalSpacing(6)
        self._rows.setColumnStretch(1, 1)
        self._recheck, self._close = MouseOnlyButton(), MouseOnlyButton()
        for button in (self._recheck, self._close):
            button.setFocusPolicy(Qt.NoFocus)
            button.setMinimumHeight(30)
        footer = QHBoxLayout()
        footer.addStretch(1)
        footer.addWidget(self._recheck)
        footer.addWidget(self._close)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)
        layout.addWidget(self._title)
        layout.addLayout(self._rows)
        layout.addLayout(footer)
        self._recheck.clicked.connect(self.recheck_clicked.emit)
        self._close.clicked.connect(self._on_close)
        self.items: list[HealthItem] = []
        self._buttons: dict[str, MouseOnlyButton] = {}

    def show_items(self, items: list[HealthItem], texts: dict[str, str]) -> None:
        """整张重画（项数会变：ChatGPT 只在已安装时出现）。"""
        self.items = list(items)
        self._title.setText(texts["title"])
        self._recheck.setText(texts["recheck"])
        self._close.setText(texts["close"])
        while self._rows.count():
            widget = self._rows.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self._buttons = {}
        text_width = self.width() - 24 - 28 - 8
        buttons = {}
        for item in self.items:
            if item.action:
                button = MouseOnlyButton(item.action_text, self)  # 先挂到面板上，量宽度时样式表已生效
                button.setObjectName("rowAction")
                button.setFocusPolicy(Qt.NoFocus)
                button.ensurePolished()
                buttons[item.key] = button
        # 按钮列宽 = 最宽的按钮；有按钮的行文字让出这一列，没按钮的行文字跨两列
        button_col = max((b.sizeHint().width() for b in buttons.values()), default=0)
        for row, item in enumerate(self.items):
            icon = QLabel(item.icon)
            icon.setTextFormat(Qt.PlainText)
            icon.setFixedWidth(28)
            icon.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
            text = QLabel(item.text)
            text.setTextFormat(Qt.PlainText)  # 错误详情来自配置文件路径等外部内容
            text.setWordWrap(True)
            text.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            text.setObjectName("healthText_" + item.key)
            self._rows.addWidget(icon, row, 0)
            width = text_width
            button = buttons.get(item.key)
            if button is not None:
                self._rows.addWidget(text, row, 1)
                button.clicked.connect(lambda _=False, a=item.action: self._on_action(a))
                self._rows.addWidget(button, row, 2, Qt.AlignTop | Qt.AlignRight)
                self._buttons[item.action] = button
                width -= button_col + self._rows.horizontalSpacing()
            else:
                self._rows.addWidget(text, row, 1, 1, 2)
            for label in (icon, text):
                label.setFocusPolicy(Qt.NoFocus)
            text.ensurePolished()
            text.setFixedWidth(max(120, width))
            text.setFixedHeight(text.heightForWidth(text.width()))
            # 面板已经显示时，新控件要等下一轮事件才显示；不先 show，下面算高度会漏掉它们，整张面板塌掉
            for widget in (icon, text, button):
                if widget is not None:
                    widget.show()
        # 重画会把新按钮放在刚点过的位置（打开 ↔ 关掉），稍等一下再生效，免得双击来回改
        self._armed_at = self._clock() + ARM_DELAY
        self.layout().activate()
        self.setFixedHeight(self.layout().sizeHint().height())

    def _on_action(self, action: str) -> None:
        if self._clock() >= self._armed_at:
            self.action_clicked.emit(action)

    def button(self, action: str):
        """测试用：取某个动作的按钮。"""
        return self._buttons.get(action)

    def follow(self, body) -> None:
        position_dialog(self, body)

    def _on_close(self) -> None:
        self.hide()
        self.closed.emit()
