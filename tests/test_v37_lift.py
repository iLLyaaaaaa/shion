"""3.7 S1：拎起新素材、阶段和钟摆；开关关闭时逐位不变。"""
import hashlib
import json
import os
from dataclasses import replace

import numpy as np
import pytest
from PIL import Image

from tests.v37_baseline import DATA, record
from tools.v3_lift_art import KEY, insert_section, strip_section
from v3proto.animation import Animator, Pose, Settings
from v3proto.lift import LiftParams, RETURN_TIME, FADE_TIME, art_weights, start_play, begin_lift, LiftState
from v3proto.render import DEFAULT_RIG, Renderer, Rig, to_pil

NAMES = {"arm_l_up", "arm_r_up", "arm_l_limp", "arm_r_limp", "leg_l_tucked", "leg_r_tucked",
         "leg_l_kick", "leg_r_kick", "body_lift", "body_under_lift"}


def quiet(**kwargs):
    return Settings(breath=False, blink=False, sway=False, lift_motion=True, **kwargs)


def run(path, duration, hz=120, settings=None):
    """path(t) -> (x, y)，None = 松手；逐帧返回 (t, pose, lift)。"""
    a = Animator(settings or quiet(expression="neutral"), now=0.)
    a.begin_lift((325., 586.), now=0., cheek=True)
    released, rows = False, []
    for i in range(round(duration * hz)):
        t = (i + 1) / hz
        point = path(t)
        if point is None and not released:
            a.release_lift(now=t)
            released = True
        elif point is not None:
            a.move_lift(point, point[0] * .2, now=t)
        rows.append((t, a.advance(1 / hz, now=t), a.lift))
    return rows


# ---- 开关关闭 ----
@pytest.mark.parametrize("name,settings", [("quiet", dict(breath=False, blink=False, sway=False)), ("full", {})])
def test_switch_off_matches_the_recording_from_before_the_change(name, settings):
    assert record(**settings) == json.loads(DATA.read_text(encoding="utf-8"))[name]


def test_switch_defaults_off_and_leaves_no_variant():
    assert Settings().lift_motion is False
    a = Animator(Settings(breath=False, blink=False, sway=False))
    a.begin_lift((325, 586), now=0.)
    a.move_lift((100, -100), 40, now=.1)
    pose = a.advance(.1, now=.2)
    assert a.lift.play is None and not pose.arm_art and not pose.leg_art


# ---- rig.json 和切片 ----
def test_rig_section_is_separate_and_files_match():
    data = json.loads(DEFAULT_RIG.read_text(encoding="utf-8"))
    parts = data[KEY]["parts"]
    assert set(parts) == NAMES and not NAMES & set(data["parts"])
    for name, p in parts.items():
        with Image.open(DEFAULT_RIG.parent / p["file"]) as im:
            assert im.mode == "RGBA" and list(im.size) == p["size"]
        assert p["replaces"] in data["parts"]
        assert p.get("pivot") == data["parts"][p["replaces"]].get("pivot")
        assert p["layer"] == ("front" if name.endswith("_up") else "body")


@pytest.mark.parametrize("eol", [b"\n", b"\r\n"])
def test_section_insert_is_byte_exact_and_repeatable(eol):
    base = eol.join([b"{", b' "a": 1,', b' "b": {', '  "c": "中"'.encode(), b" }", b"}", b""])
    once = insert_section(base, {"parts": {"x": [1, 2]}})
    assert strip_section(once) == base
    assert insert_section(once, {"parts": {"x": [1, 2]}}) == once
    assert json.loads(once)[KEY] == {"parts": {"x": [1, 2]}}


def test_rig_without_the_section_is_the_released_file():
    base = strip_section(DEFAULT_RIG.read_bytes()).replace(b"\r\n", b"\n")
    assert hashlib.sha256(base).hexdigest() == "24009d83fd791e7731019112012ac4f0a97b19f0c0c48ec9db73bacd45dab79c"


def test_body_patch_only_touches_old_arms_and_leg_remnants():
    from scipy import ndimage as nd
    from tools.v3_lift_art import FORCE, Z_GROW, below_hem, part_canvas, polygon
    rig = Rig()
    shape = (rig.size[1], rig.size[0])
    allowed = below_hem(shape)
    for s in "lr":
        allowed |= nd.binary_dilation(part_canvas(rig, "arm_" + s)[..., 3] > 0, iterations=Z_GROW + 4)
    for points in FORCE:
        allowed |= polygon(points, shape)
    for name in ("body", "body_under"):
        p = rig.data[KEY]["parts"][name + "_lift"]
        full = Image.new("RGBA", rig.size)
        full.paste(rig.lift_image(name + "_lift"), (p["x"], p["y"]))
        diff = np.any(np.asarray(full) != part_canvas(rig, name), -1)
        # 完全透明处的 RGB 不算
        diff &= (np.asarray(full)[..., 3] > 0) | (part_canvas(rig, name)[..., 3] > 0)
        assert not (diff & ~allowed).any()


# ---- 阶段 ----
def test_grab_struggle_limp_sequence_and_faces():
    rows = run(lambda t: (0., -60.), 4.)
    seen = []
    for t, pose, lift in rows:
        if not seen or seen[-1] != lift.play.phase:
            seen.append(lift.play.phase)
    assert seen == ["grab", "struggle", "limp"]
    at = lambda s: next(r for r in rows if r[0] >= s)
    assert at(.1)[1].reaction_face == "surprised"
    assert at(1.)[1].reaction_face == "angry" and at(1.)[1].arm_art == (("up", 1.),)
    assert at(3.5)[1].reaction_face == "bored" and at(3.5)[1].arm_art == (("limp", 1.),)
    swings = [p.arm_swing[0] for t, p, _ in rows if .5 < t < 2.4]
    assert max(swings) > 7 and min(swings) < -7 and max(map(abs, swings)) <= 8
    legs = [p.leg_swing for t, p, _ in rows if .5 < t < 2.4]
    assert max(l for l, _ in legs) > 8 and all(l * r <= 1e-6 for l, r in legs)  # 交替踢
    assert run(lambda t: (0., -60.), 3.5, settings=quiet(lift_params=LiftParams(limp_face="teary")))[-1][1].reaction_face == "teary"


def test_big_move_restarts_struggle_but_small_one_does_not():
    small = run(lambda t: (30 * np.sin(t), -60.), 5.)
    assert small[-1][2].play.phase == "limp"
    big = run(lambda t: (0. if t < 3.5 else min(200., (t - 3.5) * 900), -60.), 4.)
    assert big[-1][2].play.phase == "struggle"


def test_shaking_is_still_the_old_rule_and_uses_limp_arms():
    rows = run(lambda t: (150 * np.sin(t * 12), -60.), 2.5)
    lift = rows[-1][2]
    assert lift.dizzy and lift.play.phase == "dizzy"
    assert rows[-1][1].reaction_face == "dizzy" and rows[-1][1].arm_art == (("limp", 1.),)


def test_fast_lift_tucks_for_at_least_the_hold_then_straightens():
    rows = run(lambda t: (0., -10. if t < 1 else max(-200., -10 - (t - 1) * 1200)), 3.)
    tucked = [t for t, _, lift in rows if lift.play.tucked]
    assert tucked and tucked[-1] - tucked[0] >= .4 and tucked[-1] < 2.2
    assert rows[-1][1].leg_art == (("kick", 1.),)
    assert not any(l.play.tucked for _, _, l in run(lambda t: (0., -100 * t if t < 1 else min(0., -100 + (t - 1) * 800)), 2.))  # 往下放


def test_swap_crossfade_never_goes_see_through():
    for u in np.linspace(0, .06, 13):
        weights = dict(art_weights(("up", "limp", 0.), u, .06))
        assert max(weights.values()) == 1.
    assert art_weights(("up", "limp", 0.), .06, .06) == (("up", 1.),)


@pytest.mark.parametrize("pull,out", [(0., 0.), (20., 0.), (70., 9.), (120., 18.), (200., 18.)])
def test_raised_arms_give_way_to_a_stretched_cheek(pull, out):
    from v3proto.lift import arm_clearance
    p = LiftParams()
    assert arm_clearance((1., -1.), (("up", 1.),), pull, p) == pytest.approx((1 - out, -1 + out))
    assert arm_clearance((1., -1.), (("limp", 1.),), pull, p) == (1., -1.)


def test_held_stretch_moves_the_arms_out_in_the_animator():
    def mean(pull):
        a = Animator(quiet(expression="neutral"), now=0.)
        if pull:
            a.press((325., 586.), now=0.)
            a.drag((325. - pull, 586.))
        a.begin_lift((325., 586.), now=0., cheek=True)
        return np.mean([a.advance(.01, now=i / 100).arm_swing for i in range(1, 201)][100:], axis=0)
    out = mean(120) - mean(0)
    assert out == pytest.approx((-18, 18), abs=.5)


# ---- 钟摆 ----
def test_pendulum_follows_acceleration_overshoots_and_stays_bounded():
    rows = run(lambda t: (min(t, .5) * 400, -60.), 4.)
    roll = np.array([p.root_roll for _, p, _ in rows])
    t = np.array([r[0] for r in rows])
    assert roll[(t > .05) & (t < .25)].max() > 1      # 起步：脚落在后面
    after = roll[(t > .55) & (t < 2)]
    assert after.min() < -1 and after.max() > .5      # 停住后荡过头再回来
    assert abs(roll[-1]) < abs(after).max() * .3
    wild = run(lambda t: (240 * np.sign(np.sin(t * 25)), -60.), 2.)
    assert max(abs(p.root_roll) for _, p, _ in wild) <= 15


def test_pendulum_does_not_depend_on_the_frame_rate():
    path = lambda t: (200 * np.sin(t * 3), -60.)
    ends = [[p.root_roll for t, p, _ in run(path, 2., hz=hz) if abs(t * 4 - round(t * 4)) < 1e-9] for hz in (40, 60, 120)]
    assert np.abs(np.array(ends[0]) - ends[2]).max() < .8
    assert np.abs(np.array(ends[1]) - ends[2]).max() < .4


def test_legs_lag_behind_the_body():
    rows = run(lambda t: (0. if t < 3 else min(150., (t - 3) * 600), -60.), 3.2)
    _, pose, lift = rows[-1]
    assert pose.root_roll > .5 and pose.leg_swing[0] < 0  # 相对身体往回


# ---- 落地 ----
def landing(height):
    return run(lambda t: (0., -height * min(1., t / .3)) if t < .6 else None, 5.)


def test_normal_landing_squashes_pouts_and_ends_at_rest():
    rows = landing(90.)
    faces = [p.reaction_face for t, p, _ in rows if 1. < t < 1.9]
    assert set(faces) == {"angry"} and not any(p.star_effects for _, p, _ in rows)
    assert min(p.body_scale for t, p, _ in rows if t > .8) < .97
    assert rows[-1][1].is_rest and rows[-1][2].play is None


def test_far_landing_goes_dizzy_with_stars_and_airborne_hands_up():
    rows = landing(200.)
    air = [p for t, p, _ in rows if .7 < t < .8]
    assert all(p.reaction_face == "surprised" and p.arm_art[-1][0] == "up" for p in air)
    assert {p.reaction_face for t, p, _ in rows if 1. < t < 2.5} == {"dizzy"}
    assert any(p.star_effects for _, p, _ in rows)
    assert rows[-1][1].is_rest


def test_stalled_ui_does_not_stretch_the_landing():
    a = Animator(quiet(expression="neutral"), now=0.)
    a.begin_lift((325, 586), now=0.)
    a.move_lift((0, -90), 0, now=.3)
    a.release_lift(now=.6)
    a.advance(.01, now=.6 + RETURN_TIME + 2 + FADE_TIME)
    assert not a.lift.active


def test_regrab_in_the_air_keeps_tilt_and_art():
    a = Animator(quiet(expression="neutral"), now=0.)
    a.begin_lift((325, 586), now=0.)
    for i in range(1, 80):
        a.move_lift((i * 3., -100), i * .5, now=i / 100)
        a.advance(.01, now=i / 100)
    a.release_lift(now=.8)
    before = a.advance(.05, now=.85)
    a.begin_lift((325, 586), now=.85)
    after = a.advance(0.)
    assert after.root_roll == pytest.approx(before.root_roll) and after.arm_art == before.arm_art
    assert after.root_offset == pytest.approx(before.root_offset)


def test_touch_takeover_and_disable_drop_the_art():
    a = Animator(quiet(expression="neutral"), now=0.)
    a.begin_lift((325, 586), now=0.)
    a.advance(1., now=1.)
    a.release_lift(now=1.)
    a.stroke_head(12., now=1.1)
    a.advance(.2, now=1.3)
    a.advance(.1, now=1.4)
    assert not a.pose.arm_art and a.pose.reaction_face == "happy"
    a.advance(6., now=8.)
    assert a.pose.is_rest
    a.begin_lift((325, 586), now=8.)
    a.advance(.5, now=8.5)
    a.settings.lift = False
    a.advance(.1, now=8.6)
    assert a.lift.released_at is not None


# ---- 画面 ----
@pytest.fixture(scope="module")
def renderers():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield {side: Renderer(Rig(cheek_side=side), .3) for side in ("left", "right")}
    del app


@pytest.mark.parametrize("side", ["left", "right"])
def test_raised_hands_are_drawn_over_hair_and_cheek(renderers, side):
    r = renderers[side]
    s = Settings(expression="neutral", blink=False)
    for pull in ((0., 0.), (-60., -12.)):
        pose = Pose(pinch_delta=pull, reaction_face="angry", reaction_base="neutral",
                    arm_art=(("up", 1.),), leg_art=(("kick", 1.),))
        image = to_pil(r.render(s, pose)).convert("RGB")
        for x, y in ((240, 640), (840, 640)):  # 两只手心
            assert min(image.getpixel((round(x * .3), round(y * .3)))) > 215
        for x, y in ((330, 715), (760, 715)):  # 两条袖子
            assert max(image.getpixel((round(x * .3), round(y * .3)))) < 130


def test_static_fast_path_is_skipped_for_variants(renderers):
    r = renderers["left"]
    s = Settings(expression="neutral", breath=False, blink=False, sway=False)
    plain = Pose(reaction_face="angry", reaction_base="neutral")
    up = replace(plain, arm_art=(("up", 1.),), leg_art=(("kick", 1.),))
    assert to_pil(r.render(s, plain)).tobytes() != to_pil(r.render(s, up)).tobytes()


def test_holding_the_laptop_keeps_the_hold_art(renderers):
    r = renderers["left"]
    s = Settings(expression="neutral", arms="hold")
    pose = Pose(head_y=1.)
    up = replace(pose, arm_art=(("up", 1.),))
    assert to_pil(r.render(s, up)).tobytes() == to_pil(r.render(s, pose)).tobytes()


def test_textures_are_read_on_first_use_only():
    r = Renderer(Rig(), .15)
    assert not r.lift_textures
    r.render(Settings(), Pose(head_y=1.))
    assert not r.lift_textures


def test_begin_without_previous_play_starts_clean():
    s = start_play(begin_lift(LiftState(), 0., "neutral", (0, 0), Pose()), LiftState(), LiftParams(), 0.)
    assert s.play.roll == 0 and s.play.arm[0] == "default"
