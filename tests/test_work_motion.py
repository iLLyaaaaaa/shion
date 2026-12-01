from dataclasses import dataclass, replace

import pytest

from shion.work_motion import (
    FAILURE_COOLDOWN, FOCUS_DROP, FOCUS_ENTER, FOCUS_EXIT, FOCUS_GRACE,
    REPEAT_FAILURE_LENGTH, SHORT_GAP, STOP_GRACE,
    SUCCESS_COOLDOWN, THINK_AFTER, THINK_DOT_STEP, TILT_BLINK_AT, TILT_BLINK_LENGTH,
    TILT_HOLD, TILT_IN, TILT_OUT, YAWN_AFTER, YAWN_GAP,
    PROP_FADE, PROP_HOP, PROP_HOP_HEIGHT, PROP_LINGER, PROP_MIN_SHOW, PROP_OF_KIND,
    PROP_POP, PROP_POP_FROM, TYPING_MIN,
    Face, Motion, WorkMotion,
)


@dataclass
class Clock:
    now: float = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def motion():
    clock = Clock()
    return clock, WorkMotion(clock, seed=13)


def event(motion, when, kind, tool="a", *, session="session"):
    clock, scheduler = motion
    clock.now = when
    scheduler.event(kind, session=session, tool_id=tool)


def sample(motion, when):
    clock, scheduler = motion
    clock.now = when
    return scheduler.sample()


def test_focus_enters_holds_and_returns_without_rotating(motion):
    event(motion, 0, "PreToolUse")
    first = sample(motion, 0.0)
    assert first.focus and first.head_roll == first.head_y == 0
    midway = sample(motion, FOCUS_ENTER / 2)
    assert midway.head_roll == 0 and midway.eye_drop == pytest.approx(1)
    assert midway.head_y == pytest.approx(FOCUS_DROP / 2)
    for t in (FOCUS_ENTER, 0.9, 2.7, 8.1, 15.4, 20.2, 23):
        state = sample(motion, t)
        assert state.focus
        assert state.head_roll == 0 and state.head_y == 11
        assert state.eye_drop == 2
    event(motion, 23, "PostToolUse")
    assert sample(motion, 23 + FOCUS_GRACE).head_y == FOCUS_DROP
    halfway_back = sample(motion, 23 + FOCUS_GRACE + FOCUS_EXIT / 2)
    assert halfway_back.head_roll == 0 and halfway_back.eye_drop == pytest.approx(1)
    assert halfway_back.head_y == pytest.approx(FOCUS_DROP / 2)
    assert sample(motion, 23 + FOCUS_GRACE + FOCUS_EXIT) == Motion()


def test_focus_resumes_from_current_pose_when_tool_starts_during_return(motion):
    event(motion, 0, "PreToolUse")
    event(motion, 1, "PostToolUse")
    at = 1 + FOCUS_GRACE + FOCUS_EXIT / 2
    original = sample(motion, at)
    event(motion, at, "PreToolUse", "b")
    assert sample(motion, at).head_y == original.head_y
    assert sample(motion, at + FOCUS_ENTER).head_y == pytest.approx(FOCUS_DROP)


def test_success_long_short_chance_and_30_second_cooldown(motion):
    event(motion, 0, "PreToolUse")
    event(motion, 5.1, "PostToolUse")
    reaction = sample(motion, 5.4)
    assert reaction.focus and reaction.short == "success"
    assert reaction.face == Face(base="happy", mouth="smile")
    assert sample(motion, 6).short is None

    event(motion, 23, "PreToolUse")
    event(motion, 29, "PostToolUse")
    assert sample(motion, 29).short is None
    event(motion, 30, "PreToolUse")
    event(motion, 5.1 + SUCCESS_COOLDOWN, "PostToolUse")
    assert sample(motion, 5.1 + SUCCESS_COOLDOWN).short == "success"

    triggers = set()
    hits = 0
    for seed in range(128):
        clock = Clock()
        run = clock, WorkMotion(clock, seed=seed)
        event(run, 0, "PreToolUse")
        event(run, 1, "PostToolUse")
        result = sample(run, 1).short
        triggers.add(result)
        hits += result == "success"
    assert triggers == {None, "success"}
    assert 15 <= hits <= 49


def test_failure_cooldown_replaces_startle_with_wavy_mouth_only(motion):
    event(motion, 0, "PreToolUse")
    event(motion, 1, "PostToolUseFailure")
    assert sample(motion, 1.2).face == Face(base="surprised", mouth="wavy")
    event(motion, 3, "PreToolUse")
    prior = sample(motion, 4)
    event(motion, 4, "PostToolUseFailure")
    repeat = sample(motion, 4.2)
    assert repeat == replace(prior, short="repeat_failure", face=Face(mouth="wavy"))
    assert sample(motion, 4 + REPEAT_FAILURE_LENGTH).short is None
    event(motion, 60, "PreToolUse")
    event(motion, 1 + FAILURE_COOLDOWN, "PostToolUseFailure")
    assert sample(motion, 1 + FAILURE_COOLDOWN).short == "failure"


def test_failure_preempts_success_and_blocks_other_short_actions(motion):
    event(motion, 0, "PreToolUse")
    event(motion, 1, "PreToolUse", "b")
    event(motion, 6, "PostToolUse")
    assert sample(motion, 6).short == "success"
    event(motion, 6.1, "PostToolUseFailure", "b")
    assert sample(motion, 6.1).short == "failure"
    assert sample(motion, 13).short is None
    assert sample(motion, 23).short == "tilt"


def test_tilt_return_blinks_and_spacing_is_seeded(motion):
    # Seeds let the short action and its wait come from the same scheduler.
    event(motion, 0, "PreToolUse")
    event(motion, 1, "PostToolUse")
    assert abs(sample(motion, 20.5).head_roll) == pytest.approx(0)
    at = 20.5
    side = sample(motion, at + TILT_IN).head_roll
    assert 4 <= abs(side) <= 6
    assert sample(motion, at + TILT_IN + 0.59).head_roll == pytest.approx(side)
    assert abs(sample(motion, at + TILT_IN + 0.7).head_roll) < abs(side)
    blink_peak = at + TILT_IN + TILT_HOLD + TILT_BLINK_AT + TILT_BLINK_LENGTH / 2
    assert sample(motion, blink_peak).eye_scale < 0.1
    prior_end = at + TILT_IN + TILT_HOLD + TILT_OUT
    assert sample(motion, prior_end + SHORT_GAP[0] - 0.01).short is None
    assert sample(motion, prior_end + SHORT_GAP[1]).short == "tilt"


def test_success_beats_due_yawn_and_yawn_beats_tilt(motion):
    event(motion, 0, "PreToolUse")
    event(motion, YAWN_AFTER, "PostToolUse")
    assert sample(motion, YAWN_AFTER).short == "success"
    assert sample(motion, YAWN_AFTER + 17).short == "yawn"


def test_quiet_only_keeps_focus(motion):
    _, scheduler = motion
    scheduler.set_activity("quiet")
    event(motion, 0, "PreToolUse")
    running = sample(motion, YAWN_AFTER + 1)
    assert running.focus
    assert running.face == Face() and not running.thinking and not running.dots
    event(motion, YAWN_AFTER + 1, "PostToolUseFailure")
    assert sample(motion, YAWN_AFTER + 1).short is None
    assert sample(motion, YAWN_AFTER + 30) == Motion()
    scheduler.set_activity("normal")
    assert sample(motion, YAWN_AFTER + 30).short == "yawn"


def test_interaction_immediately_hides_all_motion_and_resumes_if_applicable(motion):
    _, scheduler = motion
    event(motion, 0, "PreToolUse")
    event(motion, 1, "PreToolUse", "b")
    event(motion, 21, "PostToolUseFailure", "b")
    assert sample(motion, 21).short == "failure"
    assert sample(motion, 21).thinking
    scheduler.set_interacting(True)
    assert sample(motion, 22) == Motion()
    scheduler.set_interacting(False)
    resumed = sample(motion, 22.3)
    assert resumed.focus and resumed.thinking and resumed.short is None
    scheduler.set_interacting(True)
    event(motion, 24, "PostToolUse")
    assert sample(motion, 24) == Motion()
    scheduler.set_interacting(False)
    assert sample(motion, 25).short is None


@pytest.mark.parametrize(("outcome", "short"), [
    ("PostToolUse", "success"), ("PostToolUseFailure", "failure"),
])
def test_thinking_tracks_same_tool_and_hands_off_on_outcome(motion, outcome, short):
    event(motion, 0, "PreToolUse")
    event(motion, 19, "PreToolUse", "b")
    assert not sample(motion, THINK_AFTER).thinking
    first = sample(motion, THINK_AFTER + 0.01)
    assert first.focus and first.thinking and first.dots == 1
    assert first.face == Face(mouth="pout")
    assert sample(motion, THINK_AFTER + THINK_DOT_STEP + 0.01).dots == 2
    assert sample(motion, THINK_AFTER + THINK_DOT_STEP * 2 + 0.01).dots == 3
    assert sample(motion, THINK_AFTER + THINK_DOT_STEP * 3 + 0.01).dots == 1
    event(motion, 25, outcome)
    done = sample(motion, 25)
    assert not done.thinking and done.dots == 0 and done.short == short


def test_thinking_success_waits_for_gap_after_failure(motion):
    event(motion, 0, "PreToolUse")
    event(motion, 23, "PreToolUse", "b")
    event(motion, 24, "PostToolUseFailure", "b")
    event(motion, 25, "PostToolUse")
    assert sample(motion, 25).short == "failure"
    assert sample(motion, 27).short is None
    assert sample(motion, 41).short == "success"


@pytest.mark.parametrize("pause", [STOP_GRACE - 1, STOP_GRACE, STOP_GRACE + 1])
def test_continuous_work_counts_only_work_and_restarts_after_grace(motion, pause):
    _, scheduler = motion
    event(motion, 0, "PreToolUse")
    event(motion, YAWN_AFTER - 10, "Stop")
    start = YAWN_AFTER - 10 + pause
    event(motion, start, "PreToolUse")
    assert sample(motion, start + 9).short is None
    at_boundary = sample(motion, start + 10)
    assert scheduler.worked_seconds == (YAWN_AFTER if pause <= STOP_GRACE else 10)
    assert at_boundary.short == ("yawn" if pause <= STOP_GRACE else None)


def test_fatigue_only_yawns_at_the_configured_interval(motion):
    event(motion, 0, "PreToolUse")
    assert sample(motion, YAWN_AFTER).face == Face(base="yawn")
    assert sample(motion, YAWN_AFTER + 1).body_stretch > 0
    between = sample(motion, YAWN_AFTER + 200)
    assert between.short is None and between.eye_scale == 1
    assert between.head_y == FOCUS_DROP
    assert sample(motion, YAWN_AFTER + YAWN_GAP[0] - 1).short is None
    assert sample(motion, YAWN_AFTER + YAWN_GAP[1]).short == "yawn"


def test_provider_duplicates_parallel_sessions_and_stop(motion):
    clock, scheduler = motion
    scheduler.event("PreToolUse", provider="codex")
    scheduler.event("PreToolUse", provider="claude_chat")
    assert scheduler.sample() == Motion()
    event(motion, 0, "PreToolUse", session="one")
    event(motion, 10, "PreToolUse", session="one")
    event(motion, 16, "PreToolUse", session="two")
    assert sample(motion, 21).thinking
    event(motion, 22, "Stop", session="one")
    assert not sample(motion, 22).thinking
    assert sample(motion, 22).focus
    event(motion, 22, "PostToolUseFailure", session="one")
    assert sample(motion, 22).short is None
    event(motion, 23, "Stop", session="two")
    assert not sample(motion, 23 + FOCUS_EXIT).focus
    assert scheduler.worked_seconds == 23
    clock.now -= 1
    with pytest.raises(ValueError, match="单调"):
        scheduler.sample()


def test_stop_during_long_tool_releases_focus(motion):
    event(motion, 0, "PreToolUse")
    assert sample(motion, 60).thinking
    event(motion, 60, "Stop")
    assert not sample(motion, 60).thinking
    assert sample(motion, 60 + FOCUS_EXIT / 2).focus
    assert sample(motion, 60 + FOCUS_EXIT) == Motion()


# ---- 授权挂起 / 否决 / 返回值 ----
def test_waiting_session_tools_are_not_running(motion):
    _, scheduler = motion
    event(motion, 0, "PreToolUse")
    scheduler.set_waiting("session", True)
    assert sample(motion, FOCUS_GRACE).focus
    later = sample(motion, THINK_AFTER + 5)
    assert not later.thinking and not later.dots and not later.focus


def test_approval_restarts_the_tool_clock(motion):
    clock, scheduler = motion
    event(motion, 0, "PreToolUse")
    clock.now = 1
    scheduler.set_waiting("session", True)
    clock.now = 100
    scheduler.set_waiting("session", False)
    almost = sample(motion, 100 + THINK_AFTER - 0.1)
    assert almost.focus and not almost.thinking
    assert sample(motion, 100 + THINK_AFTER + 0.1).thinking


def test_denied_tool_is_dropped_without_a_reaction(motion):
    clock, scheduler = motion
    event(motion, 0, "PreToolUse")
    clock.now = 1
    scheduler.set_waiting("session", True)
    clock.now = 8
    scheduler.drop_latest("session")
    scheduler.set_waiting("session", False)
    assert sample(motion, 8).short is None
    assert not sample(motion, 8 + FOCUS_GRACE + FOCUS_EXIT).focus
    assert not sample(motion, 8 + THINK_AFTER + 5).thinking


def test_drop_latest_keeps_the_older_parallel_tool(motion):
    clock, scheduler = motion
    event(motion, 0, "PreToolUse", "old")
    event(motion, 2, "PreToolUse", "denied")
    clock.now = 3
    scheduler.drop_latest("session")
    assert sample(motion, THINK_AFTER + 0.5).thinking
    assert scheduler.event("PostToolUseFailure", session="session", tool_id="denied") is None
    assert sample(motion, THINK_AFTER + 0.6).short != "failure"


def test_other_sessions_keep_thinking_while_one_waits(motion):
    _, scheduler = motion
    event(motion, 0, "PreToolUse")
    event(motion, 0, "PreToolUse", "b", session="other")
    scheduler.set_waiting("session", True)
    assert sample(motion, THINK_AFTER + 1).thinking


def test_stop_clears_waiting(motion):
    _, scheduler = motion
    event(motion, 0, "PreToolUse")
    scheduler.set_waiting("session", True)
    event(motion, 1, "Stop", "")
    assert not scheduler.active
    event(motion, 2, "PreToolUse", "c")
    assert sample(motion, 2 + THINK_AFTER + 1).thinking


def test_event_reports_the_short_action_it_started(motion):
    clock, scheduler = motion

    def fire(at, kind, tool="a"):
        clock.now = at
        return scheduler.event(kind, session="session", tool_id=tool)

    assert fire(0, "PreToolUse") is None
    assert fire(1, "PostToolUseFailure") == "failure"
    fire(2, "PreToolUse")
    assert fire(3, "PostToolUseFailure") == "repeat_failure"
    fire(40, "PreToolUse")
    assert fire(46, "PostToolUse") == "success"
    fire(50, "PreToolUse")
    scheduler.set_activity("quiet")
    assert fire(51, "PostToolUseFailure") is None
    scheduler.set_activity("normal")
    fire(52, "PreToolUse")
    scheduler.set_interacting(True)
    assert fire(200, "PostToolUseFailure") is None
    assert fire(201, "Stop", "") is None


# ---- 3.5 打字与道具气泡 ----
def tool_event(motion, when, kind, tool="a", category="", *, session="session", provider="claude_code"):
    clock, scheduler = motion
    clock.now = when
    scheduler.event(kind, session=session, tool_id=tool, tool=category, provider=provider)


def frames(motion, start, end, step=1 / 60):
    return [sample(motion, start + i * step) for i in range(round((end - start) / step))]


@pytest.mark.parametrize("category, prop", sorted(PROP_OF_KIND.items()))
def test_prop_follows_the_tool_category(motion, category, prop):
    tool_event(motion, 0, "PreToolUse", category=category)
    got = sample(motion, 0.5)
    assert got.prop == prop and not got.typing and not got.keying


@pytest.mark.parametrize("category", ["agent", "other", "", "edit", "write"])
def test_other_categories_have_no_prop(motion, category):
    tool_event(motion, 0, "PreToolUse", category=category)
    assert all(m.prop is None for m in frames(motion, 0, 3))


@pytest.mark.parametrize("category", ["edit", "write"])
def test_typing_lasts_at_least_the_minimum_after_a_quick_edit(motion, category):
    tool_event(motion, 0, "PreToolUse", category=category)
    tool_event(motion, 0.05, "PostToolUse")
    during = frames(motion, 0.05, TYPING_MIN[0])
    assert all(m.keying for m in during)
    ups = sum(b.typing and not a.typing for a, b in zip(during, during[1:]))
    assert 2 <= ups <= 5  # 约 3～4 次/秒
    assert any(not m.typing for m in during)
    assert not any(m.keying or m.typing for m in frames(motion, TYPING_MIN[1] + 0.01, 3))


def test_typing_continues_while_the_edit_tool_is_running(motion):
    tool_event(motion, 0, "PreToolUse", category="edit")
    late = frames(motion, 8, 10)
    assert all(m.keying for m in late) and any(m.typing for m in late)
    tool_event(motion, 10, "PostToolUse")
    assert not sample(motion, 10.01).keying


def test_typing_rhythm_is_reproducible_with_the_same_seed():
    def run_once():
        clock = Clock()
        pair = clock, WorkMotion(clock, seed=5)
        tool_event(pair, 0, "PreToolUse", category="edit")
        return [m.typing for m in frames(pair, 0, 6)]

    assert run_once() == run_once()


def test_interaction_and_quiet_stop_typing_and_bubble(motion):
    tool_event(motion, 0, "PreToolUse", "e", "edit")
    tool_event(motion, 0, "PreToolUse", "r", "read")
    clock, scheduler = motion
    assert sample(motion, 0.5).keying and sample(motion, 0.5).prop == "book"
    scheduler.set_interacting(True)
    assert sample(motion, 0.6) == Motion()
    scheduler.set_interacting(False)
    assert sample(motion, 0.7).keying and sample(motion, 0.7).prop == "book"
    scheduler.set_activity("quiet")
    quiet = sample(motion, 0.8)
    assert not (quiet.keying or quiet.typing or quiet.prop or quiet.dots)


def test_failure_stops_typing_and_hides_the_bubble(motion):
    tool_event(motion, 0, "PreToolUse", "e", "edit")
    tool_event(motion, 0, "PreToolUse", "r", "read")
    tool_event(motion, 0, "PreToolUse", "x", "bash")
    tool_event(motion, 0.5, "PostToolUseFailure", "x")
    got = sample(motion, 0.6)
    assert got.short == "failure" and not (got.keying or got.typing or got.prop or got.dots)
    after = sample(motion, 2.5)
    assert after.short is None and after.keying and after.prop == "book"


def test_success_stops_typing_but_keeps_the_lingering_bubble(motion):
    tool_event(motion, 0, "PreToolUse", "e", "edit")
    tool_event(motion, 0, "PreToolUse", "r", "read")
    tool_event(motion, 5.5, "PostToolUse", "r")
    got = sample(motion, 5.6)
    assert got.short == "success" and not got.keying and got.prop == "book"
    assert sample(motion, 6.5).keying


def test_yawn_stops_typing_and_hides_the_bubble(motion):
    tool_event(motion, 0, "PreToolUse", "e", "edit")
    tool_event(motion, 0, "PreToolUse", "r", "read")
    got = sample(motion, YAWN_AFTER + 0.1)
    assert got.short == "yawn" and not (got.keying or got.typing or got.prop or got.dots)


def test_waiting_for_permission_stops_typing_and_bubble_then_resumes(motion):
    clock, scheduler = motion
    tool_event(motion, 0, "PreToolUse", "e", "edit")
    tool_event(motion, 0, "PreToolUse", "r", "read")
    sample(motion, 0.3)
    clock.now = 0.4
    scheduler.set_waiting("session", True)
    got = sample(motion, 0.4 + PROP_FADE + 0.01)
    assert not (got.keying or got.typing or got.prop)
    clock.now = 20
    scheduler.set_waiting("session", False)
    back = sample(motion, 20.2)
    assert back.keying and back.prop == "book"


def test_denied_edit_stops_typing(motion):
    clock, scheduler = motion
    tool_event(motion, 0, "PreToolUse", "e", "edit")
    clock.now = 0.2
    scheduler.drop_latest("session")
    assert not sample(motion, 0.3).keying


def test_parallel_props_show_the_latest_started_and_ignore_waiting_sessions(motion):
    clock, scheduler = motion
    tool_event(motion, 0, "PreToolUse", "r", "read")
    tool_event(motion, 1, "PreToolUse", "b", "bash", session="other")
    assert sample(motion, 1.5).prop == "terminal"
    clock.now = 2
    scheduler.set_waiting("other", True)
    assert sample(motion, 2.1).prop == "book"
    scheduler.set_waiting("other", False)
    assert sample(motion, 2.2).prop == "terminal"


def test_bubble_pops_immediately_stays_the_minimum_then_fades(motion):
    tool_event(motion, 0, "PreToolUse", "r", "read")
    first = sample(motion, 0)
    assert first.prop == "book" and first.prop_scale == pytest.approx(PROP_POP_FROM)
    tool_event(motion, 0.05, "PostToolUse", "r")
    assert sample(motion, PROP_POP + 0.01).prop_scale == 1
    # 续接 1.5 秒比最短停留 1.2 秒晚
    close = 0.05 + PROP_LINGER
    assert sample(motion, close - 0.01).prop_alpha == 1
    assert 0 < sample(motion, close + PROP_FADE / 2).prop_alpha < 1
    assert sample(motion, close + PROP_FADE + 0.01).prop is None


def test_minimum_show_applies_when_the_linger_ends_earlier(motion):
    clock, scheduler = motion
    tool_event(motion, 0, "PreToolUse", "r", "read")
    clock.now = 0.1
    scheduler.drop_tool("session", "r")
    assert sample(motion, max(PROP_MIN_SHOW, 0.1 + PROP_LINGER) - 0.01).prop_alpha == 1


def test_same_category_continues_without_popping_again(motion):
    tool_event(motion, 0, "PreToolUse", "r1", "read")
    tool_event(motion, 0.1, "PostToolUse", "r1")
    tool_event(motion, 1.0, "PreToolUse", "r2", "read")
    got = sample(motion, 1.01)
    assert got.prop == "book" and got.prop_age == pytest.approx(1.01)
    assert got.prop_scale == 1 and got.prop_hop == 0


def test_category_change_swaps_in_place_with_a_hop(motion):
    tool_event(motion, 0, "PreToolUse", "r", "read")
    tool_event(motion, 0.1, "PostToolUse", "r")
    tool_event(motion, 1.0, "PreToolUse", "g", "search")
    got = sample(motion, 1.0 + PROP_HOP / 2)
    assert got.prop == "magnifier" and got.prop_age > 1 and got.prop_scale == 1
    assert got.prop_hop == pytest.approx(PROP_HOP_HEIGHT)
    assert sample(motion, 1.0 + PROP_HOP + 0.01).prop_hop == 0


def test_bubble_pops_again_after_it_has_closed(motion):
    tool_event(motion, 0, "PreToolUse", "r1", "read")
    tool_event(motion, 0.1, "PostToolUse", "r1")
    assert sample(motion, 0.1 + PROP_LINGER + PROP_FADE + 0.01).prop is None
    tool_event(motion, PROP_LINGER + 2, "PreToolUse", "r2", "read")
    assert sample(motion, PROP_LINGER + 2).prop_age == 0


def test_reads_three_seconds_apart_keep_one_bubble(motion):
    """真机实测节奏：每约 3.1 秒读一次、中间插别的工具，气泡全程在、不重弹。"""
    seen = []
    for i in range(3):
        at = i * 3.1
        tool_event(motion, at, "PreToolUse", f"r{i}", "read")
        tool_event(motion, at + 0.1, "PostToolUse", f"r{i}")
        tool_event(motion, at + 1.3, "PreToolUse", f"o{i}", "other")
        tool_event(motion, at + 1.9, "PostToolUse", f"o{i}")
        seen += frames(motion, at + 1.9, at + 3.05, step=0.05)
    assert all(m.prop == "book" and m.prop_alpha == 1 and m.prop_scale == 1 for m in seen)
    ages = [m.prop_age for m in seen]
    assert ages == sorted(ages) and ages[-1] > 8


def test_typing_closes_a_leftover_bubble_even_between_samples(motion):
    tool_event(motion, 0, "PreToolUse", "r", "read")
    tool_event(motion, 0.1, "PostToolUse", "r")
    tool_event(motion, 0.3, "PreToolUse", "e", "edit")  # 仍在最短停留和续接里
    assert sample(motion, 0.3 + PROP_FADE / 2).prop_alpha == pytest.approx(0.5)
    assert sample(motion, 0.3 + PROP_FADE + 0.01).prop is None


def test_typing_keeps_the_bubble_when_a_prop_tool_is_running(motion):
    tool_event(motion, 0, "PreToolUse", "b", "bash")
    tool_event(motion, 0.5, "PreToolUse", "e", "edit")
    got = sample(motion, 1.5)
    assert got.prop == "terminal" and got.prop_alpha == 1 and got.keying


def test_expired_bubble_is_gone_at_the_next_event_not_only_at_samples(motion):
    tool_event(motion, 0, "PreToolUse", "r1", "read")
    tool_event(motion, 0.1, "PostToolUse", "r1")
    tool_event(motion, 10, "PreToolUse", "r2", "read")  # 中间没有任何采样
    assert sample(motion, 10).prop_age == 0


def test_long_prop_tool_pouts_and_stays_still_without_dots(motion):
    tool_event(motion, 0, "PreToolUse", "w", "web")
    got = frames(motion, THINK_AFTER + 0.5, THINK_AFTER + 3)
    assert all(m.thinking and m.dots == 0 and m.prop == "telescope" and m.face == Face(mouth="pout")
               for m in got)
    assert all(m.prop_hop == 0 for m in got)  # 不浮动（真机上幅度太小看不清，去掉了）


def test_long_tool_without_prop_still_shows_dots(motion):
    tool_event(motion, 0, "PreToolUse", "a", "agent")
    got = sample(motion, THINK_AFTER + 0.5)
    assert got.dots > 0 and got.prop is None and got.thinking


def test_codex_events_never_type_or_show_props(motion):
    for category in ("read", "edit"):
        tool_event(motion, 0, "PreToolUse", category, category, provider="codex")
    assert sample(motion, 0.5) == Motion()


def test_stop_fades_the_bubble_and_stops_typing(motion):
    tool_event(motion, 0, "PreToolUse", "r", "read")
    tool_event(motion, 0, "PreToolUse", "e", "edit")
    tool_event(motion, 0.5, "Stop", "")
    fading = sample(motion, 0.5 + PROP_FADE / 2)
    assert 0 < fading.prop_alpha < 1 and not fading.keying
    assert sample(motion, 0.5 + PROP_FADE + 0.01).prop is None


def test_quick_edit_after_a_long_permission_wait_still_types_the_minimum(motion):
    clock, scheduler = motion
    tool_event(motion, 0, "PreToolUse", "e", "edit")
    clock.now = 0.1
    scheduler.set_waiting("session", True)
    clock.now = 10
    scheduler.set_waiting("session", False)
    tool_event(motion, 10.05, "PostToolUse", "e")
    got = frames(motion, 10.05, 10 + TYPING_MIN[0] - 0.05)
    after_nod = [m for m in got if m.short != "success"]  # 成功点头期间手本来就停着
    assert after_nod and all(m.keying for m in after_nod) and any(m.typing for m in after_nod)
    assert not sample(motion, 10 + TYPING_MIN[1] + 0.01).keying


@pytest.mark.parametrize("first, second", [("web", "bash"), ("bash", "web"), ("read", "search"),
                                           ("search", "read")])
def test_after_permission_the_later_prop_tool_still_wins(motion, first, second):
    clock, scheduler = motion
    tool_event(motion, 0, "PreToolUse", "a", first)
    tool_event(motion, 1, "PreToolUse", "b", second)
    clock.now = 2
    scheduler.set_waiting("session", True)
    clock.now = 3
    scheduler.set_waiting("session", False)
    assert sample(motion, 3.5).prop == PROP_OF_KIND[second]
