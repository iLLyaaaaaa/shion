"""3.4 S1：老安装升级后连接变 stale，启动提示重新连接、菜单一键重新连接；新事件不算工作。"""
import json

import pytest

from tools import hooks_config as hc
from tools.hooks_config import HookConnection
from tests.test_controller import Env, env, find_action, qapp  # noqa: F401  (fixtures)

NEW_EVENTS = ("TaskCreated", "TaskCompleted", "SubagentStart", "SubagentStop")


@pytest.fixture
def connected_env(env, tmp_path):
    root = tmp_path / "source app"
    for name in (".venv/Scripts/python.exe", "hooks/shion_hook.py", "hooks/shion_statusline.py"):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"test")
    env.ctl.connection = HookConnection(tmp_path / "home/.claude/settings.json",
                                        root / ".claude/settings.local.json", root)
    env.data.activity_level = "quiet"
    return env


def has_action(menu, text) -> bool:
    try:
        find_action(menu, text)
        return True
    except AssertionError:
        return False


def make_legacy(connection: HookConnection) -> dict:
    """模拟 3.3 的安装：连接后去掉 3.4 新增的事件。"""
    connection.connect("zh")
    settings = json.loads(connection.user.read_text(encoding="utf-8"))
    for event in NEW_EVENTS:
        settings["hooks"].pop(event)
    connection.user.write_text(json.dumps(settings), encoding="utf-8")
    return settings


def test_events_table_has_the_new_observe_only_events():
    assert all(e in hc.EVENTS for e in NEW_EVENTS)
    installed = hc.merge({}, "C:/py/python.exe", "C:/app/hooks/shion_hook.py", "msg")["hooks"]
    for event in NEW_EVENTS:
        hook = installed[event][0]["hooks"][0]
        assert "matcher" not in installed[event][0]
        assert hook["timeout"] <= 5 and "statusMessage" not in hook
        assert hc._is_shion(hook)


def test_legacy_install_is_stale_and_reconnect_merges_with_backup(connected_env):
    connection = connected_env.ctl.connection
    legacy = make_legacy(connection)
    legacy["model"] = "keep-me"
    connection.user.write_text(json.dumps(legacy), encoding="utf-8")
    assert connection.inspect().state == "stale"
    result = connection.connect("zh")
    assert connection.inspect().state == "connected"
    assert result.backups and all(b.is_file() for b in result.backups)
    after = json.loads(connection.user.read_text(encoding="utf-8"))
    assert after["model"] == "keep-me"
    own = [h for groups in after["hooks"].values() for g in groups for h in g["hooks"] if hc._is_shion(h)]
    assert len(own) == len(hc.EVENTS)  # 不重复


@pytest.mark.parametrize("lang", ["zh", "en", "ja"])
def test_startup_offers_reconnect_when_stale(connected_env, lang):
    e = connected_env
    e.ctl.set_language(lang)
    ui = e.ctl.lines.ui
    make_legacy(e.ctl.connection)
    e.ctl.greet_startup(False)
    e.advance(60)
    panel = e.ctl._connection_panel
    assert panel is not None and panel.isVisible()
    assert panel._connect.text() == ui("connection_reconnect")
    assert panel._detail.text().startswith(ui("connection_reconnect_explain", path="")[:10])
    assert "settings.json" in panel._detail.text()
    assert e.ctl.connection.inspect().state == "stale"  # 没点之前不写
    panel._connect.click()
    assert e.ctl.connection.inspect().state == "connected"
    assert ui("connection_success") in e.said[-1]
    assert e.data.connection_prompt == "skipped"  # 不是首次引导，不改引导记录


def test_later_does_not_ask_again_in_the_same_run(connected_env):
    e = connected_env
    make_legacy(e.ctl.connection)
    e.ctl.greet_startup(False)
    e.advance(60)
    panel = e.ctl._connection_panel
    panel._later.click()
    e.advance(120)
    assert not panel.isVisible()
    assert e.ctl.connection.inspect().state == "stale"


@pytest.mark.parametrize("state", ["connected", "disconnected"])
def test_no_reconnect_prompt_when_not_stale(connected_env, state):
    e = connected_env
    if state == "connected":
        e.ctl.connection.connect("zh")
    e.ctl.greet_startup(False)
    e.advance(60)
    assert e.ctl._connection_panel is None


def test_onboarding_wins_over_reconnect(connected_env):
    e = connected_env
    make_legacy(e.ctl.connection)
    e.data.connection_prompt = "pending"
    e.ctl.greet_startup(False)
    e.advance(60)
    panel = e.ctl._connection_panel
    assert panel.isVisible() and panel._connect.text() == e.ctl.lines.ui("connection_accept")


@pytest.mark.parametrize("lang", ["zh", "en", "ja"])
def test_menu_has_one_click_reconnect_only_when_stale(connected_env, lang):
    e = connected_env
    e.ctl.set_language(lang)
    ui = e.ctl.lines.ui
    assert not has_action(e.ctl.build_menu(), ui("connection_reconnect"))
    make_legacy(e.ctl.connection)
    menu = e.ctl.build_menu()
    find_action(menu, ui("connection_reconnect")).trigger()
    assert e.ctl.connection.inspect().state == "connected"
    assert not has_action(e.ctl.build_menu(), ui("connection_reconnect"))


def test_inspect_error_does_not_break_startup(connected_env, monkeypatch):
    e = connected_env
    monkeypatch.setattr(e.ctl.connection, "inspect", lambda: 1 / 0)
    e.ctl.greet_startup(False)
    e.advance(60)
    assert e.ctl._connection_panel is None


@pytest.mark.parametrize("etype,meta", [
    ("task_created", {"session": "s1", "task_id": "1", "title": "标题"}),
    ("task_done", {"session": "s1", "task_id": "1"}),
    ("subagent_start", {"session": "s1", "agent_id": "a1", "agent_type": "Explore"}),
    ("subagent_stop", {"session": "s1", "agent_id": "a1"}),
])
def test_observe_events_do_not_count_as_work(connected_env, etype, meta, caplog):
    e = connected_env
    caplog.set_level("INFO")
    before = list(e.ctl.activity.recent_lines(e.ctl.lines.ui, False))
    e.ctl.handle_event(etype, None, meta)
    now = e.ctl._now()
    assert not e.ctl.state.is_working(now)
    assert e.ctl.state.working_sessions(now) == []
    assert list(e.ctl.activity.recent_lines(e.ctl.lines.ui, False)) == before
    assert "标题" not in caplog.text


def test_tool_done_with_a_task_behaves_like_before(connected_env):
    e = connected_env
    e.ctl.handle_event("working", json.dumps({"tool": "other", "target": ""}), {"session": "s1", "tool_id": "t1"})
    assert e.ctl.state.is_working(e.ctl._now())
    e.ctl.handle_event("tool_done", None, {"session": "s1", "tool_id": "t1",
                                           "task": {"src": "plan", "advance": True}})
    assert "s1" in e.ctl.state.working_sessions(e.ctl._now())  # 和没带 task 的 tool_done 一样
