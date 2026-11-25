from dataclasses import dataclass, replace

import pytest

from shion.work_motion import (
    BLINK_CLOSED, FAILURE_COOLDOWN, FOCUS_DROP, FOCUS_ENTER, FOCUS_EXIT, FOCUS_GRACE,
    REPEAT_FAILURE_LENGTH, SHORT_GAP, STOP_GRACE,
    SUCCESS_COOLDOWN, THINK_AFTER, THINK_DOT_STEP, TILT_BLINK_AT, TILT_BLINK_LENGTH,
    TILT_HOLD, TILT_IN, TILT_OUT, YAWN_AFTER, YAWN_GAP,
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


def test_fatigue_repeats_with_one_slow_blink_between_yawns(motion):
    event(motion, 0, "PreToolUse")
    assert sample(motion, YAWN_AFTER).face == Face(base="yawn")
    assert sample(motion, YAWN_AFTER + 1).body_stretch > 0
    assert sample(motion, YAWN_AFTER + 200).short == "slow_blink"
    assert sample(motion, YAWN_AFTER + 201.5).short is None
    assert sample(motion, YAWN_AFTER + YAWN_GAP[0] - 1).short is None
    assert sample(motion, YAWN_AFTER + YAWN_GAP[1]).short == "yawn"


def test_slow_blink_closes_holds_and_returns_to_the_focus_pose(motion):
    event(motion, 0, "PreToolUse")
    sample(motion, YAWN_AFTER)
    start = YAWN_AFTER + 200
    base = sample(motion, start)
    assert base.head_y == FOCUS_DROP and base.eye_scale == 1

    closing = sample(motion, start + .2)
    assert closing.eye_scale == pytest.approx((1 + BLINK_CLOSED) / 2)
    assert closing.head_y == pytest.approx(FOCUS_DROP + 3)
    for age in (.4, .7, 1.0):
        closed = sample(motion, start + age)
        assert closed.eye_scale == pytest.approx(BLINK_CLOSED)
        assert closed.head_y == pytest.approx(FOCUS_DROP + 6)
        assert closed.suppress_auto_blink and closed.face == base.face

    rising = sample(motion, start + 1.15)
    assert rising.head_y == pytest.approx(FOCUS_DROP + 3)
    reopening = sample(motion, start + 1.3)
    assert reopening.head_y == pytest.approx(FOCUS_DROP)
    assert BLINK_CLOSED < reopening.eye_scale < 1
    end = sample(motion, start + 1.5)
    assert end.eye_scale == 1 and end.head_y == FOCUS_DROP
    assert end.short is None and end.suppress_auto_blink
    assert sample(motion, start + 2.499).suppress_auto_blink
    assert not sample(motion, start + 2.5).suppress_auto_blink


def test_interaction_cancels_slow_blink_and_retains_the_one_second_guard(motion):
    event(motion, 0, "PreToolUse")
    sample(motion, YAWN_AFTER)
    at = YAWN_AFTER + 200
    assert sample(motion, at).short == "slow_blink"
    sample(motion, at + .4)
    _, scheduler = motion
    scheduler.set_interacting(True)
    assert sample(motion, at + .6) == Motion(suppress_auto_blink=True)
    scheduler.set_interacting(False)
    assert sample(motion, at + 1.39).suppress_auto_blink
    assert not sample(motion, at + 1.41).suppress_auto_blink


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
