"""连接体检（3.4）：把几处现成的状态汇成一张只读清单。

这里只有纯逻辑：controller 现场采一份 `HealthInputs`（读配置、读注册表、看本进程的服务对象），
`run_checks` 把它变成每行的等级、说明和可选按钮。本模块不读写任何文件、不联网；
按钮只是一个动作名，由 controller 交给现有的连接 / 重连 / 开机自启代码去做。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

OK, INFO, WARN, ERROR = "ok", "info", "warn", "error"
ICONS = {OK: "✅", INFO: "ℹ️", WARN: "⚠️", ERROR: "❌"}

# 按钮动作名 → controller 里的处理（见 PetController._health_action）
ACT_CONNECT = "connect"          # Claude Code 未连接：打开现有的连接说明面板
ACT_RECONNECT = "reconnect"      # stale / error：现有的一键重新连接（合并写入、有备份）
ACT_CHAT_CONNECT = "chat_connect"  # 聊天联动未配置：现有的“连接聊天”流程
ACT_STARTUP_ON = "startup_on"    # 开机自启：开（stale 时也是它，重新写入当前路径）
ACT_STARTUP_OFF = "startup_off"


@dataclass(frozen=True)
class HealthItem:
    key: str
    level: str
    text: str
    action: Optional[str] = None
    action_text: str = ""

    @property
    def icon(self) -> str:
        return ICONS[self.level]


@dataclass
class HealthInputs:
    """一次体检要看的东西。时间都是 Unix 秒；None 表示本次启动以来没有。"""
    now: float
    claude_state: str                   # connected / disconnected / stale / error
    claude_detail: str = ""
    claude_reason: str = ""             # "conflict"：重新连接会被拒绝
    link_enabled: bool = True
    last_cc_event: Optional[float] = None
    chat_configured: bool = False
    last_chat_event: Optional[float] = None
    chatgpt_state: Optional[str] = None  # None = 没有 ChatGPT 模块；其余同 ChatGPTConnection.connection_state()
    chatgpt_listening: Optional[bool] = None
    chatgpt_port: Optional[int] = None
    link_port: int = 47613
    link_status: str = "ok"             # server.start_linked 的返回值
    link_listening: bool = True
    stamina_at: Optional[float] = None
    startup_state: str = "disabled"     # enabled / disabled / stale / error
    startup_error: str = ""


def age_text(ui: Callable[..., str], seconds: float) -> str:
    """沿用 7 天额度的显示规则：不到 5 分钟算“刚刚”，然后分钟 / 小时（48 小时内）/ 天。"""
    minutes = max(0, int(seconds) // 60)
    if minutes < 5:
        return ui("health_age_now")
    if minutes < 60:
        return ui("age_minutes", n=minutes)
    if minutes < 48 * 60:
        return ui("age_hours", n=minutes // 60)
    return ui("age_days", n=minutes // 1440)


def _claude(i: HealthInputs, ui) -> HealthItem:
    state = i.claude_state
    if state == "connected":
        text = ui("health_claude_ok")
        if not i.link_enabled:
            text += ui("health_link_paused")
        return HealthItem("claude", OK, text)
    if state == "stale" and i.claude_reason == "conflict":
        return HealthItem("claude", WARN, ui("health_claude_conflict"))  # 一键办不到，不给按钮
    if state == "stale":
        return HealthItem("claude", WARN, ui("health_claude_stale"), ACT_RECONNECT, ui("connection_reconnect"))
    if state == "disconnected":
        return HealthItem("claude", ERROR, ui("health_claude_off"), ACT_CONNECT, ui("connection_accept"))
    detail = i.claude_detail.strip() or ui("connection_error")
    return HealthItem("claude", ERROR, ui("health_claude_error", error=detail), ACT_RECONNECT,
                      ui("connection_reconnect"))


def _last_event(i: HealthInputs, ui) -> HealthItem:
    if i.last_cc_event is None:
        # 没连好时发话也收不到，别让用户白试
        key = "health_event_never" if i.claude_state == "connected" else "health_event_unconnected"
        return HealthItem("event", INFO, ui(key))
    return HealthItem("event", OK, ui("health_event_ago", age=age_text(ui, i.now - i.last_cc_event)))


def _chat(i: HealthInputs, ui) -> HealthItem:
    if not i.chat_configured:
        return HealthItem("chat", INFO, ui("health_chat_off"), ACT_CHAT_CONNECT, ui("desktop_connect"))
    if i.last_chat_event is None:
        return HealthItem("chat", OK, ui("health_chat_never"))
    return HealthItem("chat", OK, ui("health_chat_ago", age=age_text(ui, i.now - i.last_chat_event)))


def _chatgpt(i: HealthInputs, ui) -> Optional[HealthItem]:
    """只在已安装（或安装记录读不了）时显示；关闭、未安装都不显示。"""
    if i.chatgpt_state == "installed":
        return HealthItem("chatgpt", OK, ui("health_chatgpt_ok"))
    if i.chatgpt_state == "error":
        return HealthItem("chatgpt", WARN, ui("health_chatgpt_error"))
    return None


def _ports(i: HealthInputs, ui) -> HealthItem:
    if i.link_status == "port_busy":
        return HealthItem("ports", ERROR, ui("port_busy", port=i.link_port))
    if i.link_status == "token_failed":
        return HealthItem("ports", ERROR, ui("link_token_failed"))
    if not i.link_listening:
        return HealthItem("ports", ERROR, ui("health_port_down", port=i.link_port))
    ports = [str(i.link_port)]
    if i.chatgpt_state == "installed" and i.chatgpt_port is not None:
        if not i.chatgpt_listening:
            return HealthItem("ports", WARN, ui("health_port_down", port=i.chatgpt_port))
        ports.append(str(i.chatgpt_port))
    return HealthItem("ports", OK, ui("health_ports_ok", ports=" / ".join(ports)))


def _stamina(i: HealthInputs, ui) -> HealthItem:
    if i.stamina_at is None:
        return HealthItem("stamina", INFO, ui("health_stamina_never"))
    return HealthItem("stamina", OK, ui("health_stamina_ago", age=age_text(ui, i.now - i.stamina_at)))


def _startup(i: HealthInputs, ui) -> HealthItem:
    state = i.startup_state
    if state == "enabled":
        return HealthItem("startup", OK, ui("health_startup_on"), ACT_STARTUP_OFF, ui("health_turn_off"))
    if state == "stale":
        return HealthItem("startup", WARN, ui("health_startup_stale"), ACT_STARTUP_ON, ui("health_repair"))
    if state == "error":
        return HealthItem("startup", ERROR, ui("startup_failed", error=i.startup_error or "?"))
    return HealthItem("startup", INFO, ui("health_startup_off"), ACT_STARTUP_ON, ui("health_turn_on"))


def run_checks(i: HealthInputs, ui: Callable[..., str]) -> list[HealthItem]:
    """固定顺序：Claude Code 连接、最近事件、聊天联动、ChatGPT（可选）、端口、体力数据、开机自启。"""
    items = [_claude(i, ui), _last_event(i, ui), _chat(i, ui), _chatgpt(i, ui), _ports(i, ui),
             _stamina(i, ui), _startup(i, ui)]
    return [item for item in items if item is not None]


def problems(items: list[HealthItem]) -> list[HealthItem]:
    """⚠️ / ❌ 的项。ℹ️（从没收到、没配置的可选项、自启关着）不算问题。"""
    return [item for item in items if item.level in (WARN, ERROR)]
