"""不抢焦点的窗口也要能弹悬停提示。

Qt 默认只给“所在窗口链里有激活窗口”的控件弹提示；任务芯片、暂停标签、检查点面板从不激活，
要靠 WA_AlwaysShowToolTips。这里只移动（模拟的）鼠标，让 Qt 自己走完“停住 → 发 ToolTip → 弹框”，
不直接 sendEvent(QHelpEvent)——那样会跳过激活判断，缺属性也能通过。
"""
import pytest
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QToolTip, QWidget

from shion.badge import CheckpointPanel, PauseBadge
from tests.test_controller import env, qapp  # noqa: F401  (fixtures)

SESSION = "hover-session"
WAIT_MS = 3000


def wait_for(condition, timeout_ms: int = WAIT_MS) -> bool:
    for _ in range(timeout_ms // 20):
        if condition():
            return True
        QTest.qWait(20)
    return bool(condition())


@pytest.fixture
def elsewhere(qapp):
    """用户正在用的“别的窗口”：它是激活的。离屏平台会把刚显示的窗口自动设为激活，用它换走。"""
    window = QWidget()
    window.resize(100, 60)
    window.show()
    yield window
    window.close()
    window.deleteLater()


def hover_text(elsewhere, widget, local: QPoint, expected: str) -> str:
    """鼠标停在 widget 的 local 处，返回 Qt 自己弹出的提示文字（等不到就返回当时的内容）。"""
    QToolTip.hideText()
    assert wait_for(lambda: not QToolTip.isVisible())
    elsewhere.activateWindow()
    assert wait_for(elsewhere.isActiveWindow)
    link = widget.window()
    while link is not None:  # 前提：窗口链上没有激活窗口，否则缺属性也会弹，测试就没意义了
        assert not link.isActiveWindow()
        link = link.parentWidget().window() if link.parentWidget() else None
    top = widget.window()
    point = widget.mapTo(top, local)
    seen = lambda: QToolTip.text().replace("​", "") if QToolTip.isVisible() else ""
    QTest.mouseMove(top.windowHandle(), point - QPoint(6, 0))
    QTest.qWait(30)
    QTest.mouseMove(top.windowHandle(), point)
    wait_for(lambda: expected in seen())
    text = seen()
    QToolTip.hideText()
    return text


def test_task_chip_shows_full_task_list_on_hover(env, qapp, elsewhere):
    title = "把任务清单的悬停提示接到正常的悬停流程上并确认完整显示"
    env.win.show()
    env.ctl.handle_event("prompt", meta={"session": SESSION, "project": "demo"})
    env.ctl.handle_event("task_created", meta={"session": SESSION, "task_id": "1", "title": title})
    env.ctl.handle_event("task_created", meta={"session": SESSION, "task_id": "2", "title": "第二项"})
    env.ctl.sync()
    chips = env.ctl._task_chips
    qapp.processEvents()
    assert chips is not None and chips.isVisible()
    text = hover_text(elsewhere, chips, chips._row_rects[0].center(), title)
    assert title in text and "第二项" in text


def test_pause_badge_shows_its_tooltip_on_hover(env, qapp, elsewhere):
    badge = PauseBadge(env.win)
    try:
        badge.set_texts("暂停中", "点一下继续这个会话")
        badge.show()
        qapp.processEvents()
        assert hover_text(elsewhere, badge, badge.rect().center(), "点一下继续这个会话") == "点一下继续这个会话"
    finally:
        badge.close()
        badge.deleteLater()


def test_checkpoint_panel_shows_full_session_name_on_hover(env, qapp, elsewhere):
    panel = CheckpointPanel(env.win)
    long_name = "一个很长很长很长很长很长很长很长很长的项目文件夹名字"
    try:
        panel.present([("a", long_name), ("b", "另一个项目")],
                      {"title": "暂停中", "resume": "继续", "end": "结束这一轮", "manual": "手动停下"})
        panel.show()
        QTest.qWait(50)  # 重建后等新控件显示、布局定下来
        label = next(w for w in panel.findChildren(QLabel) if w.toolTip() == long_name)
        assert label.text() != long_name  # 行里确实被截断了，全文只能靠悬停看
        assert hover_text(elsewhere, label, label.rect().center(), long_name) == long_name
    finally:
        panel.close()
        panel.deleteLater()
