"""工作小动作接入真窗口和控制器。离屏 + 假时钟。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import shion.v3_window as v3_window
from shion import state as S
from shion.v3_prewarm import BLINK_LEVELS, InlineExecutor
from shion.work_faces import MOUTH_K, MOUTH_NAMES, WORK_FACES, alias_name
from shion.work_motion import FOCUS_DROP, THINK_AFTER, Motion
from tests.test_controller import Env, qapp  # noqa: F401  复用假环境
from tools import v3_bundle_files, v3_s0_faces


@pytest.fixture
def env(qapp, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(v3_window, "PREWARM_EXECUTOR", InlineExecutor())
    e = Env(tmp_path)
    e.ctl.sync()
    yield e
    e.close()


def send(env, etype, tool_id="a", session="s", detail=None):
    meta = {"session": session}
    if tool_id:
        meta["tool_id"] = tool_id
    if etype == "working" and detail is None:
        detail = '{"tool": "Bash", "target": "x"}'
    env.ctl.handle_event(etype, detail, meta)


def run(env, seconds, step=0.1):
    for _ in range(round(seconds / step)):
        env.advance(step)


def spy_events(env, monkeypatch):
    calls = []
    original = env.ctl._work_motion.event

    def event(kind, **kwargs):
        calls.append((kind, kwargs.get("session"), kwargs.get("tool_id", "")))
        return original(kind, **kwargs)

    monkeypatch.setattr(env.ctl._work_motion, "event", event)
    return calls


def spy_reactions(env, monkeypatch):
    keys = []
    original = env.ctl.react

    def react(reactions):
        keys.extend(r.key for r in reactions)
        return original(reactions)

    monkeypatch.setattr(env.ctl, "react", react)
    return keys


# ---- 事件映射 ----
@pytest.mark.parametrize("etype, detail, expected", [
    ("tool_done", None, "PostToolUse"),
    ("tool_error", "Bash", "PostToolUseFailure"),
    ("stop", None, "Stop"),
    ("plan_ready", None, "Stop"),
    ("work_stopped", None, "Stop"),
    ("pause_timeout", None, "Stop"),
    ("notification", "idle_prompt", "Stop"),
])
def test_event_mapping(env, monkeypatch, etype, detail, expected):
    send(env, "working")
    calls = spy_events(env, monkeypatch)
    send(env, etype, tool_id="a" if etype.startswith("tool") else None, detail=detail)
    assert calls[0][:2] == (expected, "s")


def test_pre_tool_use_needs_a_tool_id_and_other_events_are_ignored(env, monkeypatch):
    calls = spy_events(env, monkeypatch)
    send(env, "working", tool_id=None)
    send(env, "prompt", tool_id=None)
    send(env, "notification", tool_id=None, detail="permission_prompt")
    env.ctl.handle_event("chat_event", None, {"event": "working", "client": "0" * 32})
    assert calls == []
    send(env, "working")
    assert calls == [("PreToolUse", "s", "a")]


def test_interrupted_failure_is_fed_as_tool_done(env, monkeypatch):
    send(env, "working")
    env.ctl._interrupted.add("s")
    calls = spy_events(env, monkeypatch)
    send(env, "tool_error", detail="Bash")
    assert calls[0][0] == "PostToolUse"


def test_disabled_switch_feeds_nothing_and_reenable_is_fresh(env):
    send(env, "working")
    first = env.ctl._work_motion
    env.ctl.set_work_motion_enabled(False)
    assert env.ctl._work_motion is None and env.win._v3_work is None
    send(env, "working", tool_id="b")
    send(env, "tool_done", tool_id="b")
    env.ctl.set_work_motion_enabled(True)
    assert env.ctl._work_motion is not first and not env.ctl._work_motion.active
    assert env.win._v3_work is env.ctl._work_motion


def test_sessions_the_state_machine_dropped_are_stopped(env):
    send(env, "working")
    assert env.ctl._work_motion.active
    env.state.end_session("s")
    env.ctl.sync()
    assert not env.ctl._work_motion.active


# ---- 失败反应与晕头 ----
def test_scheduler_failure_replaces_dizzy_and_repeat_is_silent(env, monkeypatch):
    keys = spy_reactions(env, monkeypatch)
    send(env, "working", tool_id="a")
    send(env, "tool_error", tool_id="a", detail="Bash")
    assert env.state.current(env.now) != "dizzy" and "tool_error" in keys
    env.advance(3)
    send(env, "working", tool_id="b")
    keys.clear()
    send(env, "tool_error", tool_id="b", detail="Bash")
    assert env.state.current(env.now) != "dizzy" and "tool_error" not in keys


@pytest.mark.parametrize("why", ["quiet", "interacting", "disabled"])
def test_unhandled_failure_keeps_old_dizzy_and_line(env, monkeypatch, why):
    if why == "quiet":
        env.ctl.set_activity("quiet")
    elif why == "disabled":
        env.ctl.set_work_motion_enabled(False)
    send(env, "working")
    if why == "interacting":
        env.ctl._work_motion.set_interacting(True)
    keys = spy_reactions(env, monkeypatch)
    send(env, "tool_error", detail="Bash")
    assert env.state.current(env.now) == "dizzy" and "tool_error" in keys


# ---- 授权 ----
def open_permission(env, session="s"):
    return env.ctl.hub.permissions.open("Bash", "ls", session=session, key="k")


def test_pending_permission_marks_session_waiting_until_it_goes_away(env, monkeypatch):
    calls = []
    monkeypatch.setattr(env.ctl._work_motion, "set_waiting", lambda s, w: calls.append((s, w)))
    rid = open_permission(env)
    env.ctl._sync_permission()
    env.ctl._sync_permission()
    env.ctl.hub.permissions.withdraw(rid)
    env.ctl._sync_permission()
    assert calls == [("s", True), ("s", False)]


def test_legacy_request_without_session_is_ignored(env, monkeypatch):
    calls = []
    monkeypatch.setattr(env.ctl._work_motion, "set_waiting", lambda s, w: calls.append((s, w)))
    open_permission(env, session="")
    env.ctl._sync_permission()
    assert calls == []


@pytest.mark.parametrize("allow", [False, True])
def test_panel_decision_drops_only_denied_tool(env, monkeypatch, allow):
    send(env, "working")
    dropped = []
    monkeypatch.setattr(env.ctl._work_motion, "drop_latest", dropped.append)
    rid = open_permission(env)
    env.ctl._sync_permission()
    env.ctl._on_permission_decided(rid, allow)
    assert dropped == ([] if allow else ["s"])


def test_no_thinking_while_approval_is_pending(env):
    send(env, "working")
    open_permission(env)
    env.ctl._sync_permission()
    env.mono[0] += THINK_AFTER + 2
    assert not env.ctl._work_motion.sample().thinking


# ---- 窗口叠加 ----
def test_overlay_only_while_showing_working(env):
    send(env, "working")
    run(env, 1.0)
    assert env.win.sprite_name == "working"
    assert env.win.v3_expression == alias_name(*WORK_FACES[0])
    focused = env.win._v3_pose.head_y
    env.win.set_state("happy", animate=False)
    env.mono[0] += 0.1
    env.win.advance_to(env.mono[0])
    assert env.win.v3_expression == "happy"
    assert env.ctl._work_motion.active
    env.win.set_state("working", animate=False)
    env.ctl.set_work_motion_enabled(False)
    run(env, 1.0)
    assert env.win.v3_expression == "neutral"
    assert focused - env.win._v3_pose.head_y > FOCUS_DROP / 2


def test_interaction_zeroes_motion_immediately(env, monkeypatch):
    send(env, "working")
    run(env, 1.0)
    monkeypatch.setattr(env.win, "_v3_busy", lambda: True)
    env.mono[0] += 0.03
    env.win.advance_to(env.mono[0])
    assert env.win._v3_work_sample == Motion()
    assert env.win.v3_expression == "neutral"


def test_quiet_keeps_only_focus(env):
    env.ctl.set_activity("quiet")
    send(env, "working")
    run(env, THINK_AFTER + 2, step=0.5)
    sample = env.win._v3_work_sample
    assert sample.focus and not sample.dots and not sample.thinking and sample.short is None


def test_thinking_dots_show_mirror_and_clear(env):
    send(env, "working")
    run(env, THINK_AFTER + 1.5, step=0.5)
    dots = env.win._work_dots
    assert dots is not None and dots.dots > 0
    assert dots.mirrored == (env.win.cheek_side == "right")
    send(env, "stop", tool_id=None)
    run(env, 1.0)
    assert dots.dots == 0


# ---- 换边 ----
@pytest.mark.parametrize("first", ["left", "right"])
def test_side_swap_while_working_keeps_facing_and_bubble_correct(env, monkeypatch, first):
    """空闲时换过一次边（另一侧进闲置缓存）后开始工作，再换回来：朝向和思考气泡都要跟上。"""
    other = "right" if first == "left" else "left"
    win = env.win
    want = [win.cheek_side]
    monkeypatch.setattr(win, "_v3_desired_side", lambda: want[0])
    win._v3_side_started, win.auto_side = True, True

    def move(side, seconds=10.0):
        want[0] = side
        for _ in range(round(seconds / 0.05)):
            env.advance(0.05)
            if win.cheek_side == side:
                break
        assert win.cheek_side == side, f"没换到 {side}，当前表情 {win.v3_expression}"
        run(env, 1.0, step=0.05)

    move(first)
    move(other)
    send(env, "working")
    win.set_state("working", animate=False)
    run(env, 5.0)
    move(first)  # 专注脸
    run(env, THINK_AFTER, step=0.25)
    dots = win._work_dots
    assert dots.dots > 0 and dots.mirrored == (first == "right")
    move(other)  # 思考脸
    assert dots.dots > 0 and dots.mirrored == (other == "right")


def test_side_swap_blink_restarts_if_the_face_stops_being_ready(env, monkeypatch):
    """眨眼开始后另一侧缺了当前表情：取消这次眨眼，备好后重新眨，不在睁眼时直接换。"""
    win = env.win
    other = "right" if win.cheek_side == "left" else "left"
    want = [win.cheek_side]
    monkeypatch.setattr(win, "_v3_desired_side", lambda: want[0])
    win._v3_side_started, win.auto_side = True, True
    run(env, 1.0, step=0.05)
    start = win.cheek_side
    want[0] = other
    for _ in range(100):
        env.advance(0.01)
        if win._v3_side_blink is not None:
            break
    assert win._v3_side_blink is not None and win.cheek_side == start
    prewarmer = win._v3_prewarmers[win._v3_cache_key(other, win._height, win._v3_dpr)]
    ready = prewarmer.side_ready
    monkeypatch.setattr(prewarmer, "side_ready", lambda expression: False)
    run(env, 1.0, step=0.05)
    assert win._v3_side_blink is None and win.cheek_side == start
    monkeypatch.setattr(prewarmer, "side_ready", ready)
    env.advance(0.01)
    assert win.cheek_side == start and win._v3_side_blink is not None  # 先重新眨
    run(env, 1.0, step=0.02)
    assert win.cheek_side == other


# ---- 周期点头 ----
def nods(env, seconds=40.0):
    values = []
    for _ in range(round(seconds / 0.1)):
        env.mono[0] += 0.1
        env.win.advance_to(env.mono[0])
        values.append(env.win._v3_pose_dynamic.head_y)
    return max(values) > 0


def test_codex_only_work_still_nods(env):
    env.state.observed_working = True
    env.win.set_state("working", animate=False)
    assert not env.ctl._work_motion.active
    assert nods(env)


def test_claude_session_replaces_the_nod_until_stop(env):
    send(env, "working")
    env.win.set_state("working", animate=False)
    assert not nods(env)
    env.ctl._work_motion.event("Stop", session="s")
    assert nods(env)


def test_switch_off_restores_the_nod(env):
    send(env, "working")
    env.ctl.set_work_motion_enabled(False)
    env.win.set_state("working", animate=False)
    assert nods(env)


# ---- 预热与打包 ----
@pytest.mark.parametrize("side", ["left", "right"])
def test_work_faces_registered_and_prewarmed_on_both_sides(qapp, monkeypatch, side):  # noqa: F811
    monkeypatch.setattr(v3_window, "PREWARM_EXECUTOR", InlineExecutor())
    win = v3_window.V3PetWindow(height=200, autostart=False, debug=False, initial_side=side)
    try:
        win._v3_prewarmer.collect()
        rig = win._v3_rig
        assert rig.v3_side == side
        frames = set(win._v3_renderer.head_surface.frames) | set(win._v3_prewarmer.pending)
        for face, drop in WORK_FACES:
            name = alias_name(face, drop)
            assert name in rig.faces and name in rig.cheek_images
            assert all((name, round(level, 5)) in frames for level in (BLINK_LEVELS[0], 1.0)), name
            surface = win._v3_renderer.head_surface
            assert not surface.cheek.config or name in surface._v3_cheek_done, name
    finally:
        win.close()


def test_mouth_constants_match_the_asset_tools():
    assert MOUTH_K == v3_s0_faces.MOUTH_K
    assert MOUTH_NAMES == v3_bundle_files.MOUTH_NAMES


def test_save_field_defaults_on_and_round_trips():
    assert S.SaveData.from_dict({}).work_motion is True
    data = S.SaveData.from_dict({"work_motion": False})
    assert data.work_motion is False
    assert S.SaveData.from_dict(data.to_dict()).work_motion is False


# ---- 中断、残留工具、等用户回答 ----
def send_flag(env, etype, tool_id="a", session="s", **flags):
    meta = {"session": session, **flags}
    if tool_id:
        meta["tool_id"] = tool_id
    env.ctl.handle_event(etype, '{"tool": "other", "target": ""}' if etype == "working" else None, meta)


def test_interrupted_long_tool_does_not_celebrate(env):
    send(env, "working")
    run(env, 8.0, step=0.5)
    send_flag(env, "tool_done", interrupted=True)
    seen = set()
    for _ in range(20):
        env.advance(0.1)
        seen.add(env.win._v3_work_sample.short)
    assert "success" not in seen
    assert not env.ctl._work_motion._tools


def test_new_prompt_clears_stale_tools_but_keeps_the_session(env):
    send(env, "working")
    run(env, THINK_AFTER + 2, step=0.5)
    motion = env.ctl._work_motion
    assert env.win._v3_work_sample.thinking
    worked = motion.worked_seconds
    send(env, "prompt", tool_id=None)
    run(env, 0.5)
    sample = env.win._v3_work_sample
    assert not sample.thinking and not sample.dots and sample.short is None
    assert not motion._tools and motion.sessions == {"s"}
    assert motion.worked_seconds >= worked
    env.win.set_state("working", animate=False)
    assert not nods(env, 10.0)
    assert not env.win._v3_work_sample.thinking


def test_new_prompt_leaves_other_sessions_alone(env):
    send(env, "working", session="s")
    send(env, "working", tool_id="b", session="t")
    send(env, "prompt", tool_id=None, session="s")
    assert set(env.ctl._work_motion._tools) == {("t", "b")}


def test_question_waiting_is_not_thinking_and_does_not_celebrate(env):
    send_flag(env, "working", waits_user=True)
    run(env, THINK_AFTER + 5, step=0.5)
    sample = env.win._v3_work_sample
    assert not sample.thinking and not sample.dots and not sample.focus
    send(env, "tool_done")
    run(env, 0.5)
    assert env.win._v3_work_sample.short != "success"
    assert not env.ctl._work_asking and not env.ctl._work_waiting
    send(env, "working", tool_id="next")  # 回答之后恢复正常计时
    run(env, THINK_AFTER + 1.5, step=0.5)
    assert env.win._v3_work_sample.thinking


@pytest.mark.parametrize("ending, detail", [("prompt", None), ("stop", None), ("notification", "idle_prompt"),
                                            ("tool_error", "AskUserQuestion")])
def test_question_waiting_is_always_cleared(env, ending, detail):
    send_flag(env, "working", waits_user=True)
    send(env, ending, tool_id="a" if ending == "tool_error" else None, detail=detail)
    run(env, 0.5)
    assert not env.ctl._work_asking and not env.ctl._work_waiting
    assert not env.ctl._work_motion._waiting
    send(env, "working", tool_id="next")
    run(env, THINK_AFTER + 1.5, step=0.5)
    assert env.win._v3_work_sample.thinking


# ---- 3.5 打字与道具气泡 ----
def working_with(env, category, tool_id="a"):
    send(env, "working", tool_id=tool_id, detail=f'{{"tool": "{category}", "target": "x"}}')


def typing_frames(env, seconds, step=0.03):
    seen = []
    for _ in range(round(seconds / step)):
        env.advance(step)
        seen.append(env.win._v3_settings.typing_up)
    return seen


def test_edit_detail_makes_the_window_type(env):
    working_with(env, "edit")
    env.win.set_state("working", animate=False)
    seen = typing_frames(env, 3)
    assert True in seen and False in seen
    assert env.win._v3_renderer.typing_up_texture is not None
    assert env.win._work_dots is None or not env.win._work_dots.active
    send(env, "stop", tool_id=None)
    run(env, 0.5)
    assert not any(typing_frames(env, 1))


def test_typing_changes_the_picture(env):
    working_with(env, "write")
    env.win.set_state("working", animate=False)
    run(env, 1.0)
    keys = {}
    for _ in range(100):
        env.advance(0.03)
        keys.setdefault(env.win._v3_settings.typing_up, env.win._v3_key)
    # draw_key 末尾：typing_up、arm_art、leg_art、摆角（3.7 加了后三项）
    assert keys[True] is not None and keys[True][-4] is True and keys[False][-4] is False


def test_read_detail_shows_a_prop_and_hiding_the_pet_hides_it(env):
    working_with(env, "read")
    env.win.set_state("working", animate=False)
    run(env, 1.0)
    bubble = env.win._work_dots
    assert bubble.prop == "book" and bubble.dots == 0
    assert bubble.mirrored == (env.win.cheek_side == "right")
    assert not any(typing_frames(env, 0.5))
    env.win.hide()
    assert not bubble.isVisible()


@pytest.mark.parametrize("detail", ["not json", '{"tool": "mystery"}', "[1]"])
def test_unreadable_detail_counts_as_other(env, detail):
    send(env, "working", detail=detail)
    env.win.set_state("working", animate=False)
    seen = typing_frames(env, 1.5)
    assert not any(seen) and env.win._work_dots is None


def test_turning_work_motion_off_removes_typing_and_bubble(env):
    working_with(env, "edit", "e")
    working_with(env, "bash", "b")
    env.win.set_state("working", animate=False)
    run(env, 1.0)
    assert env.win._work_dots.prop == "terminal"
    env.ctl.set_work_motion_enabled(False)
    env.ctl.sync()
    assert not env.win._work_dots.active and not any(typing_frames(env, 1))
