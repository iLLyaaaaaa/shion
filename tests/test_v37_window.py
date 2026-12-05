"""3.7 S2：拎起新动作接进真实窗口。离屏、假时钟、真实鼠标事件。"""
from dataclasses import replace

import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF

import shion.v3_window as v3_window
from shion.v3_display import draw_key, logical_scale
from shion.v3_layers import render_affine
from shion.v3_prewarm import InlineExecutor
from tests.test_controller import env  # noqa: F401  (fixture)
from tests.test_v3_display import make, qapp  # noqa: F401
from tests.test_v3_gestures import _clipped, find, gmove, grelease, press, release
from v3proto.animation import Pose, Settings
from v3proto.lift import (FADE_TIME, RETURN_TIME, WINDOW_BIG_DISTANCE, WINDOW_BIG_SPEED, WINDOW_FAR_DISTANCE,
                          WINDOW_TUCK_SPEED, WINDOW_VELOCITY_CAP, LiftParams)
from v3proto.render import to_pil

DT = 1 / 60


@pytest.fixture(autouse=True)
def inline(monkeypatch):
    monkeypatch.setattr(v3_window, "PREWARM_EXECUTOR", InlineExecutor())


class Held:
    """真窗口 + 像控制器那样切状态（拎起 → drag，落地 → end_state）。"""

    def __init__(self, qapp, height=200, dpr=1.0, state="idle", end="idle", side="left", at=(600, 250)):
        self.w, self.t = make(qapp, height, dpr)
        w = self.w
        if side == "right":
            w._v3_side, w._v3_rig = "right", v3_window.shared_rig("right")
            w._apply_scale(dpr)
        w.set_state(state, animate=False)
        w.drag_started.connect(lambda: w.set_state("drag"))
        w.drag_finished.connect(lambda: w.set_state(end))
        w.move(*at)
        self.step(.2)
        start = self.start = find_side(w, side)
        self.g0 = w.mapToGlobal(start)
        press(w, start)
        self.to(0, -20)
        assert w.lifting

    def step(self, seconds=DT):
        self.t[0] += seconds
        self.w.advance_to(self.t[0])

    def run(self, seconds, each=None):
        for _ in range(round(seconds / DT)):
            self.step()
            if each:
                each()

    def to(self, dx, dy):
        self.at = (dx, dy)
        gmove(self.w, self.g0, dx, dy)

    def drop(self):
        grelease(self.w, self.g0, *self.at)

    def fling(self):
        """快速横甩后松手：450 px/s 以上就下落。"""
        x, y = self.at
        for i in range(1, 7):
            self.to(x + 14 * i, y)
            self.step()
        self.drop()
        assert self.w.is_falling

    @property
    def lift(self):
        return self.w._v3_animator.lift

    @property
    def pose(self):
        return self.w._v3_pose


def find_side(w, side):
    if side == "left":
        return find(w, "cheek")
    points = [(x, y) for y in range(0, w.height(), 3) for x in range(0, w.width(), 3)
              if w._v3_hit(QPointF(x, y))[0] == "cheek"]
    cx, cy = np.mean(points, axis=0)
    return QPoint(*min(points, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2))


# ---- 真 Controller：切到 drag 状态不能取消拎起（3.7 之前会，拎起 2 帧就没了）----
@pytest.mark.parametrize("new", (True, False))
def test_the_controller_switching_to_drag_does_not_cancel_the_lift(env, new):  # noqa: F811
    w = env.win
    w._v3_settings.lift_motion = new
    w.move(300, 300)
    env.advance(.2)
    start = find(w, "cheek")
    g0 = w.mapToGlobal(start)
    press(w, start)
    gmove(w, g0, 0, -30)
    assert w.sprite_name == "drag" and w.lifting
    if not new:  # 关掉新动作：和 3.6 一样，drag 状态换表情就把拎起取消了
        for _ in range(3):
            env.advance(DT)
            gmove(w, g0, 0, -30)
        assert not w._v3_animator.lift.active
        grelease(w, g0, 0, -30)
        return
    for i in range(60):
        env.advance(DT)
        gmove(w, g0, 0, -30)
        assert w._v3_animator.lift.held, i
    assert w._v3_animator.pose.reaction_face == "angry"
    grelease(w, g0, 0, -30)
    for _ in range(12):
        env.advance(DT)
        assert w._v3_animator.lift.active


def test_the_controller_gets_dizzy_after_three_shakes_again(env):  # noqa: F811
    w = env.win
    w.move(500, 300)
    env.advance(.2)
    start = find(w, "cheek")
    g0 = w.mapToGlobal(start)
    press(w, start)
    gmove(w, g0, 0, -30)
    for i in range(16):
        gmove(w, g0, 60 if i // 2 % 2 else -60, -30)
        for _ in range(6):
            env.advance(DT)
    assert w._v3_animator.lift.dizzy
    env.advance(.3)
    grelease(w, g0, 0, -30)
    assert env.win.sprite_name == "dizzy"
    for _ in range(20):
        env.advance(DT)
    assert w._v3_animator.lift.active and w._v3_animator.lift.base == "dizzy"


@pytest.mark.parametrize("end,base", (("idle", "neutral"), ("working", "neutral"), ("dizzy", "dizzy")))
def test_a_new_state_after_release_only_changes_the_face_to_fade_back_to(qapp, end, base):  # noqa: F811
    h = Held(qapp, end=end)
    h.run(1.0)
    h.drop()
    h.run(.3)
    assert h.lift.active and h.lift.base == base and h.pose.reaction_face == "angry"
    h.run(2.2)
    assert not h.lift.active and h.w._v3_settings.expression == base
    h.w.close()


# ---- 换算 ----
@pytest.mark.parametrize("height,scale", ((160, .10691), (200, .13364), (260, .17373)))
@pytest.mark.parametrize("dpr", (1.0, 1.5))
def test_thresholds_are_fixed_logical_pixels_for_every_height_and_dpr(qapp, height, scale, dpr):  # noqa: F811
    h = Held(qapp, height, dpr)
    p, s = h.lift.play.params, h.w._v3_scale
    assert s == pytest.approx(scale, abs=1e-5) == logical_scale(height, 1403)
    assert p.big_speed * s == pytest.approx(WINDOW_BIG_SPEED) and p.big_distance * s == pytest.approx(WINDOW_BIG_DISTANCE)
    assert p.tuck_speed * s == pytest.approx(WINDOW_TUCK_SPEED)
    assert p.velocity_cap * s == pytest.approx(WINDOW_VELOCITY_CAP)
    assert p.far_distance == WINDOW_FAR_DISTANCE and p.window_landing and p.squash == 0
    assert LiftParams().velocity_cap == 2200 and not LiftParams().window_landing
    h.drop()
    h.w.close()


def swing(qapp, height, speed, per_frame=1, dpr=1.0):  # noqa: F811
    """以 speed 逻辑像素/秒右移 0.3 秒再停，返回 (最大摆角, 最大横向速度的逻辑值)。"""
    h = Held(qapp, height, dpr, at=(200, 250))
    h.run(.4)
    rolls, speeds = [], []
    for i in range(1, 80):
        for k in range(per_frame):
            moved = min(i - 1 + (k + 1) / per_frame, 18) * DT * speed
            h.to(round(moved), -20)
        h.step()
        rolls.append(abs(h.pose.root_roll))
        speeds.append(abs(h.lift.play.vx) * h.w._v3_scale)
    h.drop()
    h.w.close()
    return max(rolls), max(speeds)


def test_the_pendulum_swings_the_same_for_every_height_and_dpr(qapp):  # noqa: F811
    results = [swing(qapp, height, 600, dpr=dpr) for height in (160, 200, 260) for dpr in (1.0, 1.5)]
    assert all(r == pytest.approx(results[0], rel=.02) for r in results)
    assert 4 < results[0][0] < 14


def test_a_1000hz_mouse_gives_the_same_speed_as_a_60hz_one(qapp):  # noqa: F811
    slow, fast = swing(qapp, 200, 600), swing(qapp, 200, 600, per_frame=16)
    assert fast == pytest.approx(slow, rel=.03) and slow[1] == pytest.approx(600, rel=.06)


def test_speed_is_not_saturated_and_the_angle_is_soft_limited(qapp):  # noqa: F811
    rolls = [swing(qapp, 200, speed) for speed in (300, 600, 1200, 2400)]
    assert all(a[0] < b[0] for a, b in zip(rolls, rolls[1:])) and rolls[-1][0] <= 15
    assert rolls[-1][1] > 2100 and rolls[-1][1] < WINDOW_VELOCITY_CAP


def test_small_moves_do_not_restart_the_struggle_but_big_ones_do(qapp):  # noqa: F811
    h = Held(qapp)
    h.run(3.2)
    assert h.lift.play.phase == "limp" and h.pose.arm_art == (("limp", 1.0),) and h.pose.reaction_face == "bored"
    for i in range(1, 31):                                  # 120 px/s：慢慢挪
        h.to(2 * i, -20)
        h.step()
    assert h.lift.play.phase == "limp"
    for i in range(1, 13):                                  # 900 px/s
        h.to(60 + 15 * i, -20)
        h.step()
    assert h.lift.play.phase == "struggle"
    h.drop()
    h.w.close()


def test_pulling_up_fast_tucks_the_legs(qapp):  # noqa: F811
    h = Held(qapp, at=(600, 350))
    h.run(.5)
    for i in range(1, 16):                                  # 600 px/s
        h.to(0, -20 - 10 * i)
        h.step()
    assert h.pose.leg_art == (("tucked", 1.0),)
    h.run(1.0)
    assert h.pose.leg_art == (("kick", 1.0),)
    h.drop()
    h.w.close()


# ---- 落地 ----
def test_a_slow_release_pouts_in_place_and_returns(qapp):  # noqa: F811
    h = Held(qapp)
    h.run(1.0)
    seen = set()
    h.drop()
    h.run(.1, lambda: seen.add(h.lift.play.airborne))
    assert seen == {False} and h.lift.play.drop == 0 and h.pose.reaction_face == "angry"
    h.run(max(RETURN_TIME, 1.2) + FADE_TIME + .2)
    assert not h.lift.active and not h.pose.arm_art and not h.pose.leg_art
    h.w.close()


@pytest.mark.parametrize("distance,far", ((120, False), (290, False), (330, True)))
def test_a_fall_lands_when_the_window_does_and_far_means_screen_distance(qapp, distance, far):  # noqa: F811
    h = Held(qapp)
    w = h.w
    h.run(.6)
    floor = w._screen_avail(w.geometry().center()).bottom() + 1 - w.height() + 6
    h.to(0, floor - distance - w.y() - 20)
    h.run(.6)
    h.fling()
    air = []
    for _ in range(200):
        h.step()
        if not w.is_falling:
            break
        air.append((h.pose.reaction_face, h.pose.arm_art[-1][0], h.lift.play.landed_at))
    assert air and all(row == ("surprised", "up", None) for row in air)
    assert h.lift.play.landed_at is not None and h.lift.play.far is far
    assert h.lift.play.drop == pytest.approx(distance, abs=3)
    h.step()
    assert h.pose.reaction_face == ("dizzy" if far else "angry")
    assert bool(h.pose.star_effects) is far
    assert w.sprite_name == "idle"                         # 只影响画面，不进 dizzy 状态
    h.run(1.0)
    assert h.lift.active and h.lift.fade == 0               # 从着地算起，不从松手算起
    h.run(2.0)
    assert not h.lift.active
    w.close()


def test_landing_uses_the_window_squash_only(qapp):  # noqa: F811
    h = Held(qapp)
    h.run(.6)
    h.fling()
    while h.w.is_falling:
        h.step()
    scales, bodies = [], []
    h.run(.4, lambda: (scales.append(h.w._frame.sy), bodies.append(h.lift.body.position)))
    assert min(scales) < .97 and max(map(abs, bodies)) < .01
    h.w.close()


def test_pressing_a_falling_pet_does_not_land_her_in_mid_air(qapp):  # noqa: F811
    h = Held(qapp, at=(600, 40))
    w = h.w
    h.run(.6)
    h.fling()
    h.run(.45)
    assert w.is_falling and h.lift.play.airborne
    body = find(w, "body")
    press(w, body)
    h.run(.5)
    assert not w.is_falling and h.lift.play.landed_at is None and h.lift.play.airborne
    caught_at = w.y()
    release(w, body)
    for _ in range(200):
        h.step()
        if not w.is_falling:
            break
        assert h.lift.play.landed_at is None
    assert h.lift.play.landed_at is not None and h.lift.play.drop == pytest.approx(w.y() - caught_at, abs=1)
    w.close()


def test_switched_off_the_canvas_and_hit_test_are_the_same_as_3_6(qapp):  # noqa: F811
    w, _ = make(qapp, 260)
    tilted = replace(w._v3_animator.pose, root_roll=10.0)
    assert w._v3_padding(tilted) != (0.0, 0.0, 0.0, 0.0)
    w._v3_settings.lift_motion = False      # 关掉新动作：倾斜也不加留白、不上移（3.6 的画布和命中）
    assert w._v3_padding(tilted) == (0.0, 0.0, 0.0, 0.0) and w._v3_lift_rise(tilted) == 0.0
    w.close()


def test_losing_focus_while_lifted_still_ends(qapp):  # noqa: F811
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QFocusEvent
    h = Held(qapp)
    h.run(.5)
    h.w.focusOutEvent(QFocusEvent(QEvent.FocusOut))
    h.run(.5)
    assert h.lift.active and h.lift.play.landed_at is None  # 鼠标还按着：等松开
    h.drop()
    h.run(3.0)
    assert not h.lift.active
    h.w.close()


# ---- 抱电脑 ----
def test_laptop_is_put_away_while_held_and_skips_every_variant_after_release(qapp):  # noqa: F811
    h = Held(qapp, state="working", end="working")
    h.run(1.0)
    assert h.w._v3_settings.arms == "default" and h.pose.arm_art == (("up", 1.0),)
    h.drop()
    seen = []
    h.run(.6, lambda: seen.append((h.w._v3_settings.arms, h.pose.arm_art, h.pose.leg_art, h.pose.leg_swing)))
    assert set(seen) == {("hold", (), (), (0., 0.))} and h.pose.reaction_face == "angry"
    h.w.close()


@pytest.fixture(scope="module")
def renderer(qapp):  # noqa: F811
    from v3proto.render import Renderer, Rig
    return Renderer(Rig(), .3)


def pixels(image):
    return np.asarray(to_pil(image)).astype(int)


@pytest.mark.parametrize("roll", (0., 6.))
def test_both_paths_draw_raised_arms_the_same(renderer, roll):
    settings = Settings(expression="neutral", breath=False, blink=False, sway=False)
    pose = Pose(arm_art=(("up", 1.),), leg_art=(("tucked", 1.),), arm_swing=(5., -5.), root_roll=roll)
    pad = (48., 72., 48., 64.)
    affine = pixels(render_affine(renderer, settings, pose, pad))
    mesh = pixels(renderer.render(settings, pose, padding=pad))
    assert affine.shape == mesh.shape
    bare = pixels(render_affine(renderer, settings, replace(pose, arm_art=()), pad))
    # 两条路径的头发边缘本来就差几十个像素；加上手臂不能多出来
    bare_mesh = pixels(renderer.render(settings, replace(pose, arm_art=()), padding=pad))
    assert (np.abs(affine - mesh).max(-1) > 24).sum() <= (np.abs(bare - bare_mesh).max(-1) > 24).sum()
    assert (np.abs(affine - bare).max(-1) > 24).sum() > 500


@pytest.mark.parametrize("paint", (render_affine, lambda r, s, p: r.render(s, p)))
def test_both_paths_skip_the_whole_set_while_holding_the_laptop(renderer, paint):
    settings = Settings(expression="neutral", arms="hold", breath=False, blink=False, sway=False)
    art = Pose(head_roll=1., arm_art=(("up", 1.),), leg_art=(("tucked", 1.),), arm_swing=(5., 5.), leg_swing=(9., 9.))
    assert np.array_equal(pixels(paint(renderer, settings, art)), pixels(paint(renderer, settings, Pose(head_roll=1.))))


def test_draw_key_sees_variants_and_swing():
    base = Pose(arm_art=(("up", 1.),), leg_art=(("kick", 1.),))
    key = lambda pose: draw_key("neutral", pose, .3, ())
    for changed in (dict(arm_art=(("limp", 1.),)), dict(arm_art=(("up", .5),)), dict(leg_art=(("tucked", 1.),)),
                    dict(arm_swing=(1., 0.)), dict(leg_swing=(0., 1.))):
        assert key(replace(base, **changed)) != key(base), changed
    assert key(replace(base, arm_swing=(.01, 0.))) == key(base)


# ---- 裁剪 ----
@pytest.mark.parametrize("height", (160, 200, 260, 320))
@pytest.mark.parametrize("side", ("left", "right"))
def test_nothing_is_cut_at_full_swing(qapp, height, side):  # noqa: F811
    h = Held(qapp, height, side=side)

    def check():
        image = np.asarray(to_pil(h.w._v3_image))[..., 3]
        edges = max(int((edge > 60).sum()) for edge in (image[0], image[-1], image[:, 0], image[:, -1]))
        assert edges == 0 and _clipped(h.w) == 0
        # 窗口边上也没有不透明像素
        window = np.asarray(to_pil(h.w.render_frame()))[..., 3]
        assert max((e > 60).sum() for e in (window[0], window[-1], window[:, 0], window[:, -1])) == 0

    top = 0
    for i in range(90):                                     # 左右大幅甩，再快速上提
        h.to(round(160 * np.sin(i / 60 * 7.5)), -20 - (6 * max(0, i - 70)))
        h.step()
        top = max(top, abs(h.pose.root_roll))
        check()
    assert top > 9
    h.drop()
    h.run(.5, check)
    h.w.close()


# ---- 素材 ----
def test_art_is_loaded_on_the_first_lift_only_and_the_sources_are_dropped(qapp, monkeypatch):  # noqa: F811
    from v3proto import render
    monkeypatch.setattr(render, "_LIFT_ART", {})
    w, t = make(qapp)
    t[0] += 1
    w.advance_to(t[0])
    assert not w._v3_renderer.lift_textures and not render._LIFT_ART
    press(w, find(w, "cheek"))
    assert not w._v3_renderer.lift_textures                  # 只按下不算
    w._v3_start_lift()
    assert w._v3_lift_art_ready() and len(w._v3_renderer.lift_textures) == 10 and not render._LIFT_ART
    w.close()


class Later(InlineExecutor):
    """先不做，等 finish()。"""
    jobs: list = []

    def submit(self, fn, *args):
        from concurrent.futures import Future
        if fn.__name__ != "load_lift_art":
            return super().submit(fn, *args)
        future = Future()
        self.jobs.append((future, fn))
        return future


def test_until_the_art_is_ready_the_old_parts_are_drawn(qapp, monkeypatch):  # noqa: F811
    executor = Later()
    executor.jobs = []
    monkeypatch.setattr(v3_window, "PREWARM_EXECUTOR", executor)
    h = Held(qapp)
    h.run(.6)
    assert len(executor.jobs) == 1 and not h.pose.arm_art and not h.pose.leg_art and h.pose.reaction_face == "angry"
    future, fn = executor.jobs[0]
    future.set_result(fn())
    h.step()
    assert h.pose.arm_art == (("up", 1.0),)
    h.drop()
    h.w.close()


def test_a_missing_file_keeps_the_old_parts_and_warns_once(qapp, monkeypatch, caplog):  # noqa: F811
    from v3proto.render import Renderer

    def broken(self):
        raise OSError("no file")
    monkeypatch.setattr(Renderer, "load_lift_art", broken)
    h = Held(qapp)
    h.run(.6)
    assert not h.pose.arm_art and h.lift.held and h.pose.reaction_face == "angry"
    assert sum("拎起素材" in r.message for r in caplog.records) == 1
    h.drop()
    h.w.close()


def test_the_real_loader_runs_off_the_main_thread(monkeypatch):
    import threading
    monkeypatch.setattr(v3_window, "PREWARM_EXECUTOR", None)
    assert v3_window._run_once(threading.current_thread).result(5) is not threading.main_thread()
    assert isinstance(v3_window._run_once(lambda: 1 / 0).exception(5), ZeroDivisionError)


def test_the_environment_switch(qapp, monkeypatch):  # noqa: F811
    w, _ = make(qapp)
    assert w._v3_settings.lift_motion is True
    w.close()
    monkeypatch.setenv(v3_window.LIFT_MOTION_ENV, "0")
    w, _ = make(qapp)
    assert w._v3_settings.lift_motion is False
    w.close()


def test_shipped_files_include_the_lift_art():
    from pathlib import Path
    from tools.v3_bundle_files import v3_files
    root = Path(__file__).resolve().parent.parent
    assert len([f for f in v3_files(root) if f.startswith("assets/sprites/v3/lift/")]) == 10


@pytest.mark.parametrize("side", ("left", "right"))
@pytest.mark.parametrize("name,phase", (("lift-struggle", "struggle"), ("lift-limp", "limp"),
                                        ("lift-tuck", "struggle"), ("lift-dizzy", "dizzy")))
def test_snapshot_stages(qapp, name, phase, side):  # noqa: F811
    from shion import app
    scene = app.SnapshotScene("idle", 200, side=side)
    try:
        app.apply_snapshot_lift(scene, name)
        assert scene.win._v3_animator.lift.play.phase == phase
        assert bool(dict(scene.win._v3_pose.leg_art).get("tucked")) is (name == "lift-tuck")
    finally:
        scene.close()
