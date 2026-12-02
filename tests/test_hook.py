import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from shion.remote import RemoteHub
from shion.loopback import write_token
from shion.server import ShionServer
from tests.link_support import link, link_port

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "shion_hook.py"
PRAISE_LINE = "[诗音] 用户觉得你刚才做得很好。"


@pytest.fixture
def env(tmp_path):
    events, state = [], {"feedback": ""}

    def take():
        text, state["feedback"] = state["feedback"], ""
        return text

    hub = RemoteHub()
    srv = ShionServer(lambda t, d, m=None: events.append((t, d)), take, port=0, hub=hub)
    srv.start()
    link(srv, tmp_path)  # hook 子进程读这里
    link(srv)  # 进程内 hook 读当前 SHION_DATA_DIR
    yield srv, events, state, tmp_path
    hub.resume()
    srv.stop()


def run_hook(name, port, data_dir, stdin=b"{}"):
    link_port(port, data_dir)  # 测试服务端的令牌（目录里已有令牌时不覆盖）
    e = {**os.environ, "SHION_PORT": str(port), "SHION_DATA_DIR": str(data_dir)}
    return subprocess.run(
        [sys.executable, str(HOOK), name], input=stdin, capture_output=True, env=e, timeout=20
    )


@pytest.mark.parametrize(
    "name,etype",
    [("Notification", "notification"), ("PostToolUseFailure", "tool_error")],
)
def test_forward_events(env, name, etype):
    srv, events, _, tmp = env
    r = run_hook(name, srv.port, tmp)
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""
    assert events == [(etype, None)]


def load_hook():
    import importlib.util

    spec = importlib.util.spec_from_file_location("shion_hook_mod", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_describe_tool():
    h = load_hook()
    assert h.describe_tool("Read", {"file_path": r"D:\a b\state.py"}) == {"tool": "read", "target": "state.py"}
    assert h.describe_tool("Edit", {"file_path": "src/x/bubble.py", "old_string": "秘密"}) == {"tool": "edit", "target": "bubble.py"}
    assert h.describe_tool("Write", {"file_path": "a.txt", "content": "秘密"})["target"] == "a.txt"
    assert h.describe_tool("Bash", {"command": "rm -rf secret"}) == {"tool": "bash", "target": ""}
    assert h.describe_tool("Grep", {"pattern": "x" * 50})["target"] == "x" * 19 + "…"
    assert h.describe_tool("WebFetch", {"url": "https://x.com/a?token=1"}) == {"tool": "web", "target": "x.com"}
    assert h.describe_tool("Agent", {"description": "查日志"}) == {"tool": "agent", "target": "查日志"}
    assert h.describe_tool("Weird", None) == {"tool": "other", "target": ""}
    assert h.describe_tool("Read", "not a dict") == {"tool": "read", "target": ""}


def test_pretooluse_sends_json_detail(env):
    srv, events, _, tmp = env
    payload = json.dumps({"tool_name": "Read", "tool_input": {"file_path": "C:/p/state.py"}}).encode()
    r = run_hook("PreToolUse", srv.port, tmp, stdin=payload)
    assert r.returncode == 0 and r.stdout == b""
    assert events[0][0] == "working"
    assert json.loads(events[0][1]) == {"tool": "read", "target": "state.py"}


def test_pretooluse_bad_stdin_still_sends_working(env):
    srv, events, _, tmp = env
    run_hook("PreToolUse", srv.port, tmp, stdin=b"not json")
    assert events[0][0] == "working" and json.loads(events[0][1])["tool"] == "other"


def test_stop_sends_only_status_even_with_reply_and_transcript(env):
    srv, events, _, tmp = env
    payload = json.dumps({"last_assistant_message": "私密回复。不要转发", "transcript_path": "private.jsonl"}, ensure_ascii=False).encode("utf-8")
    r = run_hook("Stop", srv.port, tmp, stdin=payload)
    assert r.returncode == 0 and r.stdout == r.stderr == b""
    assert events == [("stop", None)]
    events.clear()
    run_hook("Stop", srv.port, tmp, stdin=b"{}")
    assert events == [("stop", None)]


def test_stop_wire_payload_has_no_detail(monkeypatch):
    h = load_hook()
    calls = []
    monkeypatch.setattr(h.sys, "argv", [str(HOOK), "Stop"])
    monkeypatch.setattr(h, "read_input", lambda: {"last_assistant_message": "私密回复"})
    monkeypatch.setattr(h, "shion_running", lambda: None)  # 不依赖本机有没有诗音在运行
    monkeypatch.setattr(h, "request", lambda path, payload=None: calls.append((path, payload)))
    h.main()
    assert calls == [("/event", {"type": "stop"})]


def test_tool_error_sends_tool_name_but_not_interrupts(env):
    srv, events, _, tmp = env
    run_hook("PostToolUseFailure", srv.port, tmp, stdin=json.dumps({"tool_name": "Bash", "error": "Exit code 1"}).encode())
    run_hook("PostToolUseFailure", srv.port, tmp, stdin=json.dumps({"tool_name": "Bash", "is_interrupt": True}).encode())
    assert events == [("tool_error", "Bash"), ("tool_done", None)]  # Esc 中断：只说工具结束，不算出错


def test_session_start_forwards_and_prints_nothing(env):
    srv, events, state, tmp = env
    state["feedback"] = PRAISE_LINE
    r = run_hook("SessionStart", srv.port, tmp)
    assert r.returncode == 0 and r.stdout == b""
    assert events == [("session_start", None)]
    assert state["feedback"] == PRAISE_LINE  # 只有 UserPromptSubmit / PostToolUse 才取反馈


def test_unknown_event_sends_nothing(env):
    srv, events, _, tmp = env
    r = run_hook("Bogus", srv.port, tmp)
    assert r.returncode == 0 and events == []
    assert run_hook("", srv.port, tmp).returncode == 0


def test_prompt_injects_feedback_utf8(env):
    srv, events, state, tmp = env
    state["feedback"] = PRAISE_LINE
    r = run_hook("UserPromptSubmit", srv.port, tmp)
    assert r.returncode == 0
    assert r.stdout.decode("utf-8").strip() == PRAISE_LINE
    assert events == [("prompt", None)]
    assert state["feedback"] == ""  # 已取走
    assert run_hook("UserPromptSubmit", srv.port, tmp).stdout == b""


def test_prompt_with_corrupt_save_still_injects(env):
    srv, _, state, tmp = env
    (tmp / "state.json").write_text("{坏的", encoding="utf-8")
    state["feedback"] = PRAISE_LINE
    assert run_hook("UserPromptSubmit", srv.port, tmp).stdout.decode("utf-8").strip() == PRAISE_LINE


def test_post_tool_use_delivers_feedback_as_additional_context(env):
    srv, events, state, tmp = env
    state["feedback"] = "[诗音] 用户认为刚才的改动有问题：不对。请重新检查。"
    r = run_hook("PostToolUse", srv.port, tmp)
    assert r.returncode == 0 and r.stderr == b""
    out = json.loads(r.stdout.decode("utf-8"))
    assert out == {"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": "[诗音] 用户认为刚才的改动有问题：不对。请重新检查。",
    }}
    assert events == [("tool_done", None)] and state["feedback"] == ""
    assert run_hook("PostToolUse", srv.port, tmp).stdout == b""  # 没有反馈就什么都不输出


def test_feedback_hooks_are_silent_when_shion_is_not_running(tmp_path):
    write_token(tmp_path, "a" * 64)  # 有令牌也连不上：走连接失败分支
    for name in ("PostToolUse", "UserPromptSubmit"):
        r = run_hook(name, 1, tmp_path)  # 端口 1：连不上
        assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""


# ---------------------------------------------------------------- 暂停 / 继续
def test_pre_tool_use_passes_straight_through_when_not_paused(env):
    srv, events, _, tmp = env
    r = run_hook("PreToolUse", srv.port, tmp, stdin=json.dumps({"tool_name": "Read"}).encode())
    assert r.returncode == 0 and r.stdout == b""
    assert events and events[0][0] == "working"


def test_pre_tool_use_passes_when_shion_is_not_running(tmp_path):
    write_token(tmp_path, "a" * 64)
    t0 = time.monotonic()
    r = run_hook("PreToolUse", 1, tmp_path)
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""
    assert time.monotonic() - t0 < 10


def test_pre_tool_use_waits_while_paused_and_continues_on_resume(env):
    srv, events, _, tmp = env
    srv.hub.pause()
    threading.Timer(1.0, srv.hub.resume).start()
    t0 = time.monotonic()
    r = run_hook("PreToolUse", srv.port, tmp, stdin=json.dumps({"tool_name": "Read"}).encode())
    assert time.monotonic() - t0 >= 0.9  # 真的被挡住了
    assert r.returncode == 0 and r.stdout == b""  # 放行：没有 deny
    assert events and events[0][0] == "working"


def test_prompt_event_releases_pause_from_the_server_thread(env):
    srv, events, _, tmp = env
    srv.hub.pause()
    proc = subprocess.Popen(
        [sys.executable, str(HOOK), "PreToolUse"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        env={**os.environ, "SHION_PORT": str(srv.port), "SHION_DATA_DIR": str(tmp)},
    )
    proc.stdin.write(b"{}")
    proc.stdin.close()
    time.sleep(1.0)
    assert proc.poll() is None  # 还在等
    run_hook("UserPromptSubmit", srv.port, tmp)
    assert proc.wait(timeout=10) == 0 and proc.stdout.read() == b""
    assert srv.hub.is_paused is False


def test_pause_gate_times_out_as_end_and_reports_it(env, monkeypatch):
    srv, events, _, tmp = env
    monkeypatch.setenv("SHION_PORT", str(srv.port))
    monkeypatch.setenv("SHION_DATA_DIR", str(tmp))  # 不读真实存档的语言
    h = load_hook()
    srv.hub.pause()
    assert h.pause_gate(0.5, poll=0.2) == ("timeout", "用户很久没有回应，这一轮先结束，请等待用户指示")
    assert ("pause_timeout", None) in events


def test_pre_tool_use_ends_turn_after_pause_timeout(env):
    srv, events, _, tmp = env
    srv.hub.pause()
    code = (
        "import sys, importlib.util;"
        f"spec = importlib.util.spec_from_file_location('h', {str(HOOK)!r});"
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m);"
        "m.pause_limit = lambda: 1; sys.argv = ['x', 'PreToolUse']; m.main()"
    )
    r = subprocess.run(
        [sys.executable, "-c", code], input=b"{}", capture_output=True, timeout=20,
        env={**os.environ, "SHION_PORT": str(srv.port), "SHION_DATA_DIR": str(tmp)},
    )
    out = json.loads(r.stdout.decode("utf-8"))
    assert out == {"continue": False, "stopReason": "用户很久没有回应，这一轮先结束，请等待用户指示", "hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": "用户很久没有回应，这一轮先结束，请等待用户指示",
    }}
    assert ("pause_timeout", None) in events
    assert not any(t == "working" for t, _ in events)  # 被拒绝的这次不算开工


def test_pause_gate_bad_server_response_means_no_pause(monkeypatch):
    h = load_hook()
    for bad in (None, [], {"paused": "yes"}, {"paused": 1}, {}, {"stop": "yes"}, {"stop": 1}):
        monkeypatch.setattr(h, "request", lambda *a, _bad=bad, **k: _bad)
        assert h.pause_gate(5, poll=0.1) is None


@pytest.mark.parametrize("event", ["PreToolUse", "PostToolUse"])
def test_checkpoints_send_transcript_only_on_first_wait(event, env, monkeypatch):
    from hooks import shion_hook as h

    srv, _, _, directory = env
    calls = []
    original = srv._httpd.budget_meter.observe

    def observe(session, path):
        calls.append((session, path))
        srv.hub.resume(session)
        return original(session, path)

    monkeypatch.setattr(srv._httpd.budget_meter, "observe", observe)
    srv.hub.pause("session")
    path = str(directory / "session.jsonl")
    result = run_hook(event, srv.port, directory, json.dumps({
        "session_id": "session", "transcript_path": path,
    }).encode())
    assert result.returncode == 0 and result.stdout == b""
    assert calls == [("session", path)]


def test_pause_gate_omits_transcript_on_long_poll(monkeypatch):
    from hooks import shion_hook as h

    calls = []

    def request(route, body, **kwargs):
        calls.append((route, body))
        return {"paused": len(calls) == 1}

    monkeypatch.setattr(h, "request", request)
    assert h.pause_gate(5, poll=0.1, session="session", transcript_path="session.jsonl") is None
    assert calls == [
        ("/pause/wait", {"wait": 0, "session": "session", "transcript_path": "session.jsonl"}),
        ("/pause/wait", {"wait": 0.1, "session": "session"}),
    ]


def test_pause_limit_comes_from_save_and_is_clamped(tmp_path, monkeypatch):
    monkeypatch.setenv("SHION_DATA_DIR", str(tmp_path))
    h = load_hook()
    assert h.pause_limit() == 1800
    for value, expected in ((600, 600), (5, 60), (99999, 1880), ("x", 1800), (True, 1800)):
        (tmp_path / "state.json").write_text(json.dumps({"remote": {"pause_timeout": value}}), encoding="utf-8")
        assert h.pause_limit() == expected


def test_launch_sets_source_only_on_child_environment(monkeypatch):
    h = load_hook()
    calls = []
    before = os.environ.get("SHION_LAUNCHED_BY_HOOK")
    from shion import launcher
    monkeypatch.setattr(launcher, "_popen", lambda *args, **kwargs: calls.append((args, kwargs)))
    h.launch_shion()
    assert len(calls) == 1
    assert calls[0][1]["env"]["SHION_LAUNCHED_BY_HOOK"] == "1"
    assert os.environ.get("SHION_LAUNCHED_BY_HOOK") == before


def test_server_down_is_silent_and_fast(tmp_path):
    write_token(tmp_path, "a" * 64)
    for name in ("PreToolUse", "Stop", "Notification", "UserPromptSubmit"):
        t0 = time.monotonic()
        r = run_hook(name, 1, tmp_path)  # 端口 1：连不上
        assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""
        assert time.monotonic() - t0 < 3


def test_large_stdin_is_drained(env):
    srv, events, _, tmp = env
    big = json.dumps({"x": "a" * 2_000_000}).encode()
    r = run_hook("Stop", srv.port, tmp, stdin=big)
    assert r.returncode == 0 and events == [("stop", None)]


def test_session_start_running_server_does_not_launch(env, monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("shion_hook", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("SHION_PORT", str(env[0].port))
    launched = []
    monkeypatch.setattr(mod, "launch_shion", lambda: launched.append(1))
    mod.ensure_running()
    assert launched == []


def test_session_start_launches_when_down(monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("shion_hook", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("SHION_PORT", "1")
    write_token(Path(os.environ["SHION_DATA_DIR"]), "a" * 64)  # 探测要真的去连
    launched = []
    monkeypatch.setattr(mod, "launch_shion", lambda: launched.append(1))
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    t = iter(range(0, 1000, 2))
    monkeypatch.setattr(mod.time, "monotonic", lambda: next(t))
    mod.ensure_running()
    assert launched == [1]


def test_hanging_server_returns_quickly(tmp_path):
    import socket

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(5)  # 接受连接但永远不回包
    write_token(tmp_path, "a" * 64)
    try:
        t0 = time.monotonic()
        r = run_hook("Stop", s.getsockname()[1], tmp_path)
        assert r.returncode == 0 and r.stdout == b""
        assert time.monotonic() - t0 < 5
    finally:
        s.close()


def test_describe_tool_caps_target_length():
    h = load_hook()
    assert len(h.describe_tool("Read", {"file_path": "a/" + "x" * 500})["target"]) == 60


@pytest.mark.parametrize("kind", ["idle_prompt", "permission_prompt"])
def test_notification_forwards_its_type(env, kind):
    srv, events, _, tmp = env
    r = run_hook("Notification", srv.port, tmp,
                 json.dumps({"notification_type": kind, "message": "私密内容不转发"}).encode())
    assert r.returncode == 0 and r.stdout == b""
    assert events == [("notification", kind)]


# ---------------------------------------------------------------- 403：令牌换了才重读重试
def test_request_rereads_a_changed_token_after_403_and_retries_once(env, monkeypatch):
    srv, events, _, tmp = env
    monkeypatch.setenv("SHION_PORT", str(srv.port))
    monkeypatch.setenv("SHION_DATA_DIR", str(tmp))
    h = load_hook()
    write_token(tmp, "e" * 64)  # 相当于上一个诗音的令牌（进程活着，格式也对）
    assert h.link_token() == "e" * 64
    write_token(tmp, srv.token)  # 诗音重启换了令牌
    assert h.request("/event", {"type": "working"}) == {"ok": True}
    assert h.link_token() == srv.token
    assert events == [("working", None)]


def test_request_does_not_retry_when_the_token_did_not_change(monkeypatch, tmp_path):
    import urllib.error
    monkeypatch.setenv("SHION_DATA_DIR", str(tmp_path))
    write_token(tmp_path, "e" * 64)
    h = load_hook()
    attempts = []

    class Opener:
        def open(self, req, timeout=None):
            attempts.append(req.get_header("Authorization"))
            raise urllib.error.HTTPError(req.full_url, 403, "forbidden", {}, None)

    monkeypatch.setattr(h.urllib.request, "build_opener", lambda *a: Opener())
    assert h.request("/event", {}) is None
    assert attempts == ["Bearer " + "e" * 64]
    assert h._down is False  # 403 是服务端答了，不算连接失败


@pytest.mark.parametrize("name, data, expected", [
    ("PostToolUseFailure", {"tool_name": "Bash", "is_interrupt": True}, {"type": "tool_done", "interrupted": True}),
    ("PostToolUseFailure", {"tool_name": "Bash", "is_interrupt": False}, {"type": "tool_error", "detail": "Bash"}),
    ("PreToolUse", {"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "私密问题"}]}},
     {"type": "working", "waits_user": True, "detail": '{"tool": "other", "target": ""}'}),
    ("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "x"}},
     {"type": "working", "detail": '{"tool": "bash", "target": ""}'}),
])
def test_work_motion_flags_add_only_a_boolean(monkeypatch, name, data, expected):
    """中断 / 提问只多发一个布尔标记，不带工具名和问题内容。"""
    h = load_hook()
    calls = []
    monkeypatch.setattr(h.sys, "argv", [str(HOOK), name])
    monkeypatch.setattr(h, "read_input", lambda: data)
    monkeypatch.setattr(h, "shion_running", lambda: None)
    monkeypatch.setattr(h, "find_cc_process", lambda: None)
    monkeypatch.setattr(h, "settle_permission", lambda data: None)
    monkeypatch.setattr(h, "ensure_running", lambda: None)
    monkeypatch.setattr(h, "pause_gate", lambda *a, **k: None)
    monkeypatch.setattr(h, "request", lambda path, payload=None, **k: calls.append((path, payload)))
    h.main()
    assert calls == [("/event", expected)]


@pytest.mark.parametrize("value, kept", [(True, True), (False, False), (1, False), ("true", False), (None, False)])
def test_server_only_accepts_boolean_true_flags(value, kept):
    from shion.server import parse_meta
    meta = parse_meta({"session": "s", "interrupted": value, "waits_user": value})
    assert meta == ({"session": "s", "interrupted": True, "waits_user": True} if kept else {"session": "s"})


@pytest.mark.parametrize("remote", [[1], "x", 5, True])
@pytest.mark.parametrize("name", ["PreToolUse", "PostToolUse", "PermissionRequest"])
def test_bad_remote_settings_in_the_save_never_fail_the_hook(tmp_path, name, remote):
    (tmp_path / "state.json").write_text(json.dumps({"remote": remote}), encoding="utf-8")
    r = run_hook(name, 1, tmp_path)
    assert (r.returncode, r.stdout, r.stderr) == (0, b"", b"")


def test_run_hook_always_returns_zero(monkeypatch, capsys):
    h = load_hook()
    monkeypatch.setattr(h, "_run_hook", lambda argv: (_ for _ in ()).throw(SystemExit(2)))
    assert h.run_hook(["Stop"]) == 0
    assert capsys.readouterr().err.startswith("Shion hook skipped: SystemExit")


def test_packaged_dispatch_always_returns_zero(monkeypatch, capsys):
    """打包版 Shion.exe --hook 的入口（shion.__main__.main）。"""
    import hooks.shion_hook
    from shion.__main__ import main
    monkeypatch.setattr(hooks.shion_hook, "run_hook", lambda argv: (_ for _ in ()).throw(SystemExit(2)))
    assert main(["--hook", "TaskCreated"]) == 0
    assert capsys.readouterr().err.startswith("Shion hook skipped: SystemExit")
