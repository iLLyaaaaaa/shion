from dataclasses import dataclass, replace
import math
import random

import pytest

from shion.work_motion import (
    FAILURE_COOLDOWN, FOCUS_ANGLE, FOCUS_DROP, FOCUS_ENTER, FOCUS_EXIT, FOCUS_GRACE,
    HALF_EYE_LENGTH, REPEAT_FAILURE_LENGTH, SHORT_GAP, SPARK_COUNT, SPARK_GAP,
    SPARK_LIFETIME, SPARK_STEP, STOP_GRACE,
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


def test_focus_enters_holds_and_returns_without_periodic_nods(motion):
    event(motion, 0, "PreToolUse")
    first = sample(motion, 0.0)
    assert first.focus and first.head_roll == first.head_y == 0
    midway = sample(motion, FOCUS_ENTER / 2)
    assert midway.head_roll == pytest.approx(FOCUS_ANGLE / 2)
    assert midway.head_y == pytest.approx(FOCUS_DROP / 2)
    assert midway.ahoge > 0 and midway.hair > 0
    for t in (FOCUS_ENTER, 0.9, 2.7, 8.1, 15.4, 20.2, 23):
        state = sample(motion, t)
        assert state.focus
        assert state.head_roll == FOCUS_ANGLE and state.head_y == FOCUS_DROP
        assert 5 <= state.head_roll <= 6 and 10 <= state.head_y <= 12
        assert state.eye_drop == 2
        assert state.hair == state.ahoge == 0
    event(motion, 23, "PostToolUse")
    assert sample(motion, 23 + FOCUS_GRACE).head_roll == FOCUS_ANGLE
    halfway_back = sample(motion, 23 + FOCUS_GRACE + FOCUS_EXIT / 2)
    assert halfway_back.head_roll == pytest.approx(FOCUS_ANGLE / 2)
    assert halfway_back.hair < 0 and halfway_back.ahoge < 0
    assert sample(motion, 23 + FOCUS_GRACE + FOCUS_EXIT) == Motion()


def test_focus_resumes_from_current_pose_when_tool_starts_during_return(motion):
    event(motion, 0, "PreToolUse")
    event(motion, 1, "PostToolUse")
    at = 1 + FOCUS_GRACE + FOCUS_EXIT / 2
    original = sample(motion, at)
    event(motion, at, "PreToolUse", "b")
    assert sample(motion, at).head_roll == original.head_roll
    assert sample(motion, at + FOCUS_ENTER).head_roll == pytest.approx(FOCUS_ANGLE)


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
    assert repeat == replace(prior, short="repeat_failure", face=Face(mouth="wavy"), sparks=())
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
    assert running.focus and not running.sparks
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


def test_fatigue_repeats_with_one_half_eye_between_yawns(motion):
    event(motion, 0, "PreToolUse")
    assert sample(motion, YAWN_AFTER).face == Face(base="yawn")
    assert sample(motion, YAWN_AFTER + 1).body_stretch > 0
    assert sample(motion, YAWN_AFTER + 200).face.base == "tired"
    assert sample(motion, YAWN_AFTER + 200 + HALF_EYE_LENGTH).short is None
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


def spark_births(motion, start, end, *, steps=120):
    observed = set()
    for i in range(round((end - start) * steps) + 1):
        now = start + i / steps
        for spark in sample(motion, now).sparks:
            born = now - SPARK_LIFETIME * (1 - math.sqrt(spark.opacity))
            observed.add(round(born, 6))
    return sorted(observed)


def test_spark_bursts_have_randomized_cadence_and_need_a_running_tool(motion):
    assert not spark_births(motion, 0, 2)
    event(motion, 2, "PreToolUse")
    births = spark_births(motion, 2, 10)
    gaps = [b - a for a, b in zip(births, births[1:])]
    bursts = [1]
    for gap in gaps:
        if gap >= SPARK_GAP[0] - 1e-6:
            assert gap <= SPARK_GAP[1] + 1e-6
            bursts.append(1)
        else:
            assert SPARK_STEP[0] - 1e-6 <= gap <= SPARK_STEP[1] + 1e-6
            bursts[-1] += 1
    assert len(bursts) >= 3
    assert all(SPARK_COUNT[0] <= count <= SPARK_COUNT[1] for count in bursts[:-1])


def test_spark_size_travel_and_fade_in_rig_pixels(motion):
    event(motion, 0, "PreToolUse")
    first = sample(motion, 0).sparks[0]
    assert 10 <= first.size <= 16
    assert (first.dx, first.dy, first.opacity) == (0, 0, 1)

    halfway = sample(motion, 0.225).sparks[0]
    assert halfway.dx > 0 > halfway.dy
    assert 25 <= math.hypot(halfway.dx, halfway.dy) / 0.75 <= 40
    assert halfway.opacity == pytest.approx(0.25)

    before_end = sample(motion, 0.449).sparks
    at_end = sample(motion, 0.45).sparks
    assert before_end[0].opacity < 0.001
    assert len(at_end) == len(before_end) - 1


def test_focus_grace_finishes_only_the_already_started_spark_burst(motion):
    event(motion, 0, "PreToolUse")
    assert spark_births(motion, 0, 0.05) == [0.0]
    # Stop the last running tool before the second particle of the first burst.
    event(motion, 0.05, "PostToolUse")
    rest = spark_births(motion, 0.05, FOCUS_GRACE + FOCUS_EXIT)
    assert len(rest) == random.Random(13).randint(*SPARK_COUNT)
    assert rest[-1] < 1.5
    assert not sample(motion, FOCUS_GRACE + FOCUS_EXIT).sparks


def test_stop_in_spark_gap_does_not_begin_a_grace_burst():
    reference_clock = Clock()
    reference = reference_clock, WorkMotion(reference_clock, seed=13)
    event(reference, 0, "PreToolUse")
    births = spark_births(reference, 0, 4)
    last = next(a for a, b in zip(births, births[1:]) if b - a >= SPARK_GAP[0])
    at = last + 0.1

    clock = Clock()
    motion = clock, WorkMotion(clock, seed=13)
    event(motion, 0, "PreToolUse")
    event(motion, at, "PostToolUse")
    assert spark_births(motion, at, at + FOCUS_GRACE) == [b for b in births if at - SPARK_LIFETIME < b <= last]


@pytest.mark.parametrize("short", ["success", "failure", "yawn"])
def test_sparks_pause_during_short_actions_and_resume(short):
    clock = Clock()
    motion = clock, WorkMotion(clock, seed=13)
    event(motion, 0, "PreToolUse")
    assert sample(motion, 0).sparks
    if short == "yawn":
        at = YAWN_AFTER
    else:
        event(motion, 1, "PreToolUse", "continuing")
        at = 6
        event(motion, at, "PostToolUse" if short == "success" else "PostToolUseFailure")
    start = sample(motion, at)
    assert start.short == short and not start.sparks
    assert not sample(motion, at + 0.3).sparks
    assert spark_births(motion, at + 2.6, at + 5)
