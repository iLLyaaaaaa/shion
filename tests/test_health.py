"""3.4 S3 连接体检：各项状态的显示和按钮；只读，没点按钮不写任何配置；首次连接成功后自动体检。"""
import json
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from shion import health as H
from shion.health import HealthInputs, age_text, problems, run_checks
from shion.lines import Lines
from shion.startup import Startup
from tools.hooks_config import HookConnection
from tests.test_controller import Env, env, find_action, qapp  # noqa: F401  (fixtures)

NOW = 2_000_000_000.0
LANGS = ("zh", "en", "ja")


def ui_for(lang="zh"):
    return Lines(lang).ui


def items(**kw):
    base = dict(now=NOW, claude_state="connected")
    base.update(kw)
    return {i.key: i for i in run_checks(HealthInputs(**base), ui_for())}


# ---------------------------------------------------------------- 纯逻辑

@pytest.mark.parametrize("state,level,action", [
    ("connected", H.OK, None),
    ("stale", H.WARN, H.ACT_RECONNECT),
    ("disconnected", H.ERROR, H.ACT_CONNECT),
    ("error", H.ERROR, H.ACT_RECONNECT),
])
def test_claude_connection_row(state, level, action):
    row = items(claude_state=state, claude_detail="bad json")["claude"]
    assert (row.level, row.action) == (level, action)
    if state == "error":
        assert "bad json" in row.text


def test_claude_link_paused_is_still_ok_with_note():
    ui = ui_for()
    row = items(link_enabled=False)["claude"]
    assert row.level == H.OK and ui("health_link_paused") in row.text


def test_last_event_never_is_info_with_hint_and_age_when_seen():
    ui = ui_for()
    never = items()["event"]
    assert never.level == H.INFO and never.action is None and never.text == ui("health_event_never")
    seen = items(last_cc_event=NOW - 600)["event"]
    assert seen.level == H.OK and ui("age_minutes", n=10) in seen.text


@pytest.mark.parametrize("state", ["stale", "disconnected", "error"])
@pytest.mark.parametrize("lang", LANGS)
def test_last_event_says_connect_first_when_not_connected(state, lang):
    ui = ui_for(lang)
    def row(**kw):
        return next(r for r in run_checks(HealthInputs(now=NOW, claude_state=state, **kw), ui) if r.key == "event")
    never = row()
    assert never.level == H.INFO and never.action is None
    assert never.text == ui("health_event_unconnected") != ui("health_event_never")
    # 本次启动里收到过（之后才断开）：照常显示多久以前
    assert ui("age_minutes", n=10) in row(last_cc_event=NOW - 600).text


@pytest.mark.parametrize("seconds,key,n", [(0, "health_age_now", None), (299, "health_age_now", None),
                                           (300, "age_minutes", 5), (3600, "age_hours", 1),
                                           (47 * 3600, "age_hours", 47), (48 * 3600, "age_days", 2)])
def test_age_text_follows_seven_day_rules(seconds, key, n):
    ui = ui_for()
    assert age_text(ui, seconds) == (ui(key) if n is None else ui(key, n=n))


def test_chat_rows():
    assert (items()["chat"].level, items()["chat"].action) == (H.INFO, H.ACT_CHAT_CONNECT)
    configured = items(chat_configured=True)["chat"]
    assert configured.level == H.OK and configured.action is None
    called = items(chat_configured=True, last_chat_event=NOW - 7200)["chat"]
    assert ui_for()("age_hours", n=2) in called.text


@pytest.mark.parametrize("state,shown,level", [(None, False, None), ("off", False, None),
                                                ("not_installed", False, None), ("installed", True, H.OK),
                                                ("error", True, H.WARN)])
def test_chatgpt_row_only_when_installed(state, shown, level):
    rows = items(chatgpt_state=state)
    assert ("chatgpt" in rows) == shown
    if shown:
        assert rows["chatgpt"].level == level and rows["chatgpt"].action is None


def test_port_rows():
    ui = ui_for()
    ok = items(chatgpt_state="installed", chatgpt_port=47614, chatgpt_listening=True)["ports"]
    assert ok.level == H.OK and "47613" in ok.text and "47614" in ok.text
    assert "47614" not in items()["ports"].text  # 没装 ChatGPT 只看 47613
    assert items(link_status="port_busy")["ports"].text == ui("port_busy", port=47613)
    assert items(link_status="port_busy")["ports"].level == H.ERROR
    assert items(link_status="token_failed")["ports"].level == H.ERROR
    assert items(link_listening=False)["ports"].level == H.ERROR
    down = items(chatgpt_state="installed", chatgpt_port=47614, chatgpt_listening=False)["ports"]
    assert down.level == H.WARN and "47614" in down.text
    for row in (ok, down):
        assert row.action is None


def test_stamina_rows():
    assert items()["stamina"].level == H.INFO
    row = items(stamina_at=NOW - 120)["stamina"]
    assert row.level == H.OK and ui_for()("health_age_now") in row.text


@pytest.mark.parametrize("state,level,action", [("enabled", H.OK, H.ACT_STARTUP_OFF),
                                                ("disabled", H.INFO, H.ACT_STARTUP_ON),
                                                ("stale", H.WARN, H.ACT_STARTUP_ON),
                                                ("error", H.ERROR, None)])
def test_startup_row(state, level, action):
    row = items(startup_state=state, startup_error="denied")["startup"]
    assert (row.level, row.action) == (level, action)


def test_order_and_problems_skip_info():
    rows = run_checks(HealthInputs(now=NOW, claude_state="connected", chatgpt_state="installed"), ui_for())
    assert [r.key for r in rows] == ["claude", "event", "chat", "chatgpt", "ports", "stamina", "startup"]
    assert problems(rows) == []  # 刚连上：没收到消息、聊天未配置、自启关着都不算问题
    bad = run_checks(HealthInputs(now=NOW, claude_state="stale", startup_state="stale"), ui_for())
    assert [r.key for r in problems(bad)] == ["claude", "startup"]


@pytest.mark.parametrize("lang", LANGS)
def test_every_state_renders_in_every_language(lang):
    ui = ui_for(lang)
    variants = [dict(claude_state=s) for s in ("connected", "stale", "disconnected", "error")]
    variants += [dict(claude_state="connected", link_status=s) for s in ("port_busy", "token_failed")]
    variants += [dict(claude_state="connected", startup_state=s, chatgpt_state=c, chat_configured=True,
                      last_chat_event=NOW, last_cc_event=NOW, stamina_at=NOW, link_enabled=False)
                 for s, c in (("enabled", "installed"), ("stale", "error"), ("error", None))]
    for kw in variants:
        for row in run_checks(HealthInputs(now=NOW, **kw), ui):
            assert row.text and "{" not in row.text and "health_" not in row.text
            assert not row.action or row.action_text


# ---------------------------------------------------------------- 控制器与面板

@pytest.fixture
def home_env(env, tmp_path):
    root = tmp_path / "source app"
    for name in (".venv/Scripts/python.exe", ".venv/Scripts/pythonw.exe", "shion/__main__.py",
                 "hooks/shion_hook.py", "hooks/shion_statusline.py"):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"test")
    env.ctl.connection = HookConnection(tmp_path / "home/.claude/settings.json",
                                        root / ".claude/settings.local.json", root)
    env.data.activity_level = "quiet"
    env.home = tmp_path / "home"
    env.ctl.startup = Startup(root=root)  # 注册表是 conftest 的假表；路径指向临时目录（worktree 没有 .venv）
    return env


def snapshot_files(*dirs):
    out = {}
    for d in dirs:
        if d.exists():
            for p in sorted(Path(d).rglob("*")):
                if p.is_file() and p.name != "state.json":  # 诗音自己的存档照常定时写，不算配置
                    out[str(p)] = p.read_bytes()
    return out


def test_open_and_recheck_write_nothing(home_env, monkeypatch):
    e = home_env
    e.ctl.connection.connect("zh")
    writes = []
    monkeypatch.setattr(e.ctl.startup.registry, "SetValueEx", lambda *a: writes.append(a))
    monkeypatch.setattr(e.ctl.startup.registry, "DeleteValue", lambda *a: writes.append(a))
    before = snapshot_files(e.home, e.ctl.connection.root, e.path.parent)
    e.ctl.open_health()
    panel = e.ctl._health_panel
    panel.recheck_clicked.emit()
    e.ctl.refresh_health()
    e.advance(5)
    assert snapshot_files(e.home, e.ctl.connection.root, e.path.parent) == before
    assert writes == []
    assert panel.isVisible()
    assert panel.windowFlags() & Qt.WindowDoesNotAcceptFocus
    assert panel.testAttribute(Qt.WA_ShowWithoutActivating)
    e.ctl.quit()


def test_menu_entry_opens_panel_in_each_language(home_env):
    e = home_env
    for lang in LANGS:
        e.ctl.set_language(lang)
        menu = e.ctl.build_menu()
        find_action(menu, e.ctl.lines.ui("health_menu")).trigger()
        panel = e.ctl._health_panel
        assert panel.isVisible() and panel._title.text() == e.ctl.lines.ui("health_title")
        assert [i.key for i in panel.items][0] == "claude"
        panel._close.click()
        assert not panel.isVisible()


def test_disconnected_connect_button_goes_through_connection_panel(home_env):
    e = home_env
    e.ctl.open_health()
    panel = e.ctl._health_panel
    assert panel.items[0].level == H.ERROR
    panel.button(H.ACT_CONNECT).click()
    assert not panel.isVisible()
    assert not e.ctl.connection.user.exists()  # 只打开了现有的连接说明面板，还没写
    conn = e.ctl._connection_panel
    assert conn.isVisible()
    conn._connect.click()
    assert e.ctl.connection.inspect().state == "connected"
    assert panel.isVisible() and panel.items[0].level == H.OK  # 回到体检面板并已重新检查


def test_stale_reconnect_button_uses_existing_reconnect(home_env, monkeypatch):
    e = home_env
    connection = e.ctl.connection
    connection.connect("zh")
    settings = json.loads(connection.user.read_text(encoding="utf-8"))
    settings["hooks"].pop("TaskCreated")
    connection.user.write_text(json.dumps(settings), encoding="utf-8")
    calls = []
    original = e.ctl.reconnect
    monkeypatch.setattr(e.ctl, "reconnect", lambda: (calls.append(1), original()))
    e.ctl.open_health()
    panel = e.ctl._health_panel
    assert panel.items[0].level == H.WARN
    panel.button(H.ACT_RECONNECT).click()
    assert calls == [1]
    assert connection.inspect().state == "connected"
    assert panel.isVisible() and panel.items[0].level == H.OK


def test_startup_buttons_use_set_startup(home_env, monkeypatch):
    e = home_env
    calls = []
    original = e.ctl.set_startup
    monkeypatch.setattr(e.ctl, "set_startup", lambda enabled: (calls.append(enabled), original(enabled)))
    e.ctl.open_health()
    panel = e.ctl._health_panel
    panel.button(H.ACT_STARTUP_ON).click()
    assert e.ctl.startup.inspect() == "enabled"
    panel.button(H.ACT_STARTUP_OFF).click()
    assert e.ctl.startup.inspect() == "disabled"
    assert calls == [True, False]


def test_chat_button_uses_existing_flow(home_env, monkeypatch):
    e = home_env
    calls = []
    monkeypatch.setattr(e.ctl, "manage_desktop_chat", lambda remove=False: calls.append(remove))
    e.ctl.open_health()
    e.ctl._health_panel.button(H.ACT_CHAT_CONNECT).click()
    assert calls == [False]
    assert e.ctl._health_panel.isVisible()


def test_event_times_are_recorded(home_env):
    e = home_env
    assert e.ctl.health_inputs().last_cc_event is None
    e.ctl.handle_event("prompt", meta={"session": "s1"})
    assert e.ctl.health_inputs().last_cc_event == e.now.timestamp()
    e.ctl.handle_event("chat_event", meta={"event": "online", "client": "c1"})
    assert e.ctl.health_inputs().last_chat_event == e.now.timestamp()


def test_link_server_state_is_read_not_probed(home_env):
    e = home_env
    e.ctl.link_status, e.ctl.link_port = "port_busy", 47613
    row = next(i for i in e.ctl.health_items() if i.key == "ports")
    assert row.level == H.ERROR


def test_first_successful_connect_auto_check_silent_when_all_ok(home_env):
    e = home_env
    e.ctl.open_connection()
    e.ctl._connection_panel._connect.click()
    assert e.ctl._health_auto_done
    e.said.clear()
    e.advance(30)
    assert not any(e.ctl.lines.ui("health_notice", count=1)[:4] in s for s in map(str, e.said))
    assert e.ctl._health_panel is None


def test_first_successful_connect_with_problem_speaks_and_click_opens(home_env):
    e = home_env
    e.ctl.link_status = "port_busy"
    e.ctl.open_connection()
    e.ctl._connection_panel._connect.click()
    e.said.clear()
    notice = e.ctl.lines.ui("health_notice", count=1)
    for _ in range(30):
        e.advance(0.5)
        if any(notice in str(s) for s in e.said):
            break
    assert any(notice in str(s) for s in e.said)
    assert e.ctl._health_offer
    e.ctl._on_click()
    assert e.ctl._health_panel is not None and e.ctl._health_panel.isVisible()
    # 只在本次启动第一次连接成功后自动跑
    e.ctl._health_panel._close.click()
    e.ctl.reconnect()
    e.said.clear()
    for _ in range(20):
        e.advance(1)
    assert not any(notice in str(s) for s in e.said)
