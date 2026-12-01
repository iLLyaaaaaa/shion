"""气泡小窗：方向、花饰规则、不出屏、不碰人物轮廓、道具缓存。离屏。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from dataclasses import replace
import math

import numpy as np
import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QWidget
from scipy.ndimage import distance_transform_edt

from shion import work_overlay as O
from shion.pet_window import MARGIN_X
from shion.v3_display import V2_FOOT_GAP_RATIO, state_pose
from shion.work_motion import PROP_OF_KIND, Motion
from tests.test_controller import qapp  # noqa: F401
from tools.v35_preview import SIZES
from tools.work_motion_preview import FIGURE_HEIGHT, pil_image
from v3proto.animation import Pose, Settings
from v3proto.render import Renderer

SCREEN_W, SCREEN_H = 1920, 1040
HEAD_CENTER_Y = 75  # 260 基准单位：头顶往下到头部中心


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
        distances = [math.hypot(x, y - HEAD_CENTER_Y) for x, y, _ in (main, *tail)]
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


# 轮廓检查用的网格（260 基准单位，原点 = 静止时的头顶中心）
GRID_X, GRID_Y = (-240, 240), (-110, 200)
VISIBLE_GAP = 3.0  # 描边外缘到人物像素至少留这么多


def character_distance(side):
    """每个网格点到人物像素的距离：歪头 ±6°、下沉 / 点头到 19、呆毛回弹 ±4° 的轮廓并集。"""
    from shion.v3_window import load_rig
    rig = load_rig(side)
    renderer = Renderer(rig, .3)
    k = FIGURE_HEIGHT / (rig.v3_foot[1] - rig.v3_visible[1])
    base = state_pose("working").apply(Pose())
    settings = Settings(expression="neutral", pinch=False, sway=False, blink=False, breath=False, arms="hold")
    mask = np.zeros((GRID_Y[1] - GRID_Y[0], GRID_X[1] - GRID_X[0]), bool)
    for roll in (-6.0, -3.0, 0.0, 3.0, 6.0):
        for down in (0.0, 11.0, 19.0):
            for ahoge in (-4.0, 0.0, 4.0):
                pose = replace(base, head_roll=roll, head_y=base.head_y + down, angles={"ahoge": ahoge})
                ys, xs = np.nonzero(np.asarray(pil_image(renderer.render(settings, pose)))[..., 3] > 40)
                ix = np.round((xs / renderer.scale - rig.v3_foot[0]) * k - GRID_X[0]).astype(int)
                iy = np.round((ys / renderer.scale - rig.v3_visible[1]) * k - GRID_Y[0]).astype(int)
                keep = (ix >= 0) & (ix < mask.shape[1]) & (iy >= 0) & (iy < mask.shape[0])
                mask[iy[keep], ix[keep]] = True
    return distance_transform_edt(~mask)


@pytest.mark.parametrize("side, lows", [("left", (False,)), ("right", (False, True))])
def test_bubble_never_touches_hair_or_flower_in_any_head_pose(qapp, side, lows):  # noqa: F811
    distance = character_distance(side)
    for low in lows:
        for x, y, r in O.circles(side, low):
            gap = distance[round(y) - GRID_Y[0], round(x) - GRID_X[0]] - r - O.BUBBLE_LINE_WIDTH / 2
            assert gap >= VISIBLE_GAP, (side, low, (x, y, r), gap)


@pytest.mark.parametrize("side, low", [("left", False), ("right", False), ("right", True)])
def test_the_thick_outlines_do_not_merge(side, low):
    """大气泡和两个小泡泡之间，扣掉描边后仍看得见缝。"""
    shapes = O.circles(side, low)
    for (x0, y0, r0), (x1, y1, r1) in zip(shapes, shapes[1:]):
        assert math.hypot(x1 - x0, y1 - y0) - r0 - r1 - O.BUBBLE_LINE_WIDTH >= 0.5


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
