"""3.4 S3 连接体检：各项状态的显示和按钮；只读，没点按钮不写任何配置；首次连接成功后自动体检。"""
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QApplication, QLabel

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


def press(e, button):
    """面板刚重画完的一小段时间按钮不算数（防双击）；等过去再点。"""
    e.mono[0] += 1.0
    button.click()


def settle():
    for _ in range(5):
        QApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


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
    press(e, panel.button(H.ACT_CONNECT))
    assert not panel.isVisible()
    assert not e.ctl.connection.user.exists()  # 只打开了现有的连接说明面板，还没写
    conn = e.ctl._connection_panel
    assert conn.isVisible()
    press(e, conn._connect)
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
    press(e, panel.button(H.ACT_RECONNECT))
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
    press(e, panel.button(H.ACT_STARTUP_ON))
    assert e.ctl.startup.inspect() == "enabled"
    press(e, panel.button(H.ACT_STARTUP_OFF))
    assert e.ctl.startup.inspect() == "disabled"
    assert calls == [True, False]


def test_chat_button_uses_existing_flow(home_env, monkeypatch):
    e = home_env
    calls = []
    monkeypatch.setattr(e.ctl, "manage_desktop_chat", lambda remove=False: calls.append(remove))
    e.ctl.open_health()
    press(e, e.ctl._health_panel.button(H.ACT_CHAT_CONNECT))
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


# ---------------------------------------------------------------- 审查后的修复

def layout_of(panel):
    """每一行文字的几何；同时检查行没有塌、没有互相叠住。"""
    settle()
    rows = [panel.findChild(QLabel, "healthText_" + i.key) for i in panel.items]
    for above, below in zip(rows, rows[1:]):
        assert above.isVisible() and above.height() > 0
        assert below.geometry().top() >= above.geometry().bottom(), (above.text(), below.text())
    for item in panel.items:
        if item.action:
            button = panel.button(item.action)
            assert button.isVisible() and button.height() >= 15, item.action
    assert panel.height() == panel.layout().sizeHint().height()
    return panel.height(), [r.geometry().getRect() for r in rows]


@pytest.mark.parametrize("lang", LANGS)
def test_redraw_while_visible_keeps_the_layout(home_env, lang):
    e = home_env
    e.ctl.set_language(lang)
    e.ctl.open_health()
    panel = e.ctl._health_panel
    first = layout_of(panel)
    for _ in range(3):
        panel.recheck_clicked.emit()
        assert layout_of(panel) == first
    press(e, panel.button(H.ACT_STARTUP_ON))  # 开关按钮点完也重画
    layout_of(panel)
    for other in LANGS:
        e.ctl.set_language(other)
        layout_of(panel)
    e.ctl.open_health()  # 开着时从菜单再打开
    layout_of(panel)


def test_double_click_does_not_toggle_startup_back(home_env):
    e = home_env
    e.ctl.open_health()
    panel = e.ctl._health_panel
    press(e, panel.button(H.ACT_STARTUP_ON))
    panel.button(H.ACT_STARTUP_OFF).click()  # 双击的第二下
    assert e.ctl.startup.inspect() == "enabled"
    press(e, panel.button(H.ACT_STARTUP_OFF))
    assert e.ctl.startup.inspect() == "disabled"


def test_double_click_connect_does_not_confirm_writing(home_env):
    e = home_env
    e.ctl.open_health()
    press(e, e.ctl._health_panel.button(H.ACT_CONNECT))
    confirm = e.ctl._connection_panel._connect
    confirm.click()
    assert not e.ctl.connection.user.exists() and e.ctl._connection_panel.isVisible()
    press(e, confirm)
    assert e.ctl.connection.inspect().state == "connected"


def make_stale(connection):
    settings = json.loads(connection.user.read_text(encoding="utf-8"))
    settings["hooks"].pop("TaskCreated")
    connection.user.write_text(json.dumps(settings), encoding="utf-8")


def make_conflict(connection):
    connection.connect("zh")
    make_stale(connection)
    settings = json.loads(connection.user.read_text(encoding="utf-8"))
    settings["statusLine"] = {"type": "command", "command": "my-own-statusline"}
    connection.user.write_text(json.dumps(settings), encoding="utf-8")


def test_plain_stale_has_no_conflict_reason(home_env):
    c = home_env.ctl.connection
    c.connect("zh")
    make_stale(c)
    assert (c.inspect().state, c.inspect().reason) == ("stale", "")


@pytest.mark.parametrize("lang", LANGS)
def test_conflict_explains_instead_of_promising_one_click(home_env, lang):
    e = home_env
    e.ctl.set_language(lang)
    ui = e.ctl.lines.ui
    c = e.ctl.connection
    make_conflict(c)
    assert (c.inspect().state, c.inspect().reason) == ("stale", "conflict")
    before = c.user.read_bytes()
    e.ctl.greet_startup(False)
    e.advance(60)
    panel = e.ctl._connection_panel
    assert panel.isVisible() and not panel._connect.isVisible()
    assert panel._later.text() == ui("connection_ok")
    assert panel._detail.text().startswith(ui("connection_conflict_explain", path="")[:12])
    panel._later.click()
    e.advance(60)
    assert not panel.isVisible()
    menu = e.ctl.build_menu()
    claude = find_action(find_action(menu, ui("menu_ai")).menu(), ui("menu_claude")).menu()
    assert ui("connection_reconnect") not in [a.text() for a in claude.actions()]
    e.ctl.open_health()
    row = e.ctl._health_panel.items[0]
    assert row.level == H.WARN and row.action is None and row.text == ui("health_claude_conflict")
    assert c.user.read_bytes() == before


def test_conflict_instructions_actually_work(home_env):
    """提示里写的办法：先断开并移除配置，再连接；用户自己的状态栏保留。"""
    e = home_env
    c = e.ctl.connection
    make_conflict(c)
    e.ctl.disconnect()
    assert c.inspect().state == "disconnected"
    assert "my-own-statusline" in c.user.read_text(encoding="utf-8")
    e.ctl.reconnect()
    assert c.inspect().state == "connected"
    e.ctl.disconnect()
    assert json.loads(c.user.read_text(encoding="utf-8"))["statusLine"]["command"] == "my-own-statusline"


@pytest.mark.parametrize("shown", [False, True])
def test_disconnect_cancels_pending_reconnect_prompt(home_env, shown):
    e = home_env
    c = e.ctl.connection
    c.connect("zh")
    make_stale(c)
    e.ctl.greet_startup(False)
    if shown:
        e.advance(60)
        assert e.ctl._connection_panel.isVisible()
    e.ctl.disconnect()
    for _ in range(60):
        e.advance(1)
    panel = e.ctl._connection_panel
    assert panel is None or not panel.isVisible()
    assert not e.ctl._connection_waiting and not e.ctl._connection_reconnect
    assert c.inspect().state == "disconnected"


def test_disconnect_also_ends_pending_onboarding(home_env):
    e = home_env
    e.ctl.connection.connect("zh")
    e.data.connection_prompt = "pending"
    e.ctl.disconnect()
    assert e.data.connection_prompt == "later"


def test_open_health_panel_follows_menu_actions(home_env):
    e = home_env
    e.ctl.open_health()
    panel = e.ctl._health_panel
    row = lambda key: next(i for i in panel.items if i.key == key)
    assert row("claude").level == H.ERROR
    e.ctl.reconnect()
    assert row("claude").level == H.OK
    e.ctl.disconnect()
    assert row("claude").level == H.ERROR
    e.ctl.set_startup(True)
    assert row("startup").level == H.OK


def test_health_and_connection_panels_never_overlap(home_env):
    e = home_env
    c = e.ctl.connection
    c.connect("zh")
    make_stale(c)
    e.ctl.greet_startup(False)  # 重连提示排队中
    e.ctl.open_health()
    for _ in range(60):
        e.advance(1)
    assert e.ctl._connection_panel is None or not e.ctl._connection_panel.isVisible()
    e.ctl._health_panel._close.click()
    for _ in range(5):
        e.advance(1)
    assert e.ctl._connection_panel.isVisible()  # 关掉体检后照常提示
    e.ctl.open_health()  # 提示开着时打开体检：让开
    assert not e.ctl._connection_panel.isVisible()
    e.ctl.open_connection()  # 反过来：菜单打开连接面板时体检让开
    assert e.ctl._connection_panel.isVisible() and not e.ctl._health_panel.isVisible()


# ---------------------------------------------------------------- 3.6 S3：提示被换掉 / 收起后，点她不再打开
def _cover(ctl):
    from shion.speech import Priority
    assert ctl.say_text("别的话", priority=Priority.HIGH, category="claude_done")


OFFER_ENDED = [
    _cover,
    lambda ctl: ctl.set_muted(True),
    lambda ctl: ctl._speech.dismiss(),
    lambda ctl: ctl.set_language("en"),
]
OFFER_ENDED_IDS = ["covered", "muted", "dismissed", "language"]


def _offer_health(e):
    e.ctl._health_notice = 1
    e.mono[0] += 100
    e.ctl._try_health_notice()
    assert e.ctl._health_offer


def test_health_offer_opens_while_it_is_showing(home_env):
    _offer_health(home_env)
    home_env.ctl._on_click()
    assert home_env.ctl._health_panel.isVisible() and not home_env.ctl._health_offer


@pytest.mark.parametrize("end", OFFER_ENDED, ids=OFFER_ENDED_IDS)
def test_health_offer_is_gone_once_its_bubble_is_gone(home_env, end):
    ctl = home_env.ctl
    _offer_health(home_env)
    end(ctl)
    ctl._on_click()  # 不等下一个 tick
    assert ctl._health_panel is None and not ctl._health_offer


@pytest.mark.parametrize("end", OFFER_ENDED + [None], ids=OFFER_ENDED_IDS + ["expired"])
def test_health_offer_is_cleared_by_the_tick(home_env, end):
    ctl = home_env.ctl
    _offer_health(home_env)
    if end is None:
        home_env.mono[0] = ctl._speech.until
    else:
        end(ctl)
    ctl._try_health_notice()
    assert not ctl._health_offer
    ctl._on_click()
    assert ctl._health_panel is None
