"""气泡小窗：方向、花饰规则、不出屏、不压花饰、道具缓存。离屏。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import math

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QWidget

from shion import work_overlay as O
from shion.pet_window import MARGIN_X
from shion.v3_display import V2_FOOT_GAP_RATIO, state_pose
from shion.work_motion import PROP_OF_KIND, Motion
from tests.test_controller import qapp  # noqa: F401
from tools.v35_preview import FLOWER_MARGIN, SIZES, flower_points, sweep
from v3proto.animation import Pose
from v3proto.render import Renderer, Rig

SCREEN_W, SCREEN_H = 1920, 1040


@pytest.fixture
def bubble(qapp):  # noqa: F811
    parent = QWidget()
    widget = O.WorkBubble(parent)
    yield widget
    parent.deleteLater()


def test_bubble_sits_on_the_side_away_from_the_screen_edge():
    # side == "left"：诗音在屏幕右半边，气泡在头左
    assert O.circles("left")[0][0] < 0 < O.circles("right")[0][0]
    assert O.circles("right", low=True)[0][0] > O.circles("right")[0][0]
    for side, low in (("left", False), ("right", False), ("right", True)):
        main, *tail = O.circles(side, low)
        distances = [math.hypot(x, y) for x, y, _ in (main, *tail)]
        assert distances == sorted(distances, reverse=True), "小泡泡要指向头"


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("pushed_to_top", [False, True])
def test_widget_stays_on_screen_and_lowers_only_at_the_top(bubble, size, side, pushed_to_top):
    scale = size / O.BASE_FIGURE
    # 本体被 clamp_position 推到可用区最上沿时，头顶在 -gap 处（见 tools/v35_preview.screen_check）
    head_y = -round(size * V2_FOOT_GAP_RATIO) if pushed_to_top else SCREEN_H // 2
    # 本体贴着左右边缘（最坏情况）
    center_x = SCREEN_W - MARGIN_X - size // 2 if side == "left" else MARGIN_X + size // 2
    bubble.place(QPoint(center_x, head_y), scale, side, 0)
    assert bubble.low == (side == "right" and pushed_to_top)
    shapes = O.circles(side, bubble.low)
    assert min(cy - r for _, cy, r in shapes) * scale + head_y >= 0
    assert min(cx - r for cx, _, r in shapes) * scale + center_x >= 0
    assert max(cx + r for cx, _, r in shapes) * scale + center_x <= SCREEN_W
    # 小窗包住全部三个圆
    for cx, cy, r in shapes:
        left, top = (cx - r) * scale - bubble.origin.x(), (cy - r) * scale - bubble.origin.y()
        assert left >= 0 and top >= 0
        assert left + 2 * r * scale <= bubble.width() and top + 2 * r * scale <= bubble.height()


@pytest.mark.parametrize("cheek", ["left", "right"])
def test_bubble_never_covers_the_flower_in_any_head_pose(qapp, cheek):  # noqa: F811
    """按花饰的实际像素扫描头姿全范围；花饰不跟着换边镜像，两张 rig 都量一次。"""
    from shion.v3_window import load_rig
    rig = load_rig(cheek)
    worst = sweep(Renderer(rig, .3), flower_points(rig), state_pose("working").apply(Pose()))
    assert len(worst) == 3 and min(worst.values()) >= FLOWER_MARGIN, worst


def test_dots_fit_inside_the_bubble_and_weigh_about_as_much_as_a_prop():
    span = 2 * (O.DOT_STEP + O.DOT_R)
    assert O.DOT_STEP + O.DOT_R < O.BUBBLE_R
    assert O.DOT_R == pytest.approx(2.0 * 1.7) and span >= O.PROP_SIZE


def test_content_switches_between_prop_and_dots_and_hides(bubble):
    bubble.parentWidget().show()
    bubble.place(QPoint(500, 500), 1.0, "left", 0)
    bubble.show_motion(Motion(prop="book"))
    assert bubble.isVisible() and bubble.active
    bubble.show_motion(Motion(dots=2))
    assert bubble.isVisible() and bubble.prop is None and bubble.dots == 2
    bubble.show_motion(Motion())
    assert not bubble.isVisible() and not bubble.active


def test_prop_pixmaps_are_lazy_small_and_rebuilt_when_the_size_changes(bubble):
    assert bubble._pixmaps == {}
    bubble.place(QPoint(500, 500), 320 / O.BASE_FIGURE, "left", 0)
    images = [bubble.pixmap(name) for name in PROP_OF_KIND.values()]
    assert not any(image.isNull() for image in images)
    assert sum(i.width() * i.height() * 4 for i in images) < 1024 * 1024
    first = bubble.pixmap("book")
    assert bubble.pixmap("book") is first
    bubble.place(QPoint(500, 500), 160 / O.BASE_FIGURE, "left", 0)
    assert bubble.pixmap("book").width() < first.width()
    assert list(bubble._pixmaps) == ["book"]
