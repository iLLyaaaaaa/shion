"""Work previews and V3 gestures share coordinate and face-plate invariants."""
from dataclasses import replace

import numpy as np
import pytest
from scipy.ndimage import binary_dilation

from shion.v3_prewarm import BLINK_LEVELS
from shion.work_motion import FOCUS_DROP, Face, Motion
from tools.work_motion_preview import face_alias, simulation
from v3proto.animation import Pose, Settings
from v3proto.face import BLINK_MASK_LEVELS, _blink_plate, painted_lash_residue, plate_face
from v3proto.motion import pivot_matrix, transform_point, translation
from v3proto.render import Renderer, Rig, to_pil


@pytest.fixture(scope="module", params=("left", "right"))
def standing_renderer(request):
    return Renderer(Rig(cheek_side=request.param), .4)


def test_work_head_motion_transforms_all_composed_layers(standing_renderer, monkeypatch):
    renderer = standing_renderer
    rig, surface = renderer.rig, renderer.head_surface
    # Reference-position markers stand in for the independently authored layers.
    points = ((415, 370), (492, 232), (803, 350), (821, 499),
              (482, 512), (554, 601), (375, 569), (691, 570))
    colors = ((17, 249, 128), (79, 61, 234), (152, 243, 39), (27, 216, 244),
              (110, 221, 74), (248, 144, 29), (201, 24, 251), (41, 117, 193))
    head = np.zeros((surface.h, surface.w, 4), dtype=np.uint8)
    for (x, y), color in zip(points, colors):
        px, py = (round((x - surface.x) * renderer.scale),
                  round((y - surface.y) * renderer.scale))
        head[py-3:py+4, px-3:px+4] = (*color, 255)
    monkeypatch.setattr(surface, "compose", lambda settings, pose: head)
    monkeypatch.setattr(surface, "occupancy", None)

    tilt = next(m for m, _ in simulation("tilt", 42) if abs(m.head_roll) > 4)
    poses = (Motion(head_y=FOCUS_DROP), tilt)
    for motion in poses:
        pose = Pose(head_roll=motion.head_roll, head_y=motion.head_y)
        output = np.asarray(to_pil(renderer.render(Settings(), pose)))
        expected = translation(0, motion.head_y) @ pivot_matrix(rig.pivots["neck"], motion.head_roll)
        for point, color in zip(points, colors):
            ys, xs = np.where(np.all(output[:, :, :3] == color, axis=2) & (output[:, :, 3] == 255))
            assert len(xs) >= 4
            target = transform_point(expected, point) * renderer.scale
            assert [xs.mean(), ys.mean()] == pytest.approx(target, abs=1.2)


def test_work_preview_eye_variant_keeps_the_painted_face(standing_renderer):
    rig = standing_renderer.rig
    alias = face_alias(rig, Face(), 2)
    original, origin = plate_face(rig, "neutral", 1)
    edited, edited_origin = plate_face(rig, alias, 1)
    assert origin == edited_origin
    a, b = np.asarray(original), np.asarray(edited)
    changed = np.any(a != b, axis=2)
    assert changed.any()
    # The displaced eyes must stay within the union of their source windows.
    eye_windows = np.zeros(changed.shape, dtype=bool)
    for name in rig.face_parts("neutral"):
        part = rig.parts[name]
        if part["role"].startswith("eye"):
            x, y = part["x"] - origin[0], part["y"] - origin[1]
            w, h = part["size"]
            eye_windows[y:y+h+2, x:x+w] = True
    assert not changed[~eye_windows].any()


def test_tilt_blink_does_not_replace_the_painted_area_around_eyes(standing_renderer):
    rig = standing_renderer.rig
    original, _ = plate_face(rig, "neutral", 1)
    rest = np.asarray(_blink_plate(rig, "neutral", 1)[0], dtype=int)
    swept = np.zeros(rest.shape[:2], dtype=bool)
    for level in BLINK_MASK_LEVELS:
        swept |= np.abs(rest - np.asarray(_blink_plate(rig, "neutral", level)[0], dtype=int)).max(axis=2) > 2
    lash = painted_lash_residue(rig, "neutral", original, _blink_plate(rig, "neutral", 1)[0],
                                plate_face(rig, "neutral", 1)[1])
    eye_motion = binary_dilation(swept | lash, iterations=2)
    for level in BLINK_MASK_LEVELS:
        result, _ = plate_face(rig, "neutral", level)
        changed = np.any(np.asarray(original) != np.asarray(result), axis=2)
        assert not changed[~eye_motion].any(), level
    assert changed.any()


def test_closed_eye_drops_the_painted_upper_lash(standing_renderer):
    """带泪表情左眼上缘那条只画在原画脸板上的眼线，闭眼时不能留下。"""
    rig = standing_renderer.rig
    opened, origin = plate_face(rig, "teary", 1)
    rebuilt = _blink_plate(rig, "teary", 1)[0]
    lash = painted_lash_residue(rig, "teary", opened, rebuilt, origin)
    assert lash.sum() > 300
    closed = np.asarray(plate_face(rig, "teary", .1)[0], dtype=int)
    expected = np.asarray(_blink_plate(rig, "teary", .1)[0], dtype=int)
    assert np.abs(closed - expected)[lash].max() <= 1
    # 刘海遮罩里的发梢不算眼线
    box = (origin[0], origin[1], origin[0] + opened.width, origin[1] + opened.height)
    assert not lash[np.asarray(rig.fringe_mask.crop(box)) > 0].any()


def test_blink_mask_levels_match_the_runtime_levels():
    assert list(BLINK_MASK_LEVELS) == pytest.approx([level for level in BLINK_LEVELS if level < 1.0])


def test_every_blink_level_stays_inside_the_mask(standing_renderer):
    """每个眨眼档相对睁眼有变化的像素都在遮罩里，半闭眼时眼线不缺段。"""
    rig = standing_renderer.rig
    faces = [face for face in rig.faces if face in rig.expression_plates]
    assert "neutral" in faces
    for face in faces:
        plate_face(rig, face, .5)
        mask = np.asarray(rig._blink_regions[face]) > 0
        rest = np.asarray(_blink_plate(rig, face, 1)[0], dtype=int)
        for level in BLINK_LEVELS[:-1]:
            frame = np.asarray(_blink_plate(rig, face, level)[0], dtype=int)
            missed = (np.abs(rest - frame).max(axis=2) > 2) & ~mask
            assert not missed.any(), (face, level, int(missed.sum()))


@pytest.mark.parametrize("reaction", (None, "happy"))
def test_blink_keeps_neck_transform_and_non_eye_face_at_fixed_pose(standing_renderer, reaction):
    renderer = standing_renderer
    surface = renderer.head_surface
    settings = Settings(expression="neutral")
    pose = Pose(head_x=2, head_y=8, head_roll=-3.7, angles={"ahoge": .5}, reaction_face=reaction)
    closed = replace(pose, eye_scale=.1)

    for opened_mesh, closed_mesh in zip(surface.mesh(pose)[1:], surface.mesh(closed)[1:]):
        assert np.array_equal(opened_mesh, closed_mesh)
    open_image = np.asarray(to_pil(renderer.render(settings, pose)))
    closed_image = np.asarray(to_pil(renderer.render(settings, closed)))
    diff = np.any(open_image != closed_image, axis=2)
    assert diff.any()
    # Outside the eye band, the actual composited pixels cannot jump to a different pose.
    ys, xs = np.where(diff)
    inverse = np.linalg.inv(translation(pose.head_x, pose.head_y)
                            @ pivot_matrix(renderer.rig.pivots["neck"], pose.head_roll))
    rig_points = inverse @ np.stack((xs / renderer.scale, ys / renderer.scale, np.ones(len(xs))))
    assert rig_points[1].min() > 425
    assert rig_points[1].max() < 580


# ---- 3.5 打字抬手帧 ----
def _hold_settings(**kwargs):
    return Settings(expression="neutral", pinch=False, sway=False, blink=False, breath=False,
                    arms="hold", **kwargs)


@pytest.mark.parametrize("head_y", [0.0, FOCUS_DROP])
def test_typing_frame_differs_only_around_the_hands(standing_renderer, head_y):
    """静止（rest_cache）和合成两条路径：抬手帧和按下帧只在 arms_hold 框里不同。"""
    renderer, pose = standing_renderer, Pose(head_y=head_y)
    down, up = (np.asarray(to_pil(renderer.render(_hold_settings(typing_up=flag), pose)), np.int16)
                for flag in (False, True))
    changed = np.abs(down - up).max(axis=2) > 8
    assert changed.sum() > 50
    part, k = renderer.rig.parts["arms_hold"], renderer.scale
    ys, xs = np.nonzero(changed)
    assert xs.min() >= part["x"] * k - 2 and xs.max() <= (part["x"] + part["size"][0]) * k + 2
    assert ys.min() >= part["y"] * k - 2 and ys.max() <= (part["y"] + part["size"][1]) * k + 2
    # 手部只占整块手臂的一小部分
    assert np.ptp(xs) < part["size"][0] * k * 0.6 and np.ptp(ys) < part["size"][1] * k * 0.6
    again = np.asarray(to_pil(renderer.render(_hold_settings(), pose)), np.int16)
    assert np.array_equal(again, down)  # 缓存没有串帧


def test_rest_cache_and_draw_key_include_the_typing_flag(standing_renderer):
    from shion.v3_display import draw_key
    renderer = standing_renderer
    for flag in (False, True):
        renderer.render(_hold_settings(typing_up=flag), Pose())
    assert {key[3] for key in renderer.rest_cache if key[2] == "hold"} == {False, True}
    keys = [draw_key("neutral", Pose(), 0.4, (), "hold", flag) for flag in (False, True)]
    assert keys[0] != keys[1]


def test_typing_frame_is_loaded_only_when_first_needed_and_shared_by_both_sides(monkeypatch):
    from v3proto import render
    monkeypatch.setattr(render, "_TYPING_UP", {})
    rigs = [Rig(cheek_side=side) for side in ("left", "right")]
    renderers = [Renderer(rig, .2) for rig in rigs]
    for renderer in renderers:
        renderer.render(_hold_settings(), Pose(head_y=1.0))
    assert render._TYPING_UP == {} and all(r.typing_up_texture is None for r in renderers)
    assert all("arms_hold_up" not in rig.images for rig in rigs)
    renderers[0].render(_hold_settings(typing_up=True), Pose(head_y=1.0))
    assert len(render._TYPING_UP) == 1 and renderers[1].typing_up_texture is None
    assert rigs[1].typing_up_image() is rigs[0].typing_up_image()
