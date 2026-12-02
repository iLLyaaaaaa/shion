"""3.5.1：一轮结束时清单没做完 → 芯片画琥珀色 ⏸、悬停多一行、诗音说 claude_stopped_unfinished。"""
import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from shion.app import render_widget_image
from shion.lines import LINES_DIR, Lines
from shion.task_board import TaskBoard
from shion.task_chips import DONE_MARK, UNFINISHED_MARK, WIDTH, ROW, tooltip_html
from tests.test_controller import env, qapp  # noqa: F401  (pytest fixtures)
from tests.test_task_progress import UI, chip, plan, tasks, view

KEY = "claude_stopped_unfinished"


def stopped(board, session="s", **kwargs):
    remaining = board.note_cc_stop(session, ended_by_shion=False, now=12, **kwargs)
    return remaining, chip(board, working=())


# ------------------------------------------------------------ task_board
def test_task_list_left_unfinished_marks_the_done_chip():
    board = TaskBoard()
    tasks(board)
    board.note_task_done("s", "1")
    remaining, done = stopped(board)
    assert remaining == 2
    assert (done.status, done.unfinished, done.progress) == ("done", 2, "1/3")


def test_plan_list_left_unfinished_marks_the_done_chip():
    board = TaskBoard()
    plan(board, ["completed", "in_progress", "pending"])
    board.note_plan("s", {"wrap": True})  # 中途收尾：还有 pending，清单保持原样
    remaining, done = stopped(board)
    assert (remaining, done.unfinished, done.progress) == (2, 2, "1/3")


@pytest.mark.parametrize("source", ["task", "plan"])
def test_finished_list_is_a_normal_done(source):
    board = TaskBoard()
    if source == "task":
        tasks(board, count=2)
        board.note_task_done("s", "1")
        board.note_task_done("s", "2")
    else:
        plan(board, ["completed", "completed"])
    remaining, done = stopped(board)
    assert (remaining, done.unfinished, done.progress) == (0, 0, "2/2")


def test_session_without_list_is_a_normal_done():
    board = TaskBoard()
    view(board)
    remaining, done = stopped(board)
    assert (remaining, done.status, done.unfinished) == (0, "done", 0)


def test_ended_by_shion_is_unchanged():
    board = TaskBoard()
    tasks(board)
    view(board)
    assert board.note_cc_stop("s", ended_by_shion=True, now=12) == 0
    assert view(board, working=()).all_chips == ()


def test_next_turn_clears_the_mark_and_keeps_the_list():
    board = TaskBoard()
    tasks(board)
    board.note_task_done("s", "1")
    stopped(board)
    board.note_cc_turn("s")
    working = chip(board)
    assert (working.status, working.unfinished, working.progress) == ("working", 0, "1/3")
    board.note_task_done("s", "2")
    board.note_task_done("s", "3")
    remaining, done = stopped(board)
    assert (remaining, done.unfinished, done.progress) == (0, 0, "3/3")


def test_privacy_keeps_the_mark_without_titles():
    board = TaskBoard()
    tasks(board)
    board.note_task_done("s", "1")
    view(board, private=True)
    board.note_cc_stop("s", ended_by_shion=False, now=12)
    done = chip(board, working=(), private=True)
    assert (done.unfinished, done.progress, done.plan_items) == (2, "1/3", ())


def test_unfinished_chip_is_dismissed_and_cleared_like_done():
    board = TaskBoard()
    tasks(board)
    stopped(board)
    board.dismiss_done(("claude_code", "s"))
    assert view(board, working=()).all_chips == ()
    tasks(board, "t")
    stopped(board, "t")
    board.clear_done()
    assert view(board, working=()).all_chips == ()


def test_wrap_up_counts_items_beyond_the_title_limit():
    board = TaskBoard()
    plan(board, ["completed", "pending"], more=5)
    assert board.note_cc_stop("s", ended_by_shion=False, now=12) == 6  # 1 项 + 超出的 5 项
    board.note_cc_turn("s")
    view(board)
    board.note_plan("s", {"done": [2]})
    board.note_plan("s", {"wrap": True})  # 没有 pending 了：超出的那些也算完成
    assert board.note_cc_stop("s", ended_by_shion=False, now=13) == 0


def test_unfinished_row_is_evicted_like_any_done_row():
    from shion.task_board import MAX_DONE
    board = TaskBoard()
    tasks(board, "old")
    board.note_cc_stop("old", ended_by_shion=False, now=1)
    for number in range(MAX_DONE):
        board.note_cc_stop(f"s{number}", ended_by_shion=False, now=2 + number)
    keys = [c.key for c in view(board, working=()).all_chips]
    assert len(keys) == MAX_DONE and ("claude_code", "old") not in keys


def test_link_off_hides_the_mark_and_a_new_round_after_it_has_no_list():
    board = TaskBoard()
    tasks(board)
    view(board)
    board.note_cc_stop("s", ended_by_shion=False, now=12)
    assert view(board, working=(), link=False).all_chips == ()  # 关掉联动：清单清空，CC 标签隐藏
    view(board, link=True)  # 再打开：这个会话开始新一轮
    assert board.note_cc_stop("s", ended_by_shion=False, now=13) == 0


def test_repeated_stop_returns_the_same_count():
    board = TaskBoard()
    tasks(board)
    assert board.note_cc_stop("s", ended_by_shion=False, now=12) == 3
    board.note_task_done("s", "1")  # 迟到的事件不改已结束那一行
    assert board.note_cc_stop("s", ended_by_shion=False, now=13) == 3


# ------------------------------------------------------------ 悬停与文案
@pytest.mark.parametrize("lang", ["zh", "en", "ja"])
def test_tooltip_has_the_remaining_line_after_the_header(lang):
    ui = Lines(lang).ui
    board = TaskBoard()
    tasks(board)
    board.note_task_done("s", "1")
    board.note_cc_stop("s", ended_by_shion=False, now=12)
    done = chip(board, working=())
    html = tooltip_html(done, ui)
    line = ui("task_board_unfinished", n=2)
    assert "2" in line and line != "task_board_unfinished"
    assert html.index(done.plan_header) < html.index(line.split("2")[0]) < html.index("任务2")
    normal = TaskBoard()
    tasks(normal, count=1)
    normal.note_task_done("s", "1")
    normal.note_cc_stop("s", ended_by_shion=False, now=12)
    assert line.split("2")[0] not in tooltip_html(chip(normal, working=()), ui)


@pytest.mark.parametrize("lang", ["zh", "en", "ja"])
def test_new_line_category_has_four_native_lines(lang):
    raw = json.loads((LINES_DIR / f"{lang}.json").read_text(encoding="utf-8"))
    pool = raw["lines"][KEY]
    assert len(pool) == len(set(pool)) == 4
    assert not any(ch.isdigit() for line in pool for ch in line)
    assert set(pool).isdisjoint(raw["lines"]["claude_done"])


# ------------------------------------------------------------ 状态机与 controller
def test_state_picks_the_new_line_only_when_unfinished(env):
    from datetime import datetime
    state = env.ctl.state
    keys = lambda r: [x.key for x in r]
    now = datetime(2026, 12, 2, 10)
    assert KEY in keys(state.claude_event("stop", None, now, "a", unfinished=True))
    assert "claude_done" in keys(state.claude_event("stop", None, now, "b"))


def _run_turn(ctl, session, finish):
    ctl.handle_event("prompt", meta={"session": session})
    ctl.handle_event("tool_done", meta={"session": session, "tool_id": "p", "task": {"src": "plan", "items": [
        {"status": "completed" if finish else "in_progress", "title": "一"},
        {"status": "completed" if finish else "pending", "title": "二"}]}})
    ctl.handle_event("stop", meta={"session": session})


def test_controller_says_the_new_line_and_draws_pause(env):
    env.win.setAttribute(Qt.WA_DontShowOnScreen)
    env.win.show()
    ctl = env.ctl
    _run_turn(ctl, "u", finish=False)
    assert env.said[-1] in ctl.lines._lines[KEY]
    assert env.data.stats["claude_tasks"] == 1  # 计数、done 表情照旧
    assert env.win.sprite_name == "done"
    chips = ctl._task_chips
    done, = chips.view.all_chips
    assert (done.unfinished, done.progress) == (2, "0/2")
    colors = _mark_colors(chips)
    assert UNFINISHED_MARK.rgb() in colors and DONE_MARK.rgb() not in colors
    env.advance(4)
    _run_turn(ctl, "u", finish=True)
    assert env.said[-1] in ctl.lines._lines["claude_done"]
    done, = chips.view.all_chips
    assert done.unfinished == 0
    colors = _mark_colors(chips)
    assert DONE_MARK.rgb() in colors and UNFINISHED_MARK.rgb() not in colors


def test_round_ended_by_shion_never_says_the_new_line(env):
    ctl = env.ctl
    ctl.handle_event("prompt", meta={"session": "x"})
    ctl.handle_event("tool_done", meta={"session": "x", "tool_id": "p", "task": {"src": "plan", "items": [
        {"status": "in_progress", "title": "一"}, {"status": "pending", "title": "二"}]}})
    ctl._end_pending.add("x")  # 诗音这边结束了这一轮，CC 随后照常发 Stop
    env.said.clear()
    ctl.handle_event("stop", meta={"session": "x"})
    lines = ctl.lines._lines
    assert not any(t in lines[KEY] or t in lines["claude_done"] for t in env.said)
    assert ctl._task_chips.view is None or not ctl._task_chips.view.all_chips


@pytest.mark.parametrize("display_priority,said", [(2, False), (3, True)])
def test_v2_display_ranks_the_new_line_like_claude_done(env, monkeypatch, display_priority, said):
    from types import SimpleNamespace
    from shion.state import Reaction
    ctl = env.ctl
    monkeypatch.setattr(ctl, "v2", SimpleNamespace(core=SimpleNamespace(enabled=True),
                                                   display=SimpleNamespace(priority=display_priority)))
    for key in ("claude_done", KEY):
        env.said.clear()
        ctl.react([Reaction("say", key)])
        assert bool(env.said) == said and (not said or env.said[-1] in ctl.lines._lines[key])


def _mark_colors(chips):
    chips.follow()
    image = render_widget_image(chips)
    found = set()
    for x in range(WIDTH - 22, WIDTH - 6):
        for y in range(2, ROW - 2):
            color = QColor(image.pixel(x, y))
            found.add(color.rgb())
    return found
