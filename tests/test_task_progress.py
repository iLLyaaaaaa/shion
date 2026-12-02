"""3.4 任务进度芯片（方案 A）：清单数据、芯片绘制、悬停提示、controller 接线。"""
import logging
import os
import re
from dataclasses import replace
from html import escape

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from shion.app import render_snapshot
from shion.lines import Lines
from shion.sessions import SessionNames
from shion.task_board import MAX_ITEMS, MAX_LISTS, BoardInputs, TaskBoard, TaskChip
from shion.task_chips import TOOLTIP_WIDTH, tooltip_html
from tests.test_controller import env, qapp  # noqa: F401  (pytest fixtures)

UI = Lines("zh").ui


def view(board, *, working=("s",), private=False, names=None, link=True):
    names = names or SessionNames()
    return board.snapshot(BoardInputs(cc_working=working, private=private, cc_link_enabled=link),
                          now=10, session_names=names, ui=UI)


def chip(board, **kwargs):
    found, = view(board, **kwargs).all_chips
    return found


def tasks(board, session="s", count=3):
    for number in range(1, count + 1):
        board.note_task_created(session, str(number), f"任务{number}")


# ------------------------------------------------------------ CLI（task 来源）
def test_create_and_complete_updates_progress_and_current_title():
    board = TaskBoard()
    tasks(board)
    first = chip(board)
    assert (first.progress, first.name) == ("0/3", "任务1")
    board.note_task_done("s", "1")
    assert (chip(board).progress, chip(board).name) == ("1/3", "任务2")


def test_task_completed_and_task_update_completed_count_once():
    board = TaskBoard()
    tasks(board)
    for _ in range(2):
        board.note_task_done("s", "2")  # TaskCompleted
        board.note_task_update("s", "2", "completed")  # PostToolUse TaskUpdate
    assert chip(board).progress == "1/3"


def test_out_of_order_completion_and_unknown_ids_are_ignored():
    board = TaskBoard()
    tasks(board)
    board.note_task_done("s", "3")
    board.note_task_done("s", "99")
    board.note_task_update("s", "98", "in_progress")
    board.note_task_done("other", "1")
    current = chip(board)
    assert (current.progress, current.name) == ("1/3", "任务1")
    assert [mark for mark, _ in current.plan_items] == ["current", "pending", "done"]


def test_in_progress_sets_current_task_and_deleted_removes_it():
    board = TaskBoard()
    tasks(board)
    board.note_task_update("s", "3", "in_progress")
    assert chip(board).name == "任务3"
    board.note_task_update("s", "3", "deleted")
    current = chip(board)
    assert (current.progress, current.name) == ("0/2", "任务1")
    board.note_task_update("s", "2", "in_progress")
    board.note_task_done("s", "2")
    assert chip(board).name == "任务1"  # 进行中的那项完成后退回第一个没完成的


def test_new_task_after_everything_done_starts_a_new_list():
    board = TaskBoard()
    tasks(board, count=2)
    board.note_task_done("s", "1")
    board.note_task_done("s", "2")
    assert chip(board).progress == "2/2"
    board.note_task_created("s", "3", "新的")
    assert (chip(board).progress, chip(board).name) == ("0/1", "新的")


def test_new_turn_drops_only_finished_lists():
    board = TaskBoard()
    tasks(board, "a", 2)
    tasks(board, "b", 2)
    board.note_task_done("a", "1")
    board.note_task_done("a", "2")
    board.note_task_done("b", "1")
    board.note_cc_turn("a")
    board.note_cc_turn("b")
    a, b = view(board, working=("a", "b")).all_chips
    assert a.progress == "" and a.plan_header == ""
    assert b.progress == "1/2"


def test_done_chip_keeps_last_progress():
    board = TaskBoard()
    tasks(board, count=2)
    view(board)
    board.note_task_done("s", "2")
    board.note_task_done("s", "1")
    board.note_cc_stop("s", ended_by_shion=False, now=12)
    done = chip(board, working=())
    assert (done.status, done.progress) == ("done", "2/2")


def test_title_limit_counts_extra_items_without_titles():
    board = TaskBoard()
    tasks(board, count=MAX_ITEMS + 5)
    board.note_task_done("s", str(MAX_ITEMS + 3))
    current = chip(board)
    assert current.progress == f"1/{MAX_ITEMS + 5}"
    assert len(current.plan_items) == 12 and current.plan_more == MAX_ITEMS + 5 - 12
    assert board._lists["s"].items[MAX_ITEMS][1] is None


# ------------------------------------------------------------ 桌面端（plan 来源）
def plan(board, statuses, session="s", **extra):
    board.note_plan(session, {"src": "plan", "items": [
        {"status": status, "title": f"步骤{i}"} for i, status in enumerate(statuses, 1)], **extra})


def test_plan_items_replace_and_advance():
    board = TaskBoard()
    plan(board, ["in_progress", "pending", "pending"])
    assert (chip(board).progress, chip(board).name) == ("0/3", "步骤1")
    board.note_plan("s", {"src": "plan", "advance": True})
    assert (chip(board).progress, chip(board).name) == ("1/3", "步骤2")
    plan(board, ["completed", "in_progress"])
    assert (chip(board).progress, chip(board).name) == ("1/2", "步骤2")


def test_plan_done_start_wrap_and_out_of_range():
    board = TaskBoard()
    plan(board, ["in_progress", "pending", "pending", "pending"])
    board.note_plan("s", {"src": "plan", "done": [2, 9], "start": 4})
    current = chip(board)
    assert (current.progress, current.name) == ("1/4", "步骤4")
    assert [m for m, _ in current.plan_items] == ["pending", "done", "pending", "current"]
    board.note_plan("s", {"src": "plan", "start": 7})
    assert chip(board).name == "步骤4"
    board.note_plan("s", {"src": "plan", "done": [1, 3]})
    board.note_plan("s", {"src": "plan", "wrap": True})  # 只剩进行中的最后一步：收尾时勾完
    assert chip(board).progress == "4/4"
    board.note_plan("s", {"src": "plan", "advance": True})  # 没有没完成的项：忽略
    assert chip(board).progress == "4/4"


def test_plan_wrap_in_the_middle_keeps_the_list():
    board = TaskBoard()
    plan(board, ["completed", "in_progress", "pending", "pending"])
    board.note_plan("s", {"src": "plan", "wrap": True})
    current = chip(board)
    assert (current.progress, current.name) == ("1/4", "步骤2")
    assert [m for m, _ in current.plan_items] == ["done", "current", "pending", "pending"]
    board.note_plan("s", {"src": "plan", "advance": True})  # 之后照常推进
    assert chip(board).progress == "2/4"


def test_plan_more_is_counted_and_finished_by_wrap():
    board = TaskBoard()
    plan(board, ["completed", "in_progress"], more=3)
    assert chip(board).progress == "1/5"
    board.note_plan("s", {"src": "plan", "wrap": True})
    assert chip(board).progress == "5/5"


def test_plan_changes_without_a_plan_list_are_ignored():
    board = TaskBoard()
    board.note_plan("s", {"src": "plan", "advance": True, "done": [1], "wrap": True})
    assert chip(board).progress == ""
    tasks(board)
    board.note_plan("s", {"src": "plan", "wrap": True})  # 来源是 task：不认
    assert chip(board).progress == "0/3"


def test_later_source_replaces_earlier_one():
    board = TaskBoard()
    tasks(board)
    plan(board, ["pending"])
    assert chip(board).progress == "0/1"
    board.note_task_done("s", "1")  # 孤立的完成事件不建 task 清单
    assert chip(board).progress == "0/1"
    board.note_task_created("s", "7", "终端")
    assert (chip(board).progress, chip(board).name) == ("0/1", "终端")


# ------------------------------------------------------------ 子代理
def test_subagents_count_only_started_typed_agents_and_never_go_negative():
    board = TaskBoard()
    board.note_subagent("s", "x", "", started=True)
    board.note_subagent("s", "lonely", None, started=False)
    assert chip(board).subagents == 0
    board.note_subagent("s", "a", "Explore", started=True)
    board.note_subagent("s", "a", "Explore", started=True)
    board.note_subagent("s", "b", "Plan", started=True)
    assert chip(board).subagents == 2
    for agent in ("a", "a", "b", "c"):
        board.note_subagent("s", agent, "", started=False)
    assert chip(board).subagents == 0
    board.note_subagent("s", "d", "Explore", started=True)
    board.note_cc_stop("s", ended_by_shion=False, now=11)
    assert chip(board, working=()).subagents == 0


# ------------------------------------------------------------ 隐私、淘汰、联动关闭
def test_privacy_forgets_titles_but_keeps_numbers():
    board = TaskBoard()
    names = SessionNames()
    names.note("s", "proj")
    tasks(board)
    board.forget_titles()
    private = chip(board, private=True, names=names)
    assert private.progress == "0/3" and private.name == "会话 1"
    assert private.plan_items == () and "proj" not in private.plan_header
    public = chip(board, names=names)
    assert public.name == "proj" and public.progress == "0/3"
    assert all("任务" not in title for _, title in public.plan_items)


def test_private_snapshot_also_forgets_titles():
    board = TaskBoard()
    tasks(board)
    view(board, private=True)
    assert chip(board).name != "任务1"


def test_lists_are_evicted_and_cleared_when_link_is_off():
    board = TaskBoard()
    for index in range(MAX_LISTS + 3):
        tasks(board, f"s{index}", 1)
    assert len(board._lists) == MAX_LISTS and "s0" not in board._lists
    board.note_subagent("s5", "a", "Explore", started=True)
    view(board, link=False)
    assert not board._lists and not board._agents


def test_sessions_without_lists_are_unchanged():
    names = SessionNames()
    names.note("s", "proj")
    plain = chip(TaskBoard(), names=names)
    expected = TaskChip(plain.key, plain.source, "proj", "working", plain.started_at, None, plain.tooltip)
    assert plain == expected
    board = TaskBoard()
    tasks(board, "other")
    assert chip(board, names=names) == expected


# ------------------------------------------------------------ 悬停提示
def old_tooltip_html(tip):
    wrapped = re.sub(r"\S{16}(?=\S)", r"\g<0>" + "​", tip)
    body = escape(wrapped).replace("\n", "<br>")
    return (f'<qt><table width="{TOOLTIP_WIDTH}" cellspacing="0" cellpadding="0">'
            f"<tr><td>{body}</td></tr></table></qt>")


def test_tooltip_without_list_matches_3_3_and_titles_are_escaped():
    plain = chip(TaskBoard())
    assert tooltip_html(plain, UI) == old_tooltip_html(plain.tooltip)
    board = TaskBoard()
    board.note_task_created("s", "1", "<b>x</b> & y")
    for number in range(2, 15):
        board.note_task_created("s", str(number), f"t{number}")
    board.note_subagent("s", "a", "Explore", started=True)
    html = tooltip_html(chip(board), UI)
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt; &amp; y" in html
    assert "#75B9F8" in html and "#8C8C8C" in html
    assert "……还有 2 项" in html and "子代理 ×1" in html
    assert html.index("任务 0/14") < html.index("子代理") < html.index("工作中")


def test_progress_does_not_change_chip_geometry(env):
    from PySide6.QtCore import Qt
    env.win.setAttribute(Qt.WA_DontShowOnScreen)
    env.win.show()
    ctl = env.ctl
    ctl.handle_event("prompt", meta={"session": "g", "project": "proj"})
    chips = ctl._task_chips
    before = (chips.geometry(), list(chips._row_rects))
    ctl.handle_event("task_created", meta={"session": "g", "task_id": "1", "title": "很长很长很长很长很长很长的任务标题"})
    assert chips._rows[0][5] == "0/1"
    assert (chips.geometry(), list(chips._row_rects)) == before


@pytest.mark.parametrize("lang", ["zh", "en", "ja"])
def test_progress_snapshot_renders_in_every_language(qapp, lang):
    image = render_snapshot(state="desk", height=260, at=0.6, chips="progress", lang=lang)
    assert not image.isNull() and image.width() > 400


# ------------------------------------------------------------ controller 接线
def test_controller_feeds_board_and_never_logs_titles(env, caplog):
    ctl = env.ctl
    caplog.set_level(logging.INFO)
    ctl.handle_event("prompt", meta={"session": "one", "project": "proj"})
    for number, title in ((1, "秘密标题甲"), (2, "秘密标题乙")):
        ctl.handle_event("task_created", meta={"session": "one", "task_id": str(number), "title": title})
    chips = ctl._task_chips
    first, = chips.view.all_chips
    assert (first.name, first.progress) == ("秘密标题甲", "0/2")
    ctl.handle_event("tool_done", meta={"session": "one", "tool_id": "t",
                                        "task": {"src": "task", "id": "1", "status": "completed"}})
    ctl.handle_event("task_done", meta={"session": "one", "task_id": "1", "title": "秘密标题甲"})
    assert chips.view.all_chips[0].progress == "1/2"
    ctl.handle_event("subagent_start", meta={"session": "one", "agent_id": "a", "agent_type": "Explore"})
    assert chips.view.all_chips[0].subagents == 1
    ctl.handle_event("subagent_stop", meta={"session": "one", "agent_id": "a"})
    assert chips.view.all_chips[0].subagents == 0
    assert "秘密标题" not in caplog.text


def test_controller_applies_plan_even_when_tool_result_is_rewritten(env):
    ctl = env.ctl
    ctl.handle_event("prompt", meta={"session": "d"})
    ctl.handle_event("tool_done", meta={"session": "d", "tool_id": "p", "task": {"src": "plan", "items": [
        {"status": "in_progress", "title": "一"}, {"status": "pending", "title": "二"}]}})
    ctl._interrupted.add("d")
    ctl.handle_event("tool_error", "x", {"session": "d", "tool_id": "q",
                                         "task": {"src": "plan", "advance": True}})
    current = ctl._task_chips.view.all_chips[0]
    assert (current.name, current.progress) == ("二", "1/2")


def test_controller_privacy_forgets_titles_for_good(env):
    ctl = env.ctl
    ctl.handle_event("prompt", meta={"session": "p", "project": "proj"})
    ctl.handle_event("task_created", meta={"session": "p", "task_id": "1", "title": "标题"})
    ctl.set_privacy(True)
    hidden = ctl._task_chips.view.all_chips[0]
    assert hidden.progress == "0/1" and hidden.name != "标题" and hidden.plan_items == ()
    ctl.handle_event("tool_done", meta={"session": "p", "tool_id": "x", "task": {"src": "plan", "items": [
        {"status": "pending", "title": "隐私里的标题"}]}})
    ctl.set_privacy(False)
    shown = ctl._task_chips.view.all_chips[0]
    assert shown.progress == "0/1" and shown.name == "proj"
    assert all("标题" not in title for _, title in shown.plan_items)


def test_controller_prompt_drops_finished_list_even_in_privacy(env):
    ctl = env.ctl
    ctl.set_privacy(True)
    ctl.handle_event("prompt", meta={"session": "q"})
    ctl.handle_event("task_created", meta={"session": "q", "task_id": "1"})
    ctl.handle_event("task_done", meta={"session": "q", "task_id": "1"})
    assert ctl._task_chips.view.all_chips[0].progress == "1/1"
    ctl.handle_event("prompt", meta={"session": "q"})
    assert ctl._task_chips.view.all_chips[0].progress == ""


def test_deleting_every_task_drops_the_list():
    from shion.task_board import TaskBoard
    board = TaskBoard()
    board.note_task_created("s", "1", "a")
    board.note_task_created("s", "2", "b")
    board.note_task_update("s", "1", "deleted")
    assert board._lists["s"].progress() == (0, 1)
    board.note_task_update("s", "2", "deleted")
    assert "s" not in board._lists  # 不留 0/0
    board.note_task_update("s", "2", "completed")  # 迟到的事件忽略
    board.note_task_created("s", "3", "c")
    assert board._lists["s"].progress() == (0, 1)


def test_task_update_event_changes_the_list_without_ending_a_tool(env):
    """3.6 S3：清单变化在检查点之前单独到；不算工具结束、不触发小动作，同样遵守隐私模式。"""
    ctl = env.ctl
    ctl.handle_event("prompt", meta={"session": "u"})
    ctl.handle_event("working", '{"tool": "other", "target": ""}', {"session": "u", "tool_id": "t"})
    starts = ctl.state.tool_starts("u")
    plan = {"src": "plan", "items": [{"status": "completed", "title": "甲"}, {"status": "in_progress", "title": "乙"}]}
    fed = []
    original, ctl._feed_work_motion = ctl._feed_work_motion, lambda *a, **k: fed.append(a)
    ctl.handle_event("task_update", meta={"session": "u", "task": plan})
    assert ctl._task_chips.view.all_chips[0].progress == "1/2"
    assert ctl.state.tool_starts("u") == starts and starts and fed == []
    ctl._feed_work_motion = original
    ctl.handle_event("task_update", meta={"session": "u", "task": {"src": "plan", "advance": True}})
    ctl.handle_event("work_stopped", meta={"session": "u"})
    ctl.handle_event("stop", meta={"session": "u"})
    assert ctl.task_board._lists["u"].progress() == (2, 2)
    ctl.set_privacy(True)
    ctl.handle_event("task_update", meta={"session": "u", "task": plan})
    assert all(item[1] is None for item in ctl.task_board._lists["u"].items)
    ctl.handle_event("task_update", meta={"session": "u"})  # 内容被清理掉：忽略
