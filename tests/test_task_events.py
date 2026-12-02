"""3.4 S1：任务进度 hook 事件（只观察）、PostToolUse 附带的清单变化、服务端清理。

样例结构来自 S0 探针（docs/experiments/task-events-probe.md）。
"""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from shion.loopback import write_token
from shion.remote import RemoteHub
from shion.server import ShionServer, clean_task, parse_meta
from tests.link_support import link, link_port

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "shion_hook.py"
OBSERVE = ("TaskCreated", "TaskCompleted", "SubagentStart", "SubagentStop")

# S0 实测到的 stdin 结构（值是编的）
TASK_CREATED = {"session_id": "s1", "cwd": "D:/work/proj", "prompt_id": "p1", "hook_event_name": "TaskCreated",
                "task_id": "3", "task_subject": "Count lines in gamma.txt",
                "task_description": "不应转发的描述", "transcript_path": "C:/t.jsonl"}
SUBAGENT_STOP = {"session_id": "s1", "cwd": "D:/work/proj", "hook_event_name": "SubagentStop",
                 "agent_id": "a0123456789abcdef", "agent_type": "Explore", "stop_hook_active": False,
                 "agent_transcript_path": "C:/a.jsonl", "last_assistant_message": "不应转发的回复",
                 "background_tasks": [], "session_crons": []}
TASK_UPDATE = {"session_id": "s1", "tool_name": "TaskUpdate", "tool_use_id": "u1",
               "tool_input": {"taskId": "2", "status": "in_progress"},
               "tool_response": {"success": True, "taskId": "2", "updatedFields": ["status"],
                                 "statusChange": {"from": "pending", "to": "in_progress"}}}
PLAN_FIRST = {"session_id": "s1", "tool_name": "mcp__ccd_turn__update_plan", "tool_use_id": "u2",
              "mcp_server": {"name": "ccd_turn", "source": "app"},
              "tool_input": {"items": [{"content": "读取一个文件", "status": "in_progress"},
                                       {"content": "演示状态切换", "status": "pending"},
                                       {"content": "回答工具名", "status": "pending"}],
                             "scope": "first_task"},
              "tool_response": [{"type": "text", "text": "Plan shown (3 steps)."}]}
PLAN_ADVANCE = {**PLAN_FIRST, "tool_use_id": "u3", "tool_input": {"advance": True}}
WRAP_UP = {"session_id": "s1", "tool_name": "mcp__ccd_turn__wrap_up", "tool_use_id": "u4",
           "tool_input": {"recap": "不应转发的总结"}, "tool_response": [{"type": "text", "text": "ok"}]}


@pytest.fixture
def env(tmp_path):
    events, state = [], {"feedback": ""}

    def take(session=None):
        text, state["feedback"] = state["feedback"], ""
        return text

    hub = RemoteHub()
    srv = ShionServer(lambda t, d, m=None: events.append((t, d, m or {})), take, port=0, hub=hub)
    srv.start()
    link(srv, tmp_path)
    yield srv, events, state, tmp_path
    hub.resume()
    srv.stop()


def run_hook(name, port, data_dir, payload=None, stdin=None):
    link_port(port, data_dir)
    e = {**os.environ, "SHION_PORT": str(port), "SHION_DATA_DIR": str(data_dir)}
    raw = stdin if stdin is not None else json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
    return subprocess.run([sys.executable, str(HOOK), name], input=raw, capture_output=True, env=e, timeout=30)


def save(directory, privacy):
    (Path(directory) / "state.json").write_text(json.dumps({"privacy_mode": privacy}), encoding="utf-8")


def load_hook():
    import importlib.util
    spec = importlib.util.spec_from_file_location("shion_hook_task_mod", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ 只观察的 4 个事件
@pytest.mark.parametrize("name,kind", [("TaskCreated", "task_created"), ("TaskCompleted", "task_done"),
                                       ("SubagentStart", "subagent_start"), ("SubagentStop", "subagent_stop")])
def test_observe_events_are_forwarded_silently(env, name, kind):
    srv, events, _, tmp = env
    save(tmp, False)
    payload = {**TASK_CREATED, **SUBAGENT_STOP, "hook_event_name": name}
    r = run_hook(name, srv.port, tmp, payload)
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""
    assert len(events) == 1
    etype, detail, meta = events[0]
    assert etype == kind and detail is None
    assert meta["session"] == "s1" and meta["project"] == "proj"
    if name.startswith("Task"):
        assert meta["task_id"] == "3" and meta["title"] == "Count lines in gamma.txt"
        assert "agent_id" not in meta
    else:
        assert meta["agent_id"] == "a0123456789abcdef" and meta["agent_type"] == "Explore"
        assert "title" not in meta
    assert "不应转发" not in json.dumps(meta, ensure_ascii=False)


@pytest.mark.parametrize("name", OBSERVE)
def test_observe_events_are_silent_when_shion_is_not_running(tmp_path, name):
    write_token(tmp_path, "a" * 64)
    t0 = time.monotonic()
    r = run_hook(name, 1, tmp_path, TASK_CREATED)  # 端口 1：连不上
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""
    assert time.monotonic() - t0 < 4


@pytest.mark.parametrize("name", OBSERVE)
def test_observe_events_are_silent_without_a_token(tmp_path, name):
    r = run_hook(name, "1", tmp_path, TASK_CREATED)  # 没有令牌：一个请求都不发
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""


@pytest.mark.parametrize("name", OBSERVE)
def test_observe_events_are_silent_with_a_wrong_token(env, name):
    srv, events, _, tmp = env
    write_token(tmp, "b" * 64)  # 覆盖成别的令牌：服务端 403
    r = run_hook(name, srv.port, tmp, TASK_CREATED)
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""
    assert events == []


@pytest.mark.parametrize("name", OBSERVE)
def test_observe_events_return_quickly_on_a_hanging_server(tmp_path, name):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(5)  # 接受连接但永远不回包
    write_token(tmp_path, "a" * 64)
    try:
        t0 = time.monotonic()
        r = run_hook(name, s.getsockname()[1], tmp_path, TASK_CREATED)
        assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""
        assert time.monotonic() - t0 < 5
    finally:
        s.close()


@pytest.mark.parametrize("stdin", [b"", b"not json", b"[1,2]", json.dumps({"task_id": ["x"]}).encode()])
@pytest.mark.parametrize("name", OBSERVE)
def test_observe_events_survive_bad_stdin(env, name, stdin):
    srv, events, _, tmp = env
    r = run_hook(name, srv.port, tmp, stdin=stdin)
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""


@pytest.mark.parametrize("privacy", [True, None])
def test_titles_are_not_sent_in_privacy_mode_or_without_a_save(env, privacy):
    srv, events, _, tmp = env
    if privacy is not None:
        save(tmp, privacy)
    for name, payload in (("TaskCreated", TASK_CREATED), ("PostToolUse", PLAN_FIRST)):
        run_hook(name, srv.port, tmp, payload)
    created, plan = events[0][2], events[1][2]
    assert "title" not in created and created["task_id"] == "3"
    assert plan["task"]["items"] == [{"status": "in_progress"}, {"status": "pending"}, {"status": "pending"}]


def test_titles_are_cleaned_and_capped(env):
    srv, events, _, tmp = env
    save(tmp, False)
    subject = "a\u202e\tb\n  c" + "字" * 200
    run_hook("TaskCreated", srv.port, tmp, {**TASK_CREATED, "task_subject": subject})
    title = events[0][2]["title"]
    assert title.startswith("a b c") and len(title) == 80 and "\u202e" not in title


# ------------------------------------------------------------------ PostToolUse
POST_CASES = [TASK_UPDATE, PLAN_FIRST, PLAN_ADVANCE, WRAP_UP,
              {**TASK_UPDATE, "tool_input": {"taskId": ["x"], "status": 5}},
              {**PLAN_FIRST, "tool_input": {"items": "oops"}},
              {**PLAN_FIRST, "tool_input": {"items": [{"content": "x", "status": "weird"}]}},
              {**WRAP_UP, "tool_input": None}]


def _post_outputs(srv, tmp, payload, state):
    """同一个 PostToolUse 在：无反馈、有反馈、被立即中断三种情况下的 (退出码, stdout, stderr)。"""
    out = []
    out.append(run_hook("PostToolUse", srv.port, tmp, payload))
    state["feedback"] = "[诗音] 用户觉得你刚才做得很好。"
    out.append(run_hook("PostToolUse", srv.port, tmp, payload))
    srv.hub.request_interrupt(["s1"])
    out.append(run_hook("PostToolUse", srv.port, tmp, payload))
    return [(r.returncode, r.stdout, r.stderr) for r in out]


@pytest.mark.parametrize("payload", POST_CASES)
def test_post_tool_use_output_is_byte_identical_to_an_ordinary_tool(env, payload):
    srv, events, state, tmp = env
    save(tmp, False)
    baseline = _post_outputs(srv, tmp, {**payload, "tool_name": "Read", "tool_input": {"file_path": "a.txt"}}, state)
    task_tool = _post_outputs(srv, tmp, payload, state)
    assert task_tool == baseline
    assert baseline[0] == (0, b"", b"") and b"additionalContext" in baseline[1][1]
    assert json.loads(baseline[2][1])["continue"] is False


def test_post_tool_use_sends_the_task_change_once(env):
    srv, events, _, tmp = env
    save(tmp, False)
    for payload in (TASK_UPDATE, PLAN_FIRST, PLAN_ADVANCE, WRAP_UP):
        run_hook("PostToolUse", srv.port, tmp, payload)
    tasks = [m.get("task") for t, _, m in events]
    assert [t for t, _, _ in events] == ["task_update", "tool_done"] * 4
    assert tasks[1::2] == [None] * 4  # 只发一次
    assert tasks[::2] == [
        {"src": "task", "id": "2", "status": "in_progress"},
        {"src": "plan", "items": [{"status": "in_progress", "title": "读取一个文件"},
                                  {"status": "pending", "title": "演示状态切换"},
                                  {"status": "pending", "title": "回答工具名"}]},
        {"src": "plan", "advance": True},
        {"src": "plan", "wrap": True},
    ]
    assert "不应转发" not in json.dumps([m for _, _, m in events], ensure_ascii=False)


@pytest.mark.parametrize("payload", POST_CASES[4:7] + [{**TASK_UPDATE, "tool_name": "Read"}])
def test_bad_task_input_still_sends_a_plain_tool_done(env, payload):
    srv, events, _, tmp = env
    r = run_hook("PostToolUse", srv.port, tmp, payload)
    assert r.returncode == 0 and r.stdout == b""
    assert len(events) == 1 and events[0][0] == "tool_done" and "task" not in events[0][2]


# ------------------------------------------------------------------ hook 里的解析（不起进程）
def test_task_update_parses_the_tables():
    h = load_hook()
    assert h.task_update("TaskUpdate", {"taskId": 7, "status": "completed"}, True) == \
        {"src": "task", "id": "7", "status": "completed"}
    assert h.task_update("TaskUpdate", {"taskId": "1", "status": "done"}, True) is None
    assert h.task_update("TaskUpdate", {"taskId": "x" * 65, "status": "pending"}, True) is None
    assert h.task_update("TaskCreate", {"subject": "x"}, True) is None
    assert h.task_update("mcp__ccd_turn__update_plan", {"done": [1, 0, "2", 3, True], "start": 4}, True) == \
        {"src": "plan", "done": [1, 3], "start": 4}
    assert h.task_update("mcp__ccd_turn__update_plan", {"scope": "continuation"}, True) is None
    assert h.task_update("mcp__ccd_turn__update_plan", "nope", True) is None
    items = [{"content": f"任务 {i}", "status": "pending"} for i in range(60)]
    parsed = h.task_update("mcp__ccd_turn__update_plan", {"items": items}, False)
    assert len(parsed["items"]) == 50 and parsed["more"] == 10 and "title" not in parsed["items"][0]


def test_tables_are_replaceable(monkeypatch):
    h = load_hook()
    monkeypatch.setitem(h.DESKTOP_PLAN_TOOLS, "plan", "mcp__new__plan")
    monkeypatch.setitem(h.DESKTOP_PLAN_KEYS, "title", "text")
    assert h.task_update("mcp__new__plan", {"items": [{"text": "新名字", "status": "pending"}]}, True) == \
        {"src": "plan", "items": [{"status": "pending", "title": "新名字"}]}
    assert h.task_update("mcp__ccd_turn__update_plan", {"advance": True}, True) is None


def test_post_tool_task_never_raises(monkeypatch):
    h = load_hook()
    monkeypatch.setattr(h, "task_update", lambda *a: 1 / 0)
    assert h.post_tool_task(TASK_UPDATE) is None
    assert h.post_tool_task({"tool_name": ["not", "hashable"]}) is None


def test_big_plans_fit_the_server_body_limit():
    h = load_hook()
    items = [{"content": "很长的标题" * 30, "status": "pending"} for _ in range(50)]
    task = h.fit_task(h.task_update("mcp__ccd_turn__update_plan", {"items": items}, True))
    body = {"type": "task_update", "session": "s" * 128, "task": task}
    assert len(json.dumps(body, ensure_ascii=False).encode("utf-8")) < 4096
    assert len(task["items"]) == 50


# ------------------------------------------------------------------ 服务端清理
def test_parse_meta_drops_only_bad_task_fields():
    base = {"type": "task_created", "session": "s1"}
    assert parse_meta({**base, "task_id": "3", "title": " a\u200bb ", "agent_id": "a1", "agent_type": "Explore"}) == \
        {"session": "s1", "task_id": "3", "title": "a b", "agent_id": "a1", "agent_type": "Explore"}
    bad = {**base, "task_id": "x" * 65, "title": "t" * 81, "agent_id": "\x00", "agent_type": "有空格 的"}
    assert parse_meta(bad) == {"session": "s1"}
    assert parse_meta({**base, "task_id": 3, "title": ["x"], "agent_id": 5}) == {"session": "s1"}
    # task 只在 task_update 和 tool_done（旧 hook）上认
    change = {"src": "task", "id": "1", "status": "pending"}
    for kind in ("task_update", "tool_done"):
        assert parse_meta({"type": kind, "session": "s1", "task": change}) == {"session": "s1", "task": change}
    assert "task" not in parse_meta({**base, "task": {"src": "task", "id": "1", "status": "pending"}})


def test_clean_task_cases():
    assert clean_task({"src": "task", "id": "1", "status": "pending", "extra": 1}) == \
        {"src": "task", "id": "1", "status": "pending"}
    assert clean_task({"src": "task", "id": "1", "status": "nope"}) is None
    assert clean_task({"src": "plan", "items": [{"status": "completed", "title": "t\x07x"}], "more": 3}) == \
        {"src": "plan", "items": [{"status": "completed", "title": "t x"}], "more": 3}
    assert clean_task({"src": "plan", "items": [{"status": "pending", "title": "x" * 81}]}) == \
        {"src": "plan", "items": [{"status": "pending"}]}  # 标题不合法只丢标题
    assert clean_task({"src": "plan", "items": [{"status": "pending"}] * 51}) is None
    assert clean_task({"src": "plan", "items": []}) is None
    assert clean_task({"src": "plan", "advance": "yes", "wrap": 1}) is None
    assert clean_task({"src": "plan", "done": [0, 51, True, 2], "start": 50, "wrap": True}) == \
        {"src": "plan", "done": [2], "start": 50, "wrap": True}
    assert clean_task("x") is None and clean_task({"src": "other"}) is None


def test_bad_task_field_does_not_reject_the_event(env):
    import urllib.request
    srv, events, _, tmp = env
    body = json.dumps({"type": "tool_done", "session": "s1", "task": {"src": "plan", "items": "x"},
                       "title": 5, "task_id": {"a": 1}}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{srv.port}/event", data=body,
                                 headers={"Authorization": "Bearer " + srv.token})
    with urllib.request.urlopen(req, timeout=5) as resp:
        assert resp.status == 200
    assert events == [("tool_done", None, {"session": "s1"})]


# ------------------------------------------------------------------ 3.6 S3：在检查点结束的轮次也不丢清单变化
CHANGES = [(TASK_UPDATE, {"src": "task", "id": "2", "status": "in_progress"}),
           (PLAN_ADVANCE, {"src": "plan", "advance": True})]


@pytest.mark.parametrize("payload,change", CHANGES)
def test_change_is_kept_when_the_checkpoint_stops_the_turn(env, payload, change):
    srv, events, _, tmp = env
    srv.hub.request_interrupt(["s1"])
    r = run_hook("PostToolUse", srv.port, tmp, payload)
    assert json.loads(r.stdout)["continue"] is False
    assert [m["task"] for _, _, m in events if "task" in m] == [change]
    kinds = [t for t, _, _ in events]
    assert "tool_done" not in kinds and kinds.index("task_update") < kinds.index("work_stopped")


@pytest.mark.parametrize("payload,change", CHANGES)
def test_change_is_kept_when_the_checkpoint_times_out(env, payload, change):
    srv, events, _, tmp = env
    link_port(srv.port, tmp)
    srv.hub.pause("s1")
    code = ("import sys; sys.path.insert(0, sys.argv.pop(1)); import shion_hook as h; "
            "h.pause_limit = lambda: 0.2; h.main()")
    e = {**os.environ, "SHION_PORT": str(srv.port), "SHION_DATA_DIR": str(tmp)}
    r = subprocess.run([sys.executable, "-c", code, str(HOOK.parent), "PostToolUse"],
                       input=json.dumps(payload).encode(), capture_output=True, env=e, timeout=30)
    assert json.loads(r.stdout)["continue"] is False, r.stderr
    assert [m["task"] for _, _, m in events if "task" in m] == [change]
    kinds = [t for t, _, _ in events]
    assert kinds.index("task_update") < kinds.index("pause_timeout")
