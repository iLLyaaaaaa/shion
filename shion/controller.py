"""控制器：把窗口的手势信号接到状态机，再把状态机的结果同步回窗口。

窗口只管“看到什么”，状态机只管“发生了什么”，这里是中间人。
"""
from __future__ import annotations

import json
import logging
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QProcess, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QActionGroup, QGuiApplication
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QSystemTrayIcon

from shion import __version__
from shion.windowing import position_dialog, raise_without_activation, set_topmost
from shion.foreground import ForegroundFollower

from shion.chat_config import ChatConnection, CONFIG_NAME, candidates
from shion.chat_activity import ChatActivity
from shion.activity import ActivityLog, describe, make_entry, parse_working
from shion.bubble import BubbleWindow
from shion.behavior import IDLE_EXPRESSIONS, IDLE_EXPRESSION_WEIGHTS, IdleBehavior, NEGLECT_DESK_CHANCE
from shion.effects import HeartOverlay, CrumbOverlay
from shion.dialogue import DialoguePanel
from shion.menu_content import MenuContent, localized
from shion.lines import Lines
from shion import interrupt
from shion.panel import ARM_DELAY, ConnectionPanel, InputPanel, PermissionPanel
from shion.permission_text import permission_summary
from shion.startup import Startup
from tools.hooks_config import HookConnection
from shion.budget_policy import DAILY_BUDGET_TIERS, BudgetPolicy, budget_number
from shion.budget_ui import BudgetInput, add_budget_choices
from shion.remote import RemoteHub
from shion.sessions import LABEL_W, SessionNames
from shion.runtime import console_send_command, hook_process_images
from shion.pet_window import PetWindow
from shion.speech import PatSession, Priority, SpeechGate, speech_kind
from shion.state import ACTIVITY_LEVELS, EXPRESSIONS, PetState, Reaction, SaveScheduler
from shion.scheduler_gui import SchedulerGUI
from shion.usage_service import UsageService
from shion.weekly import WorkTimer, count as weekly_count, report as weekly_report, week_start
from shion.weekly_ui import WeeklyWindow
from shion.work_motion import WorkMotion
from shion.limits import Limits, clean_last
from shion.v3_display import pick_screen_rect
from shion.task_board import BoardInputs, TaskBoard
from shion.task_chips import TaskChips
from shion.health import (ACT_CHAT_CONNECT, ACT_CONNECT, ACT_RECONNECT, ACT_STARTUP_OFF, ACT_STARTUP_ON,
                          HealthInputs, HealthItem, problems, run_checks)

log = logging.getLogger("shion.controller")

SIZES = (160, 200, 260, 320)
STALE_PAUSE_GRACE = timedelta(minutes=30)  # 和工具最长保持时间一致：这么久没有 CC 活动才清遗留暂停


TICK_MS = 100
ACTIVITY_REPEAT = timedelta(seconds=3)  # 同一句“在干什么”这么久内不重复弹
TASK_EVENT_TYPES = ("task_created", "task_done", "subagent_start", "subagent_stop")  # 3.4 只观察的 hook 事件
ROOT = Path(__file__).resolve().parent.parent
CONTINUE_SEND_TIMEOUT_MS = 10_000


class PetController(QObject):
    quit_requested = Signal()
    # V3 拎脸颊的提示：首次启动约 10 秒后说一次（挡住就 30 秒后再试）；
    # 在脸颊以外按住拖动时再提示，自己的冷却 60 秒。
    LIFT_HINT_DELAY_MS = 10_000
    LIFT_HINT_RETRY_MS = 30_000
    LIFT_HINT_COOLDOWN = 60.0

    def __init__(
        self,
        window: PetWindow,
        state: PetState,
        scheduler: SaveScheduler,
        lines: Optional[Lines] = None,
        overlay: Optional[HeartOverlay] = None,
        bubble: Optional[BubbleWindow] = None,
        hub: Optional[RemoteHub] = None,
        now_fn: Callable[[], datetime] = datetime.now,
        say: Optional[Callable[[str], None]] = None,
        autostart: bool = True,
        parent: Optional[QObject] = None,
    ):
        super().__init__(parent)
        self.window = window
        self.state = state
        self.scheduler = scheduler
        self.lines = lines or Lines()
        self.overlay = overlay
        self.bubble = bubble
        self.hub = hub or RemoteHub()
        self.budget_policy = BudgetPolicy(state.save.task_budget_default, state.save.session_budgets,
                                         daily_default=state.save.daily_budget_default, daily=state.save.daily_budget,
                                         clock=now_fn)
        self._budget_editor = None
        self._tray = None
        self.hub.set_link_enabled(state.save.claude_link_enabled)  # 在 HTTP 服务启动之前
        self._held_said = False  # 这次停下已经说过“已经停下啦～”
        self._held_seen = False  # 这次停下 hook 已经真的在检查点停住过（显示标签，直到继续）
        self._procs: dict[str, interrupt.CCProcess] = {}  # 会话 → hook 报来的 CC 进程（立即中断用）
        self._tool_wall: dict[str, dict[str, float]] = {}  # 会话 → {tool_use_id: 开始的 Unix 秒}
        self._interrupted: set[str] = set()  # 被立即中断、还没重新开始的会话
        self._interrupt_waiting: set[str] = set()  # 等 work_stopped / Stop 后播对应收尾，每会话一次
        self._end_pending: set[str] = set()  # 这一轮被诗音结束了（中断 / 停下拿到 stop / 停太久）：紧接着的 Stop 不算完成
        # 最近一个被诗音结束了这一轮（立即中断 / 停太久）的会话：(会话, CC 进程或 None)，菜单上可以“继续”
        self._ended: Optional[tuple[str, Optional[interrupt.CCProcess]]] = None
        self._cc_active_at: Optional[datetime] = None  # 最近一次看到 CC 活动（判断遗留暂停用）
        self._continue_sending = False
        self.session_names = SessionNames()  # 工作遥控菜单 / 检查点面板里的会话显示名
        self._bad_targets: Optional[list[str]] = None  # “有问题……”选了哪些会话（None = 无归属）
        self._checkpoint = None  # 多个会话同时停住时的检查点面板（badge.CheckpointPanel，按需创建）
        self.continue_runner: Callable[[interrupt.CCProcess, str, Callable[[dict], None]], None] =             self._run_console_send
        self.process_view = interrupt.ProcessView()
        self.hook_images: tuple[str, ...] = hook_process_images(ROOT)
        self._weekly_window = None
        self._weekly_previous = False
        self._weekly_offer = None
        self._weekly_started = False
        self._lift_hint_at = -1e9  # 上次说“捏着脸往上提”的窗口单调时间
        self._work_timer = WorkTimer()
        self._work_motion: Optional[WorkMotion] = None
        self._work_waiting: set[str] = set()  # 已告诉小动作调度器“在等用户”的会话
        self._work_asking: set[tuple[str, str]] = set()  # 还没答完的提问工具 (session, tool_id)
        self.limits = Limits(state.save.stamina_announced)
        self._seven_saved_at = 0.0  # 上次因 7 天额度最后已知值写盘的时间
        self.usage = UsageService(scheduler.path.parent)
        self._input_panel: Optional[InputPanel] = None
        self._perm_panel: Optional[PermissionPanel] = None
        self._dialogue: Optional[DialoguePanel] = None
        self._crumbs: Optional[CrumbOverlay] = None
        self._about: Optional[QMessageBox] = None
        self.connection = HookConnection()
        self.desktop_connection = ChatConnection(scheduler.path.parent)
        self.chat_activity = ChatActivity()
        self.task_board = TaskBoard()
        self._task_chips: Optional[TaskChips] = None
        self.chatgpt = None  # Started by app; isolated from Claude RemoteHub.
        self.v2 = SchedulerGUI(window.monotonic_time, state.save.v2_scheduler_enabled)
        self._observation_hint = None
        self.startup = Startup()
        self._connection_panel: Optional[ConnectionPanel] = None
        self._connection_onboarding = False
        self._connection_waiting = False
        self._connection_reconnect = False  # 启动时发现连接失效（如升级后事件变多）：面板改成“重新连接”
        # 3.4 连接体检：只读；下面的时间都是本次启动以来、只在内存（Unix 秒）
        self._health_panel = None
        self._health_return = False  # 从体检面板点“连接”去了连接面板，选完回到体检面板
        self._health_auto_done = False  # 本次启动第一次连接成功后自动体检过了
        self._health_notice: Optional[int] = None  # 自动体检发现的问题数，等气泡空出来再说
        self._health_offer = False  # 诗音正在说体检提示：点她打开面板
        self._last_cc_event_at: Optional[float] = None
        self._last_chat_event_at: Optional[float] = None
        self._last_limits_at: Optional[float] = None
        self.link_port = 47613  # app 启动服务后改成实际端口和 start_linked 的结果
        self.link_status = "ok"
        self.link_server = None
        self.menu_content = MenuContent()
        self._autostart = autostart
        self._now_fn = now_fn
        self._say_fn = say or self._bubble_say
        self._pat_session = PatSession()
        self._speech = SpeechGate()
        self._rng = random.Random()
        self._idle = IdleBehavior()
        self._menu_open = False
        self._neglect_checked = False
        self._last_rare_idle = -float("inf")
        window.release_to_taskbar = state.save.release_to_taskbar
        self.activity = ActivityLog()
        self._last_activity_say: Optional[tuple[str, datetime]] = None

        # 双击显示状态：等一个双击间隔，期间没有新的点击才显示
        self.status_delay_ms = QApplication.doubleClickInterval() if QApplication.instance() else 500
        self._status_timer = QTimer(self)
        self._status_timer.setTimerType(Qt.PreciseTimer)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._show_status)

        w = window
        w.patted.connect(self._on_pat)
        w.gesture.connect(self._on_gesture)
        w.clicked.connect(self._on_click)
        w.double_clicked.connect(self._on_double_click)
        w.knocked.connect(self._on_knock)  # 敲头、被忽略的拖动（要捏着脸颊往上提）都是 V3 窗口的信号
        w.drag_ignored.connect(self._on_drag_ignored)
        w.drag_started.connect(self._on_drag_started)
        w.drag_finished.connect(self._on_drag_finished)
        w.menu_requested.connect(self.show_menu)
        w.moved.connect(self._on_window_moved)
        w.pressed.connect(self._on_pressed)
        w.resume_requested.connect(self._resume_from_badge)

        self._watch_screens()

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self.tick)
        self._foreground = ForegroundFollower(self._pet_windows, parent=self, follow_codex=self._follow_codex_window)
        self._apply_topmost()
        self.sync()
        if autostart:
            self._timer.start()
            if state.save.usage_enabled:
                self.usage.request(10)

    # ------------------------------------------------------------ 基础
    def _now(self) -> datetime:
        return self._now_fn()

    def _follow_codex_window(self) -> bool:
        """未置顶时要不要跟随 Codex 桌面端窗口：ChatGPT 联动已安装且没有被临时关闭（关闭 / 未安装 / 读失败都不跟随）。"""
        return self.chatgpt is not None and self.chatgpt.connection_state() == "installed"

    def sync(self) -> None:
        """把状态机当前应显示的精灵同步给窗口（只在变化时切换，不打断呼吸相位）。"""
        now = self._now()
        self.limits.refresh(now.timestamp())
        self.state.stamina_level = self.limits.level if self.hub.link_enabled else 0
        self.state.stamina_standing = bool(self.hub.permissions.pending())
        cur = self.state.current(now)
        if self.v2.core.enabled:
            self.v2.refresh(claude_working=self.state.is_working(now), permissions=self.hub.permissions.pending())
            cur = self.v2.sprite(cur, protected=(cur == "drag" or self.state.paused
                or bool(self.state.save.fixed_expression) or self.state.eating))
        if cur == "neglect1" and not self._neglect_checked:
            self._neglect_checked = True
            if self._rng.random() < NEGLECT_DESK_CHANCE:
                self.state.rest_at_desk(now, automatic=True)
                cur = self.state.current(now)
        elif cur not in ("neglect1", "desk"):
            self._neglect_checked = False
        calm = (
            self.state.is_working(now) or bool(self.state.save.fixed_expression)
            or cur in ("sleep", "desk", "slump", "collapse") or self.state.save.activity_level == "quiet"
        )
        self.window.set_calm(calm)
        self.window.set_activity(self.state.save.activity_level)
        self._sync_work_motion(now)
        self._sync_checkpoint_display()
        if self._tray is not None:
            tooltip = self.tray_tooltip()
            if self._tray.toolTip() != tooltip:
                self._tray.setToolTip(tooltip)
        if calm and self.window.idle_motion_active:
            self.window.stop_motion()
        if cur == "sleep" and self.state.sleep_in_bed(now) and self.state._is_asleep(now):
            cur = "bed"
        if cur != self.window.sprite_name:
            self.window.set_state(cur)
        self._sync_task_chips(now)

    def _sync_task_chips(self, now: datetime) -> None:
        ledger = self.chatgpt.ledger if self.chatgpt is not None else None
        inputs = BoardInputs(
            cc_working=tuple(self.state.working_sessions(now)),
            cc_holding=tuple(self.hub.holding_sessions(include_legacy=True)),
            cc_permissions=tuple(request.session for request in self.hub.permissions.pending()),
            cc_link_enabled=self.hub.link_enabled,
            chat_phase=self.chat_activity.phase,
            ledger_tasks=ledger.tasks if ledger is not None else {},
            ledger_ttl=ledger.ttl if ledger is not None else BoardInputs.ledger_ttl,
            ledger_now=ledger.clock() if ledger is not None else None,
            private=self.state.save.privacy_mode,
            cc_usage=self.budget_policy.usage if self.state.save.usage_enabled else None,
            lang=self.lines.lang,
        )
        view = self.task_board.snapshot(inputs, now=self.window.monotonic_time(),
                                        session_names=self.session_names, ui=self.lines.ui)
        if not self.state.save.show_task_chips or not view.all_chips:
            if self._task_chips is not None:
                self._task_chips.withdraw()
                self._task_chips.view = None
            return
        if self._task_chips is None:
            self._task_chips = TaskChips(self.window)
            self._task_chips.chip_clicked.connect(self._on_task_chip)
            self._task_chips.budget_menu_requested.connect(self._show_budget_menu)
            self._task_chips.clear_clicked.connect(self._clear_task_chips)
        obstacles = tuple(window for window in (self.bubble, self.window._pause_badge,
                          self._perm_panel, self._checkpoint) if window is not None)
        self._task_chips.present(view, self.lines.ui, self.lines.font_fallback, obstacles)

    def _on_task_chip(self, chip) -> None:
        if chip.status == "done":
            self.task_board.dismiss_done(chip.key)
            self._sync_task_chips(self._now())
        elif chip.wait_reason == "plan_ready":
            self.task_board.dismiss_plan(chip.key)
            self._sync_task_chips(self._now())
        elif chip.wait_reason == "permission":
            self._sync_permission()
            if self._perm_panel is not None:
                raise_without_activation(self._perm_panel)
        elif chip.wait_reason == "checkpoint":
            target = self._checkpoint
            if target is None or not target.isVisible():
                target = self.window._pause_badge
            if target is not None:
                raise_without_activation(target)
        elif chip.source in ("claude_chat", "chatgpt") and chip.status == "waiting":
            self.say_text(self.lines.ui("task_board_check_" + chip.source))

    def _clear_task_chips(self) -> None:
        self.task_board.clear_done()
        self._sync_task_chips(self._now())

    def build_budget_menu(self, chip) -> QMenu | None:
        if chip.source != "claude_code":
            return None
        session = chip.key[1]
        ui = self.lines.ui
        hint = ""
        if not self.state.save.usage_enabled:
            hint = ui("budget_usage_required")
        elif not session:
            hint = ui("budget_session_unavailable")
        usage = self.budget_policy.usage(session)
        menu = QMenu(self.window)
        used = budget_number(usage.total if not hint else None, self.lines.lang)
        summary = menu.addAction(ui("budget_menu_used", used=used))
        summary.setEnabled(False)
        summary.setToolTip(hint)
        menu.addSeparator()
        add_budget_choices(menu, ui, usage.budget, lambda value: self._set_session_budget(session, value),
                           lambda: self._edit_budget(session), disabled_hint=hint)
        if hint:
            menu.addSeparator()
            menu.addAction(hint).setEnabled(False)
        return menu

    def _show_budget_menu(self, chip, pos: QPoint) -> None:
        menu = self.build_budget_menu(chip)
        if menu is not None:
            self._menu_open = True
            try:
                menu.exec(pos)
            finally:
                self._menu_open = False
                menu.deleteLater()

    def _set_session_budget(self, session, value) -> None:
        if self.state.save.usage_enabled and self.hub.link_enabled and session:
            self.budget_policy.set_session(session, value, self.hub)
            self.sync_budget_save()
            self._sync_pause()
            self.sync()

    def set_default_budget(self, value) -> None:
        if self.state.save.usage_enabled:
            self.budget_policy.set_default(value)
            self.state.save.task_budget_default = value
            self.scheduler.mark_dirty(self._now())
            self.sync()

    def set_daily_budget(self, value) -> None:
        if self.state.save.usage_enabled:
            self.budget_policy.set_daily_default(value, self.hub)
            self.state.save.daily_budget_default = value
            self.sync_budget_save()
            self.scheduler.mark_dirty(self._now())
            self._sync_pause()
            self.sync()

    def _edit_budget(self, session=None, *, daily=False) -> None:
        from shion.badge import checkpoint_budget_texts

        if not self.state.save.usage_enabled:
            return
        if self._budget_editor is not None:
            raise_without_activation(self._budget_editor)
            return
        ui = self.lines.ui

        def warning(value):
            total = self.budget_policy.usage(session).total
            return ui("budget_next_checkpoint") if total is not None and value <= total else None

        if daily:
            current, apply = self.state.save.daily_budget_default, self.set_daily_budget
        elif session is None:
            current, apply = self.state.save.task_budget_default, self.set_default_budget
        else:
            current = self.budget_policy.usage(session).budget
            apply = lambda value: self._set_session_budget(session, value)
        dialog = BudgetInput(self.window, checkpoint_budget_texts(self.lines), current, apply,
                             warning=warning if session is not None else None)
        self._budget_editor = dialog

        def close():
            self._budget_editor = None
            dialog.deleteLater()

        dialog.finished.connect(close)
        dialog.show()

    def _try_budget_warning(self) -> None:
        if not self.state.save.usage_enabled or not self.hub.link_enabled or self.state.save.bubble_muted:
            return
        day = self._now().date()
        daily = self.budget_policy.daily_warning(day)
        if daily is not None:
            text = self.lines.ui("budget_daily_warning", used=budget_number(daily.total, self.lines.lang),
                                 budget=budget_number(daily.budget, self.lines.lang))
            if self.say(text, priority=Priority.MEDIUM, category="budget_warning"):
                self.budget_policy.mark_daily_warned(day, daily.budget)
                self.sync_budget_save()
                return
        warnings = self.budget_policy.warnings()
        if not warnings:
            return
        session, usage = next(iter(warnings.items()))
        labels = self.session_labels(self.session_names.ordered([*self.remote_sessions(), *warnings]))
        text = self.lines.ui("budget_warning", name=labels[session],
                             used=budget_number(usage.total, self.lines.lang),
                             budget=budget_number(usage.budget, self.lines.lang))
        if self.say(text, priority=Priority.MEDIUM, category="budget_warning"):
            self.budget_policy.mark_warned(session, usage.budget)

    def set_show_task_chips(self, on: bool) -> None:
        self.state.save.show_task_chips = on
        self.scheduler.mark_dirty(self._now())
        self._sync_task_chips(self._now())

    def tick(self) -> None:
        now = self._now()
        self.sync_budget_save()
        self.hub.clear_daily_budgets(keep_day=now.date())
        self._poll_usage(now)
        self._try_weekly_notice(now)
        if self.chatgpt is not None:
            if self.v2.core.enabled:
                self.v2.attach(self.chatgpt)
            notice = self.chatgpt.poll()
            if notice and not self.v2.core.enabled:
                self.say(self.lines.ui(notice), category="chatgpt_observation")
        self.chat_activity.expire(self.window.monotonic_time())
        self._sync_observed_working()
        self._sync_pause()
        self._sync_permission()
        self.react(self.state.tick(now))
        self.sync()
        self._try_stamina_notice(now)
        self._try_budget_warning()
        if self.v2.core.enabled:
            if self.v2.notice() and not self.state.save.bubble_muted:
                self.say(self.v2.text(self.lines.ui), priority=Priority.HIGH, category="v2_observation")
            self._sync_observation_hint()
        self._sync_connection_prompt()
        self._try_health_notice()
        action = self._idle.step(
            self.window.monotonic_time(), self.state.can_idle(now)
            and not (self.v2.core.enabled and self.v2.display and self.v2.display.priority < 5)
            and not self.window.motion_active and not self.window.is_falling
            and not self.window.is_pressed and not self._menu_open
            and not (self._dialogue is not None and self._dialogue.isVisible())
            and not (self._connection_panel is not None and self._connection_panel.isVisible()),
            # 引导/确认期间不做自动动作，仍继续处理工作和授权事件。
            self.state.save.activity_level,
        )
        if action == "jump":
            self.window.jump(automatic=True)
        elif action == "expression":
            self.state.idle_expression(
                "yawn" if self.limits.level == 1 else
                self._rng.choices(IDLE_EXPRESSIONS, weights=IDLE_EXPRESSION_WEIGHTS, k=1)[0], now
            )
            self.sync()
        elif action == "talk":
            if not self._try_time_speech():
                self.say_key("idle_talk")
        self.scheduler.poll(now)
        if self._crumbs is not None and self._crumbs.isVisible():
            self._crumbs.follow(self._mouth_anchor())
        if self._dialogue is not None and self._dialogue.isVisible() and (
                self._dialogue.busy != self.state.eating or self._dialogue.level != self.state.affection_level):
            self._dialogue.busy = self.state.eating
            self._dialogue.level = self.state.affection_level
            self._dialogue.refresh()

    def react(self, reactions: list[Reaction], *, category: str | None = None) -> None:
        # 同一个 tick 也可能有催回提醒；升级放在本批最后，避免刚说出口就被盖掉。
        for r in sorted(reactions, key=lambda item: item.kind == "level_up"):
            if self.v2.core.enabled and self.v2.display is not None and r.kind == "say":
                rank = {"claude_done": 3, "claude_stopped_unfinished": 3, "nudge": 3, "claude_working": 4, "tool_error": 2}.get(r.key)
                if rank is not None and self.v2.display.priority < rank:
                    continue
            if r.kind == "say":
                self.say_key(r.key, category=category)
            elif r.kind == "level_up" and self.state.affection is not None:
                item = self.state.affection.levels[int(r.key) - 1]
                self.say_text(localized(item.upgrade, self.lines.lang), priority=Priority.HIGH, category="level_up")
                if self.overlay is not None:
                    self.overlay.celebrate(self.window.head_anchor())
            elif r.kind == "nudge":
                if (not self.state.save.fixed_expression and not self.state.is_working(self._now())
                        and self.state.current(self._now()) != "sleep"
                        and self.state.save.activity_level != "quiet"):
                    self.window.bounce()

    def say_key(self, key: str, *, category: str | None = None) -> bool:
        if self.state.save.bubble_muted:
            return False
        priority, default_category = speech_kind(key)
        category = category if priority == Priority.LOW and category else default_category
        if not self._speech.allows(self.window.monotonic_time(), priority, category):
            return False
        level, rules = self.state.affection_level, self.state.affection
        rare = False
        if level is not None and key == "idle_talk" and level == len(rules.levels):
            now = self.window.monotonic_time()
            rare = now - self._last_rare_idle >= rules.rare_cooldown and self._rng.random() < rules.rare_chance
        text = self.lines.pick("idle_thanks", level) if rare else None
        if not text:
            rare = False
            text = self.lines.pick_for_level(key, level)
        accepted = self.say(text, priority=priority, category=category) if text else False
        if rare and accepted:
            self._last_rare_idle = self.window.monotonic_time()
        return accepted

    def _try_time_speech(self) -> bool:
        """只在明确的启动/交互/闲聊机会调用，不由 tick 自动补播。"""
        now = self._now()
        key = self.state.pending_time_speech(now)
        if key is not None and self.say_key(key):
            self.state.mark_time_speech_spoken(key, now)
            return True
        return False

    def greet_startup(self, first_start: bool, from_hook: bool = False) -> None:
        """首次介绍自己；普通重启用 startup，hook 拉起留给 session_start 问候。"""
        self._weekly_started = True
        if first_start or not from_hook:
            self.say_key("intro" if first_start else "startup")
        self.react(self.state.gain_affection("open", self._now()))
        self._try_time_speech()
        self.arm_lift_hint()
        if self.state.save.connection_prompt is None:
            self.state.save.connection_prompt = "pending" if first_start else "skipped"
            self.scheduler.mark_dirty(self._now())
            self.scheduler.flush()
        self._check_stale_connection()

    def _check_stale_connection(self) -> None:
        """启动时连接失效（升级后 hook 事件变多、路径换了等）：等时机合适时弹“重新连接”面板，不静默失效。
        首次引导还没选时让给引导面板；每次启动最多提示一次。"""
        if self.state.save.connection_prompt == "pending":
            return
        try:
            stale = self.connection.inspect().state == "stale"
        except Exception:
            stale = False
        if stale:
            self._connection_reconnect = True
            self._connection_waiting = True

    def say_text(self, text: str, *, priority: Priority = Priority.LOW,
                 category: str = "claude_working") -> bool:
        """说一句现成的文字（遵守静音）。"""
        if not self.state.save.bubble_muted:
            return self.say(text, priority=priority, category=category)
        return False

    def say(self, text: str, *, priority: Priority = Priority.MEDIUM,
            category: str = "status", sticky: bool = False) -> bool:
        if not self._speech.start(self.window.monotonic_time(), text, priority, category, sticky):
            return False
        if category not in ("desktop_chat", "budget_warning"):
            log.info("说：%s", text)
        if sticky:
            self._say_fn(text, sticky=True)
        else:
            self._say_fn(text)
        return True

    def _bubble_say(self, text: str, sticky: bool = False) -> None:
        if self.bubble is None:
            return
        self.bubble.follow(self.window.body_rect())
        if sticky:
            self.bubble.say(text, sticky=True)
        else:
            self.bubble.say(text)

    def _on_window_moved(self) -> None:
        if self.bubble is not None and self.bubble.isVisible():
            self.bubble.follow(self.window.body_rect())
        if self._perm_panel is not None and self._perm_panel.isVisible():
            self._perm_panel.follow(self.window.body_rect())
        if self._dialogue is not None and self._dialogue.isVisible():
            self._dialogue.follow(self.window.body_rect())
        if self._crumbs is not None and self._crumbs.isVisible():
            self._crumbs.follow(self._mouth_anchor())
        if self._connection_panel is not None and self._connection_panel.isVisible():
            self._connection_panel.follow(self.window.body_rect())
        if self._health_panel is not None and self._health_panel.isVisible():
            self._health_panel.follow(self.window.body_rect())

    # ------------------------------------------------------------ 手势
    def _on_pressed(self) -> None:
        self._idle.next_at = None

    def _on_pat(self) -> None:
        self.window.stop_motion()
        self._on_pressed()
        self._status_timer.stop()
        reactions = self.state.pat(self._now())
        due = self._pat_session.feed(self.window.monotonic_time())
        if not reactions and due:
            reactions = [Reaction("say", "pat")]
        self.react(reactions, category="pat")
        if self.overlay is not None:
            self.overlay.burst(self.window.head_anchor(), start_session=self._pat_session.new_session)
        self.sync()
        self._try_time_speech()

    def _on_click(self) -> None:
        if self._weekly_offer is not None:
            self._weekly_offer = None
            self.open_weekly(True)
            return
        if self._health_offer:
            self.open_health()
            return
        self.window.stop_motion()
        self._on_pressed()
        self._status_timer.stop()
        self.react(self.state.click(self._now()), category="poke")
        self.sync()
        self._try_time_speech()

    def _on_knock(self, protest: bool = False) -> None:
        """V3 敲头：不算戳、不加好感。有待点的周报卡片时先给它。"""
        if self._weekly_offer is not None:
            self._weekly_offer = None
            self.open_weekly(True)
            return
        self.react([Reaction("say", "head_knock_stop" if protest else "head_knock")])

    def _on_gesture(self, key: str) -> None:
        self._on_pressed()
        self._status_timer.stop()
        self.react(self.state.gesture(key, self._now()))
        self.sync()
        self._try_time_speech()

    def _on_double_click(self) -> None:
        self.react(self.state.interact(self._now()))
        self._status_timer.start(self.status_delay_ms)
        self.sync()

    def _on_drag_ignored(self) -> None:
        """V3：在脸颊以外按住拖动（窗口不动）。提示怎么挪它，自己 60 秒冷却。"""
        self._say_lift_hint(self.LIFT_HINT_COOLDOWN)

    def _say_lift_hint(self, cooldown: float) -> bool:
        now = self.window.monotonic_time()
        if now - self._lift_hint_at < cooldown:
            return False
        if not self.say_key("v3_lift_hint"):
            return False
        self._lift_hint_at = now
        return True

    def arm_lift_hint(self) -> None:
        """首次启动的“捏着脸颊往上提”提示：约 10 秒后说一次；被气泡门控挡住就 30 秒后再试，说成功才记住。"""
        if self.state.save.v3_lift_hint_shown:
            return
        QTimer.singleShot(self.LIFT_HINT_DELAY_MS, self._first_lift_hint)

    def _first_lift_hint(self) -> None:
        if self.state.save.v3_lift_hint_shown:
            return
        if self._say_lift_hint(0.0):
            self.state.save.v3_lift_hint_shown = True
            self.scheduler.mark_dirty(self._now())
        else:
            QTimer.singleShot(self.LIFT_HINT_RETRY_MS, self._first_lift_hint)

    def _on_drag_started(self) -> None:
        self.window.stop_motion()
        self._on_pressed()
        self._status_timer.stop()
        line = "cheek_lift" if self.window.lifting else "drag"
        self.react(self.state.drag_start(self._now(), line), category="drag")
        self.sync()
        self._try_time_speech()

    def _on_drag_finished(self) -> None:
        self.react(self.state.drag_end(self._now(), shaken=self.window.consume_shaken()), category="drag")
        self.save_position()
        self.sync()
        self._try_time_speech()

    # ------------------------------------------------------------ 存档 / 位置
    def save_position(self) -> None:
        # 存成普通画布的左边缘，重启/宽画布切换后脚底中心仍一致。
        self.state.save.window["x"] = round(self.window.x() + (self.window.sprite_size[0] - self.window.normal_width) / 2)
        self.state.save.window["y"] = self.window.y()
        self.scheduler.mark_dirty(self._now())

    def _screen_rects(self):
        out = []
        for screen in QGuiApplication.screens():
            g = screen.availableGeometry()
            out.append((g.x(), g.y(), g.width(), g.height()))
        return out

    def restore_position(self) -> None:
        """按存档恢复原屏和悬空位置；旧档无 y 时贴底，原屏移除时回默认右下角。"""
        save = self.state.save.window
        x, y = save.get("x"), save.get("y")
        if isinstance(x, int):
            rect = pick_screen_rect(
                self._screen_rects(), x, y if isinstance(y, int) else None,
                self.window.width(), self.window.height(),
            )
            if rect is not None:
                x = round(x - (self.window.sprite_size[0] - self.window.normal_width) / 2)
                if isinstance(y, int):
                    self.window.move(x, y)
                    self.window.clamp_position(QRect(*rect))
                else:
                    self.window.place_on(rect, x)
                return
        self.window.place_default()

    # ---- 屏幕变化（分辨率、任务栏、拔插副屏）----
    def _watch_screens(self) -> None:
        app = QGuiApplication.instance()
        if app is None:
            return
        for screen in QGuiApplication.screens():
            screen.availableGeometryChanged.connect(self.relocate)
        app.screenAdded.connect(self._on_screen_added)
        app.screenRemoved.connect(self.relocate)

    def _on_screen_added(self, screen) -> None:
        screen.availableGeometryChanged.connect(self.relocate)
        self.relocate()

    def relocate(self, *_args) -> None:
        """窗口跑出所有屏幕就回默认位置，否则只夹边。拖动/下落中不动。"""
        if self.window.is_dragging or self.window.is_falling:
            return
        self.window.stop_motion()
        x, y, w, h = self.window.body_rect()
        cx, cy = x + w // 2, y + h // 2
        if any(rx <= cx < rx + rw and ry <= cy < ry + rh for rx, ry, rw, rh in self._screen_rects()):
            self.window.clamp_position()
        else:
            self.window.place_default()

    def set_size(self, height: int) -> None:
        self.window.set_height(height)
        self.window.clamp_position()
        self.state.save.window["height"] = height
        self.save_position()
        self.sync()
        self._try_time_speech()

    def set_language(self, code: str) -> None:
        """切换语言，立即生效并存档：之后的台词、菜单、状态文字都用新语言，旧气泡收起。"""
        self.lines.set_language(code)
        self.state.save.language = self.lines.lang
        if self._weekly_window is not None:
            self._weekly_window.update_report(self._weekly_data())
        self._speech.dismiss()
        if self.bubble is not None:
            self.bubble.set_font_fallback(self.lines.font_fallback)
            self.bubble.dismiss()
        if self._dialogue is not None and self._dialogue.isVisible():
            self._dialogue.refresh()
        if self._connection_panel is not None and self._connection_panel.isVisible():
            self._connection_panel.refresh(self._connection_texts())
            self._connection_panel.follow(self.window.body_rect())
        self.refresh_health()
        self.scheduler.mark_dirty(self._now())
        self.sync()
        self._sync_permission()
        self._try_time_speech()

    def set_privacy(self, private: bool) -> None:
        self.state.save.privacy_mode = private
        self.activity.clear()  # 之前记下的文件名等不会在切换后冒出来
        if private:
            self.session_names.forget_prompts()  # 已记的第一句话也丢掉，关掉隐私后不会再冒出来
            self.task_board.forget_titles()  # 任务标题同理，进度数字保留
            if self._speech.category == "budget_warning":
                self._speech.dismiss()
                if self.bubble is not None:
                    self.bubble.dismiss()
        self.scheduler.mark_dirty(self._now())
        self._sync_task_chips(self._now())
        self._sync_checkpoint_display()
        self._sync_permission()
        self._try_time_speech()

    def set_muted(self, muted: bool) -> None:
        self.state.save.bubble_muted = muted
        if muted:
            self._speech.dismiss()
        if muted and self.bubble is not None:
            self.bubble.dismiss()
        self.scheduler.mark_dirty(self._now())
        self._try_time_speech()

    def select_expression(self, name: str) -> None:
        self.window.stop_motion()
        self.state.select_expression(name, self._now())
        self.sync()
        self._try_time_speech()

    def fix_expression(self, fixed: bool) -> None:
        self.window.stop_motion()
        self.state.fix_expression(fixed, self._now())
        self.sync()
        self._try_time_speech()

    # ------------------------------------------------------------ 工作小动作
    def _sync_work_motion(self, now: datetime) -> None:
        """按开关建立 / 撤掉调度器；状态机里已经不算工作的会话（过期、中断、关联动）也让它停下。"""
        if not self.state.save.work_motion:
            if self._work_motion is not None:
                self._work_motion = None
                self._work_waiting = set()
                self._work_asking = set()
                self.window.set_work_motion(None)
            return
        level = self.state.save.activity_level
        if self._work_motion is None:
            self._work_motion = WorkMotion(self.window.monotonic_time, activity=level)
            self._work_waiting = set()
            self._work_asking = set()
            self.window.set_work_motion(self._work_motion)
        self._work_motion.set_activity(level)
        for session in self._work_motion.sessions.difference(self.state.working_sessions(now)):
            self._work_motion.event("Stop", session=session)
            self._forget_work_asking(session)

    def set_work_motion_enabled(self, enabled: bool) -> None:
        self.state.save.work_motion = bool(enabled)
        self.scheduler.mark_dirty(self._now())
        self.sync()

    def _forget_work_asking(self, session: str) -> None:
        self._work_asking = {key for key in self._work_asking if key[0] != session}

    def _feed_work_motion(self, etype: str, detail: Optional[str], session: Optional[str],
                          tool_id: Optional[str], *, interrupted: bool = False,
                          waits_user: bool = False) -> Optional[str]:
        """CC 事件喂给调度器；返回它因此开始的短动作名。"""
        motion = self._work_motion
        if motion is None:
            return None
        self._sync_work_waiting()  # CC 里答过授权时，结束事件可能比下一个 tick 先到
        key = (session or "", tool_id or "")
        if etype == "prompt":
            motion.drop_session_tools(key[0])
            self._forget_work_asking(key[0])
            self._sync_work_waiting()
            return None
        if etype in ("tool_done", "tool_error") and (key in self._work_asking
                                                      or (interrupted and etype == "tool_done")):
            motion.drop_tool(*key)  # 提问得到回答、或被 Esc 中断：不庆祝
            self._work_asking.discard(key)
            self._sync_work_waiting()
            return None
        if etype == "working" and tool_id:
            kind = "PreToolUse"
        elif etype == "tool_done":
            kind = "PostToolUse"
        elif etype == "tool_error":
            kind = "PostToolUseFailure"
        elif (etype in ("stop", "work_stopped", "pause_timeout", "plan_ready")
              or (etype == "notification" and detail == "idle_prompt")):
            kind = "Stop"
        else:
            return None
        parsed = parse_working(detail) if kind == "PreToolUse" else None  # 只取类别，不碰内容
        short = motion.event(kind, session=key[0], tool_id=key[1], tool=parsed[0] if parsed else "other")
        if kind == "Stop":
            self._forget_work_asking(key[0])
        elif kind == "PreToolUse" and waits_user:
            self._work_asking.add(key)
            self._sync_work_waiting()
        return short

    def _sync_work_waiting(self) -> None:
        motion = self._work_motion
        if motion is None:
            return
        waiting = {r.session for r in self.hub.permissions.pending() if r.session}
        waiting |= {session for session, _ in self._work_asking}
        for session in waiting - self._work_waiting:
            motion.set_waiting(session, True)
        for session in self._work_waiting - waiting:
            motion.set_waiting(session, False)
        self._work_waiting = waiting

    def set_activity(self, level: str) -> None:
        if level not in ACTIVITY_LEVELS:
            return
        self.state.save.activity_level = level
        self._idle.next_at = None
        self.scheduler.mark_dirty(self._now())
        self.sync()
        self._try_time_speech()

    def do_action(self, name: str) -> None:
        self.window.stop_motion()
        self.react(self.state.interact(self._now()))
        self._idle.next_at = None
        if name == "jump":
            self.window.jump()
        elif name == "bed":
            self.state.menu_talk(self._now(), sleep=True)
            self.say_key("bedtime", category="dialogue")
        elif name == "desk":
            self.state.rest_at_desk(self._now())
            self.say_key("desk_rest", category="dialogue")
        self.sync()
        self._try_time_speech()

    def set_release_to_taskbar(self, on: bool) -> None:
        self.state.save.release_to_taskbar = on
        self.window.release_to_taskbar = on
        self.scheduler.mark_dirty(self._now())
        self._try_time_speech()

    def _pet_windows(self):
        return (self.window, self.bubble, self.overlay, self._crumbs,
                self.window._pause_badge, self.window._fps_overlay, self.window._sleep_z,
                self.window._work_dots,
                self._checkpoint, self._task_chips)

    def _dialog_windows(self):
        return (self._dialogue, self._input_panel, self._perm_panel, self._about, self._connection_panel,
                self._observation_hint, self._weekly_window, self._health_panel)

    def _apply_topmost(self) -> None:
        if self.state.save.always_on_top:
            self._foreground.stop()
        for window in self._pet_windows():
            if window is not None:
                set_topmost(window, self.state.save.always_on_top)
        # Qt 重建诗音窗口后，确保已经打开的置顶对话框仍排在她前面。
        for window in self._dialog_windows():
            if window is not None:
                raise_without_activation(window)
        self._foreground.set_enabled(not self.state.save.always_on_top)

    def set_always_on_top(self, on: bool) -> None:
        self.state.save.always_on_top = on
        self._apply_topmost()
        self.scheduler.mark_dirty(self._now())
        self._try_time_speech()

    def _bring_forward(self) -> None:
        for window in (*self._pet_windows(), *self._dialog_windows()):
            if window is not None:
                raise_without_activation(window)

    def show_from_tray(self) -> None:
        self.relocate()
        self.window.show()
        self._bring_forward()
        self.save_position()

    def build_tray_menu(self) -> QMenu:
        menu = QMenu(self.window)

        def refresh():
            for old in menu.findChildren(QMenu):
                old.deleteLater()
            menu.clear()
            ui = self.lines.ui
            menu.addAction(ui("tray_show")).triggered.connect(self.show_from_tray)
            self._add_settings_menu(menu)
            menu.addSeparator()
            menu.addAction(ui("menu_quit")).triggered.connect(self.quit)

        refresh()
        menu.aboutToShow.connect(refresh)
        return menu

    def create_tray(self) -> QSystemTrayIcon | None:
        from shion.icons import application_icon

        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(application_icon(), self)
        tray.setToolTip(self.tray_tooltip())
        tray.setContextMenu(self.build_tray_menu())
        tray.activated.connect(
            lambda reason: self.show_from_tray() if reason == QSystemTrayIcon.Trigger else None)
        tray.show()
        self._tray = tray
        return tray

    def tray_tooltip(self) -> str:
        name = self.lines.display_name
        if not self.state.save.usage_enabled:
            return name
        usage = self.budget_policy.daily_usage()
        ui, lang = self.lines.ui, self.lines.lang
        if usage.total is None:
            return name + "\n" + ui("budget_daily_pending")
        used = budget_number(usage.total, lang)
        limit = ui("budget_unlimited") if usage.budget is None else budget_number(usage.budget, lang)
        return name + "\n" + ui("budget_daily_used", used=used, budget=limit)

    # ------------------------------------------------------------ 来自 Claude 的事件
    def _sync_observed_working(self):
        self.state.observed_working = self.chat_activity.phase == "working" or bool(
            self.chatgpt and self.chatgpt.enabled and self.chatgpt.working)

    def handle_event(self, etype: str, detail: Optional[str] = None, meta: Optional[dict] = None) -> None:
        """处理本地 HTTP 服务转来的事件（必须在 GUI 线程调用，见 bridge.py）。

        meta：hook 附带的会话信息 {"session", "tool_id", "proc"}（server.parse_meta 已校验）。
        """
        if etype == "chat_event" and meta:
            self._last_chat_event_at = self._now().timestamp()
            stamp = self.window.monotonic_time()
            notice = self.chat_activity.receive(meta["event"], meta["client"], stamp)
            self.task_board.note_chat(notice, task_name=detail, private=self.state.save.privacy_mode, now=stamp)
            self._sync_observed_working()
            if notice:
                text = self.lines.pick("desktop_chat_" + notice)
                if not text:
                    self.sync()
                    return
                if notice == "working" and detail and not self.state.save.privacy_mode:
                    text += " · " + detail
                priority = Priority.MEDIUM if notice == "working" else Priority.HIGH
                self.say_text(text, priority=priority, category="desktop_chat")
            self.sync()
            return
        self._last_cc_event_at = self._now().timestamp()  # 连接体检用：收到过就算，不管后面是否丢掉
        if not self.hub.link_enabled:
            return  # 临时关闭联动：服务线程刚放进来的事件也丢掉，不补播
        if etype in ("stop", "plan_ready"):
            detail = None  # 兼容旧 hook：回复/计划内容不显示、不记录
        meta = meta or {}
        session, tool_id = meta.get("session"), meta.get("tool_id")
        if etype in TASK_EVENT_TYPES:
            # 3.4 任务进度（只观察）：不算工作、不触发小动作；标题只在内存，日志只记类型和会话
            log.info("收到事件：%s %s", etype, session or "")
            board = self.task_board
            if etype == "task_created":
                title = None if self.state.save.privacy_mode else meta.get("title")
                board.note_task_created(session, meta.get("task_id"), title)
            elif etype == "task_done":
                board.note_task_done(session, meta.get("task_id"))
            else:
                board.note_subagent(session, meta.get("agent_id"), meta.get("agent_type"),
                                    started=etype == "subagent_start")
            self._sync_task_chips(self._now())
            return
        task_change = meta.get("task")
        if isinstance(task_change, dict):
            # tool_done 附带的清单变化：工具已经在 CC 里执行了，不管后面怎么改写事件都要记上
            if task_change.get("src") == "task":
                self.task_board.note_task_update(session, task_change.get("id"), task_change.get("status"))
            else:
                if self.state.save.privacy_mode and "items" in task_change:
                    task_change = {**task_change, "items": [{"status": item.get("status")}
                                                            for item in task_change["items"]]}
                self.task_board.note_plan(session, task_change)
        if etype == "budget_pause":
            hold = self.hub.budget_pauses().get(session)
            already_shown = self._checkpoint is not None and self._checkpoint.daily_hold is hold and hold is not None
            self._sync_pause()
            self.sync()
            if not already_shown:
                self._bring_forward()
            return
        if etype == 'usage_limits':
            self.limits.update(meta, self._now().timestamp())
            self._last_limits_at = self._now().timestamp()
            peak_changed = dirty = False
            seven = meta.get('seven_day')
            stamp = self._now().timestamp()
            if seven is not None and seven['resets_at'] > stamp:
                value = seven['used_percentage']
                day = str(self._now().date())
                row = self.state.save.weekly_stats.setdefault(day, {})
                if 'seven_day_peak' not in row or value > row['seven_day_peak']:
                    row['seven_day_peak'] = value
                    peak_changed = dirty = True
                # 最后已知值：时间每次都更新，只在数值变化或距上次落盘满 10 分钟时写盘
                last = self.state.save.seven_day_last
                if (last.get('value') != value or last.get('resets_at') != seven['resets_at']
                        or stamp - self._seven_saved_at >= 600):
                    dirty = True
                self.state.save.seven_day_last = {'value': value, 'resets_at': seven['resets_at'], 'at': stamp}
            if dirty:
                self._seven_saved_at = stamp
                self.scheduler.mark_dirty(self._now())
            if peak_changed and self._weekly_window is not None and self._weekly_window.isVisible():
                self._weekly_window.update_report(self._weekly_data())
            self.sync()
            return
        if etype in ('quota_down', 'quota_revive'):
            self.limits.signal(session, etype == 'quota_down', self._now().timestamp())
            self.sync()
            return
        private = self.state.save.privacy_mode
        # 第一句话摘要只用于菜单区分会话：只存内存，不写日志；隐私模式下不记录
        self.session_names.note(session, meta.get("project"),
                                meta.get("prompt_head") if etype == "prompt" else None, private)
        log.info("收到事件：%s %r %s", etype, None if private else detail, session or "")
        now = self._now()
        ended_by_shion = (session or "") in self._end_pending
        kind = "work_stopped" if etype == "stop" and ended_by_shion else etype
        unfinished = 0  # 这一轮结束时清单还剩几项：>0 时不说“做完啦”
        if etype in ("stop", "pause_timeout", "work_stopped"):
            unfinished = self.task_board.note_cc_stop(
                session, ended_by_shion=ended_by_shion or etype != "stop", now=self.window.monotonic_time())
        self._work_timer.event(kind, session, now, self.state.save.weekly_stats)
        if etype == "stop":
            self.scheduler.mark_dirty(now)
            if self.state.save.usage_enabled:
                self.usage.request()
                self._poll_usage(now)
        if etype == "pause_timeout":
            self._feed_work_motion(etype, detail, session, tool_id)
            self._interrupt_waiting.discard(session)
            self._mark_end_pending(session)
            self._remember_ended(session)
            self.state.end_session(session)  # 这个会话的这一轮已经被 hook 结束了
            self._forget_session(session)
            self._on_pause_timeout(session, budget=meta.get("budget_timeout", False))
            self.sync()
            return
        if etype == "work_stopped":
            # hook 在检查点拿到了 stop（等满上限或立即中断）：这个会话的这一轮结束了，不算完成任务
            self._feed_work_motion(etype, detail, session, tool_id)
            self._mark_end_pending(session)
            self._remember_ended(session)
            self.state.end_session(session)
            self._forget_session(session)
            if session in self._interrupt_waiting:
                self._interrupt_waiting.discard(session)
                self.state.menu_talk(now, "stop")
                self.say_text(self.lines.ui("interrupted"), priority=Priority.HIGH,
                              category="stop_requested")
            self.sync()
            return
        if etype == "tool_error" and session in self._interrupted:
            etype, detail = "tool_done", None  # 被“立即中断”结束的工具：本来就会失败，不说“出错了”
        short = self._feed_work_motion(etype, detail, session, tool_id,
                                       interrupted=meta.get("interrupted") is True,
                                       waits_user=meta.get("waits_user") is True)
        if etype == "stop" and ended_by_shion:
            # 诗音结束的这一轮（CC 随后照常发 Stop）：和 work_stopped 一样，不加任务数、不 done、不说完成、不催
            self._end_pending.discard(session or "")
            self._interrupted.discard(session)
            self._remember_ended(session)
            self.state.end_session(session)
            self._forget_session(session)
            if session in self._interrupt_waiting:
                self._interrupt_waiting.discard(session)
                self.state.menu_talk(now, "stop")
                self.say_text(self.lines.ui("interrupt_done_after_text"), priority=Priority.HIGH,
                              category="stop_requested")
            self._sync_pause()
            self.sync()
            return
        if etype == "prompt":
            self._end_pending.discard(session or "")  # 用户开始新的一轮
            self.task_board.note_cc_turn(session)  # 已全部完成的任务清单不再挂着
        if etype in ("prompt", "working") and self._ended and self._ended[0] == session:
            self._ended = None  # 用户自己在 CC 里接着说了
        if etype in ("prompt", "stop", "plan_ready"):
            self._interrupted.discard(session)
            self._interrupt_waiting.discard(session)
        self._track_session(etype, session, tool_id, meta.get("proc"))
        if etype in ("prompt", "stop"):
            self._sync_pause()  # 服务线程可能已经在 hub 里解除了暂停
        if etype == "notification" and detail == "idle_prompt" and session:
            self._tool_wall.pop(session, None)  # CC 在等输入：没有工具在跑（state 里同时清掉工作中）
        if etype in ("tool_done", "tool_error"):
            self.task_board.note_cc_tool_done(session, tool_id)
        if etype == "tool_done":
            self.state.claude_event(etype, detail, now, session, tool_id)
            self.sync()
            return
        ui = self.lines.ui
        entry = make_entry(etype, detail, now)
        self.activity.add(entry)
        # 小动作演了失败反应就不再晕头；冷却内只换嘴型，也不说“出错了”。没接管时照旧
        reactions = self.state.claude_event(etype, detail, now, session, tool_id,
                                            dizzy=short not in ("failure", "repeat_failure"),
                                            unfinished=unfinished > 0)
        if short == "repeat_failure":
            reactions = [r for r in reactions if r.key != "tool_error"]
        if not private:
            if etype == "prompt":
                self.task_board.note_cc_prompt(session, meta.get("prompt_head") or "")
            elif etype == "working" and entry is not None:
                self.task_board.note_cc_tool(session, tool_id, entry)
        greeted = any(r.key in ("wake", "neglect_return") for r in reactions)  # 这句别被盖掉
        if etype == "working" and parse_working(detail):
            # 用“在读 x.py……”代替随机的“Claude 在努力中”
            reactions = [r for r in reactions if r.key != "claude_working"]
            self.react(reactions)
            if not greeted:
                self._say_activity(describe(entry, ui, private), now)
        else:
            self.react(reactions)
        if etype == "plan_ready":
            self.task_board.note_cc_plan_ready(session, now=self.window.monotonic_time())
            self.window.jump()
        self.sync()
        if etype in ("stop", "plan_ready"):
            self._bring_forward()

    def _say_activity(self, text: str, now: datetime) -> None:
        if self.v2.core.enabled and self.v2.display is not None and self.v2.display.priority < 4:
            return
        last = self._last_activity_say
        if last and last[0] == text and now - last[1] < ACTIVITY_REPEAT:
            return
        if self.say_text(text):
            self._last_activity_say = (text, now)

    # ------------------------------------------------------------ 会话
    def _track_session(self, etype: str, session: Optional[str], tool_id: Optional[str], proc) -> None:
        """记下立即中断要用的东西：CC 进程、在执行的工具开始时间（Unix 秒，和进程创建时间比较）。"""
        if not session:
            return
        if isinstance(proc, dict):
            self._procs[session] = interrupt.CCProcess(
                proc["pid"], proc["created"], proc["name"], proc.get("entry", ""), list(proc.get("hooks", [])))
        tools = self._tool_wall.setdefault(session, {})
        if etype == "working" and tool_id:
            tools[tool_id] = self._now().timestamp()
        elif etype in ("tool_done", "tool_error"):
            tools.pop(tool_id, None) if tool_id else tools.clear()
        elif etype in ("prompt", "stop", "plan_ready"):
            tools.clear()
        if etype in ("stop", "plan_ready"):
            self._forget_session(session)

    def _forget_session(self, session: Optional[str]) -> None:
        if session:
            self._procs.pop(session, None)
            self._tool_wall.pop(session, None)

    # ------------------------------------------------------------ 遥控：停下
    def remote_sessions(self) -> list[str]:
        """工作遥控能选的 CC 会话：工作中、检查点等待或待授权；只读来源不参与。"""
        now = self._now()
        return self.session_names.ordered([*self.state.working_sessions(now), *self.hub.holding_sessions(),
                                           *(p.session for p in self.hub.permissions.pending())])

    def _has_active_cc(self) -> bool:
        # 没带 session 的旧 hook 也有效；聊天的 observed_working 永远不算遥控对象。
        now = self._now()
        active = bool(self.state.is_working(now) or self.hub.is_holding
                      or self.hub.permissions.pending())
        if active:
            self._cc_active_at = now  # 每个暂停入口都先问这里，遗留暂停的宽限从这里算
        return active

    def _pause_text(self, key: str) -> str:
        text = self.lines.ui(key)
        if self.chat_activity.phase == "working":
            text += "\n" + self.lines.ui("pause_cc_only")
        return text

    def session_labels(self, sessions) -> dict[str, str]:
        return self.session_names.labels(sessions, self.state.save.privacy_mode, self.lines.ui)

    def stop_work(self, session: Optional[str] = None) -> None:
        """“停下”：下一个检查点（工具调用前或做完后）hook 原地等待，直到点“继续”或在 CC 里说话。
        session=None：全局（原行为）；给了会话：只停这个会话。"""
        if (not self.hub.link_enabled or not self._has_active_cc()
                or (session is not None and session not in self.remote_sessions())):
            return
        if session is None:
            if self.hub.is_manually_paused:
                return
            self._begin_stop(self.hub.pause)
        elif not self.hub.is_session_manually_paused(session):
            self._begin_stop(lambda: self.hub.pause(session))

    def stop_all(self, sessions) -> None:
        """多会话菜单里的“全部”：全局停下（之后才开始工作的会话也停），并给此刻每个会话单独打上停下，
        这样某个会话在 CC 里说话只放行它自己。"""
        active = set(self.remote_sessions())
        sessions = [s for s in sessions if s in active]
        if not self.hub.link_enabled or self.hub.is_global_paused or not sessions:
            return

        def apply():
            self.hub.pause()
            for s in sessions:
                self.hub.pause(s)
        self._begin_stop(apply)

    def _begin_stop(self, apply: Callable[[], None]) -> None:
        self.react(self.state.interact(self._now()))
        if not self.state.paused:
            self._held_said = self._held_seen = False
        apply()
        self.state.paused = True
        if not self.state.save.bubble_muted:
            self._speech.dismiss()
            self.say(self._pause_text("stop_requested"), priority=Priority.MEDIUM, category="stop_requested")
        self.sync()

    def resume_work(self, session: Optional[str] = None, *, quiet: bool = False) -> None:
        """菜单上的“继续”：放行等待的 hook，无缝接着干（还没到检查点就点 = 取消停下）。
        session=None：全部（原行为）；给了会话：只放行这个会话，其他会话照旧停着。"""
        was_paused = self.state.paused
        self.hub.resume(session)
        if not self.hub.is_paused:
            self._leave_pause()
        budgets = self.hub.budget_pauses()
        if (session is None and budgets) or session in budgets:
            self.sync()
            self._bring_forward()
            return
        if not quiet and was_paused:
            self._speech.dismiss()
            self.say_key("resumed")
        self.sync()

    def end_turn(self, session: str) -> None:
        """检查点面板上的“结束这一轮”：只让此刻正在等的、属于这个会话的 hook 带着停下返回（之后照常走 work_stopped）。"""
        if not self.hub.link_enabled or not session:
            return
        self.hub.end(session)
        self._finish_end_turn()

    def _finish_end_turn(self) -> None:
        if not self.hub.is_paused:
            self._leave_pause()
        if not self.state.save.bubble_muted:
            self._speech.dismiss()
            self.say(self.lines.ui("checkpoint_ended"), priority=Priority.MEDIUM, category="stop_requested")
        self.sync()

    def _resume_from_badge(self) -> None:
        """暂停标签被点了：只有一个会话停在检查点、而别的会话还被单独停着时，只放行它；否则与原来一样放行全部。"""
        holding = self.hub.holding_sessions()
        if len(holding) == 1 and self.hub.paused_sessions() - set(holding):
            self.resume_work(holding[0])
        else:
            self.resume_work()

    def _leave_pause(self) -> None:
        self.state.paused = False
        self._held_said = False
        self._held_seen = False

    def _sync_pause(self) -> None:
        """hub 在服务线程里被解除停下（用户在 CC 里说话，或这一轮没碰到检查点就结束了）后，把界面状态同步过来；
        hook 第一次真的在检查点等着时说一次“已经停下啦～”。"""
        if not self._has_active_cc() and self.hub.is_manually_paused and (
                self._cc_active_at is None or self._now() - self._cc_active_at > STALE_PAUSE_GRACE):
            # 无 CC 活动的遗留标记不能卡住后来的检查点。但 CC 长时间思考时可以几分钟没有 hook 事件，
            # is_working 5 分钟就过期，所以要等一段宽限再清，免得把用户的暂停悄悄解除。
            self.hub.resume()
        if self.state.paused and not self.hub.is_paused:
            self._leave_pause()
        elif self.hub.budget_pauses():
            self.state.paused = True
        first_hold = self.state.paused and not self._held_seen and self.hub.is_holding
        if first_hold:
            self._held_seen = True  # 暂停标签和静音无关；sync() 里显示
        if self.state.paused and not self._held_said and self.hub.is_holding:
            self._held_said = True
            if not self.state.save.bubble_muted and self.hub.is_manually_paused:
                self._speech.dismiss()  # 换掉“好，马上停～”
                self.say(self._pause_text("work_held"), priority=Priority.MEDIUM, category="stop_requested")
        if first_hold:
            self.sync()  # 先创建/显示暂停标签，再将整个提示前移一次
            self._bring_forward()

    def _sync_checkpoint_display(self) -> None:
        """检查点上的停下提示：一个会话停住 = 原来的暂停标签（知道项目名时写上名字）；
        两个及以上同时停住 = 检查点面板，每个会话一行，可分别“继续 / 结束这一轮”。"""
        ui = self.lines.ui
        shown = self.state.paused and self._held_seen
        holding = self.hub.holding_sessions() if shown else []
        holds = self.hub.budget_pauses()
        daily_sessions = [s for s in holding if s in holds and holds[s].day is not None]
        daily = None
        if daily_sessions:
            hold = holds[daily_sessions[0]]
            daily = (hold, self.budget_policy.held_daily_usage(hold),
                     any(self.hub.is_session_manually_paused(s) for s in daily_sessions))
            holding = [s for s in holding if s not in daily_sessions]
        budgets = {s: (holds[s], self.hub.is_session_manually_paused(s)) for s in holding if s in holds}
        panel = len(holding) >= 2 or bool(budgets) or daily is not None
        labels = self.session_labels(self.session_names.ordered([*self.remote_sessions(), *holding])) if holding else {}
        text = ui("pause_label")
        if len(holding) == 1 and not self.state.save.privacy_mode and self.session_names.project(holding[0]):
            text = ui("pause_label_named", name=labels[holding[0]])  # 隐私模式 / 不知道名字：仍是原来的“暂停中”
        if self.chat_activity.phase == "working":
            text = ui("pause_label_cc", label=text)
        self.window.set_paused_badge(shown and not panel, text=text, tooltip=ui("pause_label_hint"),
                                     fallback=self.lines.font_fallback)
        if panel:
            from shion.badge import CheckpointPanel, checkpoint_budget_texts
            if self._checkpoint is None:
                self._checkpoint = CheckpointPanel(self.window, self.lines.font_fallback)
                self._checkpoint.resume_clicked.connect(lambda s: self.resume_work(s))
                self._checkpoint.end_clicked.connect(self.end_turn)
                self._checkpoint.budget_selected.connect(self._choose_budget)
                self._checkpoint.daily_selected.connect(self._choose_daily_budget)
                self._checkpoint.daily_ended.connect(self._end_daily_budget)
            texts = {
                "title": (ui("pause_label_cc", label=ui("checkpoint_title"))
                          if self.chat_activity.phase == "working" else ui("checkpoint_title")),
                "resume": ui("checkpoint_resume"), "end": ui("checkpoint_end")}
            if budgets or daily is not None:
                texts.update(checkpoint_budget_texts(self.lines))
            if daily is not None:
                texts["daily"] = checkpoint_budget_texts(self.lines, daily=True)
            daily_paused_text = ui("budget_daily_paused", count=len(daily_sessions)) if daily_sessions else ""
            self._checkpoint.present([(s, labels[s]) for s in holding], texts, budgets=budgets, daily=daily,
                                     daily_paused_text=daily_paused_text)
        elif self._checkpoint is not None and self._checkpoint.wanted:
            self._checkpoint.withdraw()

    def _choose_budget(self, session, hold, value) -> None:
        if self.budget_policy.choose(session, hold, value, self.hub):
            self.sync_budget_save()
            self._sync_pause()
            self.sync()

    def _choose_daily_budget(self, hold, value) -> None:
        if self.state.save.usage_enabled and self.budget_policy.choose_daily(hold, value, self.hub):
            self.sync_budget_save()
            self._sync_pause()
            self.sync()

    def _end_daily_budget(self, hold) -> None:
        if self.hub.resolve_daily_budget(hold, end=True):
            self._finish_end_turn()

    def sync_budget_save(self) -> None:
        changes = self.budget_policy.take_changes()
        day = self.budget_policy.daily_state
        daily_changed = day != self.state.save.daily_budget
        if daily_changed:
            self.state.save.daily_budget = day
        if changes is not None:
            self.state.save.session_budgets = changes
        if (daily_changed or changes is not None) and not self.scheduler.dirty:
            self.scheduler.mark_dirty(self._now())

    def _on_pause_timeout(self, session: Optional[str] = None, *, budget: bool = False) -> None:
        """hook 停满上限后已返回 continue: false：放掉其他并行等待的 hook，提醒一次。只在停下等待中有效。
        全局停下中（或旧 hook 没带会话）：和原来一样结束所有正在等的 hook；只是这个会话被单独停下：只结束它的。"""
        if not self.state.paused and not budget:
            return
        if budget:
            if not self.hub.is_paused:
                self._leave_pause()
        elif session is None or self.hub.is_global_paused:
            self.hub.end()
            self._leave_pause()
        else:
            self.hub.end(session)
            if not self.hub.is_paused:
                self._leave_pause()
        if not self.state.save.bubble_muted:
            self._speech.dismiss()
            self.say(self.lines.ui("work_stopped_timeout"), priority=Priority.HIGH, category="stop_requested")
        self.sync()

    # ------------------------------------------------------------ 遥控：立即中断
    def can_interrupt(self) -> bool:
        return self.hub.link_enabled and bool(self.state.working_sessions(self._now()))

    def interrupt_work(self, only: Optional[list] = None) -> None:
        """“立即中断”：结束所有工作中会话正在跑的工具进程，并让它们下一个检查点结束这一轮。

        only=None：所有工作中的会话（原行为）；给了会话：只碰这些会话，别的会话的进程和停下状态不动。
        只对工作中的会话做；做完把会话标成空闲（下一次 prompt / PreToolUse 之前不会再发）。
        一个都找不到对应进程时说明原因，退回普通的“停下”（选了会话时只停这些会话）。
        """
        if not self.hub.link_enabled:
            return
        now = self._now()
        working = self.state.working_sessions(now)
        sessions = working
        scoped = only is not None
        if scoped:
            sessions = [s for s in sessions if s in set(only)]
        ui = self.lines.ui
        if not sessions:
            self.say(ui("interrupt_idle"), priority=Priority.MEDIUM, category="stop_requested")
            return
        self.react(self.state.interact(now))
        # 没选中、但还在工作的会话用的 CC 进程：按进程结束会误杀它们的工具，这些会话只“停下”
        others = {(p.pid, p.created) for s in working if s not in sessions
                  for p in [self._procs.get(s)] if p is not None}
        done = []
        shared = []
        killed_any = False
        for session in sessions:
            proc = self._procs.get(session)
            if proc is None:
                continue
            if (proc.pid, proc.created) in others:
                shared.append(session)
                continue
            starts = list(self._tool_wall.get(session, {}).values())
            try:
                killed = interrupt.interrupt(proc, starts, self.process_view, self.hook_images)
            except Exception:
                log.exception("立即中断出错")
                killed = None
            if killed is not None:
                done.append(session)
                killed_any |= bool(killed)
        if not done:
            log.info("立即中断：没有找到对应的进程，或进程和别的会话共用（会话 %s，共用 %s）", sessions, shared)
            self._speech.dismiss()
            # 有进程、只是和别的会话共用时说清楚原因；真的找不到进程时照旧
            self.say(self._pause_text("interrupt_shared_process" if shared else "interrupt_no_process"),
                     priority=Priority.MEDIUM, category="stop_requested")
            if scoped:
                if not self.state.paused:
                    self._held_said = self._held_seen = False
                for s in sessions:
                    self.hub.pause(s)
                self.state.paused = self.hub.is_paused
            elif not self.state.paused:
                self.hub.pause()
                self.state.paused = True
                self._held_said = self._held_seen = False
            self.sync()
            return
        self.hub.request_interrupt(done)
        self._interrupted.update(done)
        self._interrupt_waiting.update(done)
        self._end_pending.update(done)
        for session in done:
            self.state.end_session(session)
            self._tool_wall.pop(session, None)
        if scoped:
            for s in done:
                self.hub.resume(s)  # 只解除被中断的会话；在等的 hook 先看到中断标记，返回 stop
            if shared:
                # 和没选中的会话共用 CC 进程：不结束进程，退回“停下”
                log.info("立即中断：会话 %s 和别的会话共用进程，改为停下", shared)
                if not self.state.paused:
                    self._held_said = self._held_seen = False
                for s in shared:
                    self.hub.pause(s)
                self.state.paused = self.hub.is_paused
            if self.state.paused and not self.hub.is_paused:
                self._leave_pause()
        elif self.state.paused and not self.state.working_sessions(now):
            self.hub.resume()  # 在等的 hook 先看到中断标记，返回 stop
            self._leave_pause()
        self.state.menu_talk(now, "stop")
        if not self.state.save.bubble_muted:
            self._speech.dismiss()
            self.say(ui("interrupt_command_stopped" if killed_any else "interrupt_waiting"),
                     priority=Priority.HIGH, category="stop_requested")
        self.sync()

    # ------------------------------------------------------------ 遥控：这一轮结束后的继续
    def _mark_end_pending(self, session: Optional[str]) -> None:
        self._end_pending.add(session or "")

    def _remember_ended(self, session: Optional[str]) -> None:
        if session:
            self._ended = (session, self._procs.get(session))

    def ended_is_terminal(self) -> bool:
        return self._ended is not None and interrupt.is_terminal(self._ended[1])

    def continue_ended(self) -> None:
        """这一轮已经被结束后的“继续”：终端版替用户发一句“继续”，桌面端复制到剪贴板。"""
        ended = self._ended
        if ended is None or not self.hub.link_enabled:
            return
        ui = self.lines.ui
        text = ui("continue_text")
        if not interrupt.is_terminal(ended[1]):
            QGuiApplication.clipboard().setText(text)
            self._ended = None
            self._say_continue("continue_copied")
            return
        if self._continue_sending:
            return
        self._continue_sending = True
        self.continue_runner(ended[1], text, lambda result: self._on_continue_result(ended, result))

    def _on_continue_result(self, ended, result: dict) -> None:
        self._continue_sending = False
        reason = None if result.get("ok") is True else result.get("reason")
        log.info("发送“继续”：%s", reason or "ok")
        if reason in (None, "gone") and self._ended is ended:
            self._ended = None  # 发过了，或者那个终端已经没了
        key = {None: "continue_sent", "draft": "continue_draft", "dialog": "continue_dialog"}.get(
            reason, "continue_failed")
        self._say_continue(key)

    def _say_continue(self, key: str) -> None:
        if self.state.save.bubble_muted:
            return
        self._speech.dismiss()
        self.say(self.lines.ui(key), priority=Priority.HIGH, category="stop_requested")

    def _run_console_send(self, proc: interrupt.CCProcess, text: str, done: Callable[[dict], None]) -> None:
        """在单独的子进程里附着 CC 的控制台发送（见 shion/console_send.py），结果回到 GUI 线程。"""
        qp = QProcess(self)
        command = console_send_command(proc.pid, proc.created, text)
        qp.setProgram(command[0])
        qp.setArguments(command[1:])
        qp.setWorkingDirectory(str(ROOT))
        timer = QTimer(qp)
        timer.setSingleShot(True)
        timer.timeout.connect(qp.kill)
        finished = []

        def finish(*_):
            if finished:
                return
            finished.append(True)
            timer.stop()
            out = bytes(qp.readAllStandardOutput().data()).decode("utf-8", "replace").strip()
            try:
                result = json.loads(out.splitlines()[-1])
                result = result if isinstance(result, dict) else {"ok": False, "reason": "error"}
            except (ValueError, IndexError):
                result = {"ok": False, "reason": "error"}
            qp.deleteLater()
            done(result)

        qp.finished.connect(finish)
        qp.errorOccurred.connect(lambda err: finish() if err == QProcess.FailedToStart else None)
        timer.start(CONTINUE_SEND_TIMEOUT_MS)
        qp.start()

    # ------------------------------------------------------------ 遥控：同意 / 否决
    def _permission_texts(self, session: str | None) -> dict[str, str]:
        ui = self.lines.ui
        title = ("Claude · " if self.v2.core.enabled else "") + ui("permission_title")
        sessions = self.remote_sessions()
        if len(sessions) >= 2:
            label = self.session_labels(sessions).get(session, ui("task_board_source_claude_code"))
            title = ui("permission_title_session", title=title, session=label)
        return {
            "title": title, "allow": ui("permission_allow"), "deny": ui("permission_deny"),
            "more": ui("permission_more"), "expand": ui("permission_details"),
            "collapse": ui("permission_collapse"),
            "command_warning": ui("permission_command_warning"),
        }

    def _sync_permission(self) -> None:
        """把排队中的授权请求显示出来：一次一条，按到达顺序；没人轮询的过期请求清掉。"""
        queue = self.hub.permissions
        queue.expire()
        self._sync_work_waiting()
        pending = queue.pending()
        if self.state.stamina_level:
            self.sync()  # A permission panel must stand up immediately, including on a quota event.
        panel = self._perm_panel
        if not pending:
            if panel is not None and panel.isVisible():
                panel.hide_request()
            return
        if self._dialogue is not None:
            self._dialogue.hide()
        if self._connection_panel is not None:
            self._connection_panel.hide()
        if self._health_panel is not None:
            self._health_panel.hide()
        if panel is None:
            family = self.bubble.font_family if self.bubble is not None else "Consolas"
            panel = self._perm_panel = PermissionPanel(family, clock=self.window.monotonic_time)
            panel.decided.connect(self._on_permission_decided)
        head = pending[0]
        texts = self._permission_texts(head.session)
        summary = permission_summary(head.tool, head.detail, self.lines.ui)
        if panel.request_id != head.id:
            first = not panel.isVisible()
            panel.show_request(
                head.id, head.tool, head.detail, len(pending) - 1,
                texts, self.window.body_rect(), summary=summary,
            )
            if first:
                self.say_key("permission_request")
            self._bring_forward()
        else:
            panel.refresh_texts(texts, summary)
            panel.set_more(len(pending) - 1)

    def _on_permission_decided(self, rid: str, allow: bool) -> None:
        """用户点了面板上的按钮——这是 allow/deny 唯一的来源。"""
        session = next((r.session for r in self.hub.permissions.pending() if r.id == rid), None)
        if self.hub.permissions.decide(rid, allow):
            if not allow and session and self._work_motion is not None:
                self._work_motion.drop_latest(session)  # 否决后 CC 不会再发这个工具的结束事件
            weekly_count(self.state.save.weekly_stats, self._now(), "approvals" if allow else "denials")
            self.scheduler.mark_dirty(self._now())
            log.info("授权决定：%s", "同意" if allow else "否决")
        self._sync_permission()
        if self.v2.core.enabled:
            self.sync()
            self._sync_observation_hint()
        self._try_time_speech()

    def set_v2_scheduler_enabled(self, enabled: bool) -> None:
        """Explicit developer switch; no user configuration migration or hooks."""
        if type(enabled) is not bool:
            raise ValueError("scheduler switch must be boolean")
        if enabled and self.chatgpt is not None:
            enabled = self.v2.attach(self.chatgpt)
        self.v2.set_enabled(enabled)
        self.state.save.v2_scheduler_enabled = enabled
        self.scheduler.mark_dirty(self._now())
        self._sync_observation_hint()
        self.sync()

    def observe_v2(self, event) -> None:
        """GUI-thread adapter for validated metadata (also the isolated preview seam)."""
        if self.chatgpt is not None and self.v2.core.enabled:
            self.v2.attach(self.chatgpt)
        self.v2.observe(event)

    def _sync_observation_hint(self):
        pending = self.v2.pending_chatgpt() and (self.chatgpt is None or self.chatgpt.enabled)
        text = self.lines.ui("v2_chatgpt_permission") if pending else ""
        panel = self._perm_panel
        if panel is not None:
            panel.set_observation_hint(text if panel.isVisible() else "")
        if text and not (panel is not None and panel.isVisible()):
            if self._observation_hint is None:
                from shion.observation_hint import ObservationHint
                self._observation_hint = ObservationHint()
            self._observation_hint.present(text, self.window.body_rect())
        elif self._observation_hint is not None:
            self._observation_hint.hide()

    def feedback_good(self, sessions: Optional[list] = None) -> None:
        """sessions：送给哪些会话（“全部”= 点击那一刻的每个相关会话各一份）；None = 无归属（原行为）。"""
        self.react(self.state.feedback_good(self._now(), sessions))
        self.sync()
        self._try_time_speech()

    def open_bad_feedback(self, sessions: Optional[list] = None) -> None:
        """“有问题……”：弹出一行输入框，发送后加入反馈队列（sessions 同 feedback_good，在弹框时就定下）。"""
        self._bad_targets = list(sessions) if sessions else None
        self.window.stop_motion()
        if self._input_panel is None:
            family = self.bubble.font_family if self.bubble is not None else "Consolas"
            self._input_panel = InputPanel(family)
            self._input_panel.submitted.connect(self.feedback_bad)
        ui = self.lines.ui
        self._input_panel.open(
            ui("panel_bad_title"), ui("panel_send"), ui("panel_cancel"), self.window.body_rect()
        )

    def feedback_bad(self, text: str = "") -> None:
        targets, self._bad_targets = self._bad_targets, None
        self.react(self.state.feedback_bad(text, self._now(), targets))
        self.sync()
        self._try_time_speech()

    def take_feedback_text(self, session: Optional[str] = None) -> str:
        """取走反馈，合成要注入给 Claude 的文字（给 /feedback/take 用）；没有就返回空串。
        session：请求者的会话，只取给它的和无归属的；None（旧 hook）只取无归属的。"""
        items = self.state.take_feedback(self._now(), session=session)
        log.info("取走反馈：%d 条", len(items))
        if not items:
            return ""
        ui = self.lines.ui
        parts = []
        if any(i["kind"] == "good" for i in items):
            parts.append(ui("hook_praise"))
        for i in items:
            if i["kind"] == "bad":
                parts.append(ui("hook_bad", text=i["text"]) if i["text"] else ui("hook_bad_plain"))
        if not self.state.save.inject_praise:
            return ""
        self.say_key("feedback_sent")
        return "\n".join(parts)

    def dispose(self) -> None:
        """立刻在当前（GUI）线程销毁面板。测试收尾用：避免面板被别的线程里的垃圾回收销毁而崩溃。"""
        self.usage.close()
        if self._budget_editor is not None:
            self._budget_editor.reject()
        if self._weekly_window is not None:
            self._weekly_window.close()
            self._weekly_window.deleteLater()
            self._weekly_window = None
        self._foreground.stop()
        self.state.cancel_snack()
        for panel in (self._perm_panel, self._input_panel, self._dialogue, self._crumbs, self._connection_panel,
                      self._observation_hint, self._checkpoint, self._task_chips, self._health_panel):
            if panel is not None:
                panel.hide()
                panel.setParent(None)
                panel.deleteLater()
        self._perm_panel = self._input_panel = None
        self._dialogue = self._crumbs = None
        self._connection_panel = None
        self._observation_hint = None
        self._checkpoint = self._task_chips = None
        self._health_panel = None
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def quit(self) -> None:
        self.usage.close()
        if self._budget_editor is not None:
            self._budget_editor.reject()
        if self._task_chips is not None:
            self._task_chips.withdraw()
        if self._weekly_window is not None:
            self._weekly_window.hide()
        self._foreground.stop()
        self.window.stop_motion()
        self.state.cancel_snack()
        for panel in (self._dialogue, self._crumbs, self._connection_panel, self._observation_hint,
                      self._health_panel):
            if panel is not None:
                panel.hide()
        if self._perm_panel is not None:
            self._perm_panel.hide_request()
        try:
            self.scheduler.flush()  # 内部不抛异常；这里再兜一层，保证一定能退出
        except Exception:
            log.exception("退出时写存档失败")
        finally:
            self.quit_requested.emit()

    # ------------------------------------------------------------ 双击状态
    def _weekly_data(self):
        start = week_start(self._now().date()) - timedelta(days=7 if self._weekly_previous else 0)
        return weekly_report(start, self.state.save.weekly_stats, self.usage.data,
                             self.lines.lang, self.state.save.usage_enabled, today=self._now().date())

    def switch_weekly(self, previous):
        self._weekly_previous = bool(previous)
        if self._weekly_window is not None:
            self._weekly_window.update_report(self._weekly_data())

    def open_weekly(self, previous=True):
        self._weekly_previous = previous
        self._weekly_offer = None
        if self.state.save.usage_enabled:
            self.usage.request()
        if self._weekly_window is not None:
            self._weekly_window.close()
            self._weekly_window.deleteLater()
        self._weekly_window = WeeklyWindow(self._weekly_data(), self.state.save.weekly_branding,
                                           self.switch_weekly)
        set_topmost(self._weekly_window, self.state.save.always_on_top)
        self._weekly_window.show()
        position_dialog(self._weekly_window, self.window.body_rect())

    def _poll_usage(self, now):
        changed = self.usage.poll(self.state.save.usage_enabled, day=now.date(),
                                  working=self.hub.link_enabled and self.state.is_working(now))
        self.budget_policy.set_daily_reading(self.usage.daily_reading)
        if changed and self._weekly_window is not None and self._weekly_window.isVisible():
            self._weekly_window.update_report(self._weekly_data())

    def set_usage_enabled(self, enabled):
        self.state.save.usage_enabled = bool(enabled)
        if not enabled and self._budget_editor is not None:
            self._budget_editor.reject()
        self.scheduler.mark_dirty(self._now())
        if enabled:
            self.usage.request()
        self._poll_usage(self._now())
        if not enabled:
            self.hub.clear_daily_budgets()
            self._sync_pause()
        if self._weekly_window is not None:
            self._weekly_window.update_report(self._weekly_data())
        self.sync()

    def set_weekly_branding(self, enabled):
        self.state.save.weekly_branding = bool(enabled)
        self.scheduler.mark_dirty(self._now())
        if self._weekly_window is not None:
            self._weekly_window.branding = bool(enabled)
            self._weekly_window.update_report(self._weekly_data())

    def _try_weekly_notice(self, now):
        week = str(week_start(now.date()))
        if self._weekly_offer is not None and self.window.monotonic_time() >= self._speech.until:
            self._weekly_offer = None
        if (not self._weekly_started or self.state.save.connection_prompt == 'pending'
                or self._connection_waiting
                or self.state.save.weekly_announced == week or self._weekly_offer is not None
                or self._menu_open or self.hub.permissions.pending()
                or any(w is not None and w.isVisible() for w in
                       (self._input_panel, self._connection_panel, self._dialogue, self._weekly_window))
                or not self.state.can_idle(now)
                or self.window.monotonic_time() < self._speech.until):
            return
        if self.say_text(self.lines.ui("weekly_ready"), priority=Priority.LOW, category="weekly_ready"):
            self._weekly_offer = week
            self.state.save.weekly_announced = week
            self.scheduler.mark_dirty(now)
            self.state.menu_talk(now, "cheer")

    def _try_stamina_notice(self, now):
        pending = self.limits.pending
        state = self.state
        if (pending is None or not self.hub.link_enabled or self._menu_open
                or state._dragging or state.save.fixed_expression or state.eating
                or state.paused or state.is_working(now) or state.observed_working
                or state._is_asleep(now)
                or (state._manual and now < state._manual[1]) or (state._temp and now < state._temp[1])
                or any(w is not None and w.isVisible() for w in self._dialog_windows())
                or self.hub.permissions.pending() or self.hub.is_holding
                or (self.v2.core.enabled and self.v2.display and self.v2.display.priority < 5)):
            return
        level = pending[0]
        key = (('stamina_revive' if self.limits.reviving else 'stamina_ready'),
               'stamina_yawn', 'stamina_desk', 'stamina_down')[level]
        if self.say_text(self.lines.ui(key), priority=Priority.LOW, category='stamina'):
            self.limits.acknowledge()
            self.state.save.stamina_announced = self.limits.records(now.timestamp())
            self.scheduler.mark_dirty(now)
            if level == 0 and self.limits.reviving:
                self.window.jump()
            elif level == 1:
                state.idle_expression('yawn', now)
            self.sync()

    def status_text(self, now: Optional[datetime] = None) -> str:
        now = now or self._now()
        self.state._roll_stats(now)
        save = self.state.save
        together = now - (save.first_run or now)
        days, hours = together.days, together.seconds // 3600
        ui = self.lines.ui
        if days:
            span = ui("span_days", days=days, hours=hours)
        elif hours:
            span = ui("span_hours", hours=hours, minutes=together.seconds % 3600 // 60)
        else:
            span = ui("span_minutes", minutes=together.seconds // 60)
        text = ui(
            "status", span=span, pats=save.stats["pats"],
            tasks=save.stats["claude_tasks"], affection=save.affection,
        )
        level, rules = self.state.affection_level, self.state.affection
        if rules is not None:
            item = rules.levels[level - 1]
            progress = ui("affection_max") if level == len(rules.levels) else ui(
                "affection_progress", current=save.affection - item.threshold,
                target=rules.levels[level].threshold - item.threshold)
            remaining = self.state.affection_remaining(now, (i.id for i in self.menu_content.visible("talks", level)))
            text += "\n" + ui("affection_status", level=level, name=localized(item.name, self.lines.lang),
                               progress=progress, remaining=remaining)
        if save.fixed_expression:
            text += "\n" + ui("expression_fixed")
        text += "\n" + self.connection_status_text()
        parts = []
        if self.hub.link_enabled:
            five = self.limits.values(now.timestamp())['five_hour']
            if five is not None:
                parts.append(ui('quota_five_hour', value=f'{five:g}'))
            seven = self.seven_day_text(now)
            if seven:
                parts.append(seven)
        if parts:
            text += '\n' + ' · '.join(parts)
        if self.chatgpt is not None:
            text += "\n" + self.chatgpt.status(ui)
        if self.v2.core.enabled:
            text += "\n" + self.v2.text(ui)
        return text

    def seven_day_text(self, now: datetime) -> str:
        """7 天额度最后已知值；未过 resets_at 才显示，超过 5 分钟附上是多久前收到的。"""
        last = clean_last(self.state.save.seven_day_last)
        stamp = now.timestamp()
        if not last or last['resets_at'] <= stamp:
            return ""
        ui, value = self.lines.ui, f"{last['value']:g}"
        age = max(0, int(stamp - last['at']) // 60)
        if age < 5:
            return ui('quota_seven_day', value=value)
        if age < 60:
            text = ui('age_minutes', n=age)
        elif age < 48 * 60:
            text = ui('age_hours', n=age // 60)
        else:
            text = ui('age_days', n=age // 1440)
        return ui('quota_seven_day_aged', value=value, age=text)

    def _show_status(self) -> None:
        text = self.status_text()
        recent = self.activity.recent_lines(self.lines.ui, self.state.save.privacy_mode)
        if recent:
            text += "\n" + self.lines.ui("recent_header") + "\n" + "\n".join(recent)
        self.say(text)
        self._try_time_speech()

    # ------------------------------------------------------------ 连接与自启
    def connection_status_text(self) -> str:
        result = self.connection.inspect()
        text = self.lines.ui("connection_status", state=self.lines.ui("connection_" + result.state))
        if result.detail:
            text += "\n" + result.detail
        return text

    def _connection_conflict(self) -> bool:
        try:
            return getattr(self.connection.inspect(), "reason", "") == "conflict"
        except Exception:
            return False

    def _connection_texts(self) -> dict[str, str]:
        ui = self.lines.ui
        # 在路径分隔符后允许换行，窄屏上长路径不会把面板撑出屏幕。
        path = str(self.connection.user).replace("\\", "\\\u200b").replace("/", "/\u200b")
        if self._connection_conflict():
            # 一键重连一定会被拒绝：说清楚怎么处理，不给“连接”按钮
            return {"title": ui("connection_title"), "body": ui("connection_conflict_explain", path=path),
                    "connect": "", "later": ui("connection_ok")}
        if self._connection_reconnect and not self._connection_onboarding:
            return {"title": ui("connection_title"), "body": ui("connection_reconnect_explain", path=path),
                    "connect": ui("connection_reconnect"), "later": ui("connection_later")}
        return {"title": ui("connection_title"), "body": ui("connection_explain", path=path),
                "connect": ui("connection_accept"),
                "later": ui("connection_later" if self._connection_onboarding else "panel_cancel")}

    def manage_desktop_chat(self, remove=False):
        ui = self.lines.ui
        title = ui("connection_title")
        try:
            if remove:
                if QMessageBox.question(self.window, title, ui("desktop_confirm_remove"),
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                try:
                    self.desktop_connection.disconnect()
                except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
                    # 只记异常类型，不记配置内容。回执留着会让菜单永远停在“断开”，所以给一个放弃回执的出口。
                    log.warning("断开聊天连接失败：%s", type(exc).__name__)
                    if QMessageBox.question(self.window, title, ui("desktop_forget"),
                                            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                        self.desktop_connection.forget()
                        QMessageBox.information(self.window, title, ui("desktop_forgotten"))
                    return
            else:
                paths = candidates()
                QMessageBox.information(self.window, title, ui("desktop_choose"))
                initial = str(paths[0]) if len(paths) == 1 else ""
                selected, _ = QFileDialog.getOpenFileName(self.window, title, initial, CONFIG_NAME)
                if not selected:
                    return
                self.desktop_connection.connect(Path(selected))
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
            log.warning("聊天连接配置未能更新：%s", type(exc).__name__)  # 只记类型，不记配置内容
            QMessageBox.warning(self.window, title, ui("desktop_error"))
            return
        QMessageBox.information(self.window, title, ui("desktop_restart"))

    def copy_desktop_preference(self):
        QGuiApplication.clipboard().setText(self.lines.ui("desktop_preference"))
        self.say_text(self.lines.ui("desktop_copied"), priority=Priority.MEDIUM)

    def open_connection(self, *, onboarding: bool = False) -> None:
        self._connection_onboarding = onboarding or self.state.save.connection_prompt == "pending"
        self._connection_waiting = True
        if self._connection_panel is None:
            family = self.bubble.font_family if self.bubble is not None else "Consolas"
            self._connection_panel = ConnectionPanel(family, clock=self.window.monotonic_time)
            self._connection_panel.selected.connect(self._connection_selected)
        if not self.hub.permissions.pending():
            if self._health_panel is not None:
                self._health_panel.hide()  # 两个置顶面板位置一样，不叠着放
            self._connection_panel.open(self._connection_texts(), self.window.body_rect())

    def _sync_connection_prompt(self) -> None:
        panel = self._connection_panel
        if self.hub.permissions.pending() or self._menu_open:
            return
        if self._speech.until > self.window.monotonic_time():
            return
        if any(p is not None and p.isVisible()
               for p in (self._dialogue, self._input_panel, self._about, self._health_panel)):
            return
        if ((self.state.save.connection_prompt == "pending" or self._connection_waiting)
                and (panel is None or not panel.isVisible())):
            self.open_connection(onboarding=self._connection_onboarding)

    def _connection_selected(self, connect: bool) -> None:
        if self._connection_onboarding:
            self.state.save.connection_prompt = "connect" if connect else "later"
            self.scheduler.mark_dirty(self._now())
            self.scheduler.flush()
        self._connection_onboarding = False
        self._connection_waiting = False
        self._connection_reconnect = False
        ok = False
        if connect:
            try:
                result = self.connection.connect(self.lines.lang)
                message = self.lines.ui("connection_success")
                if result.backups:
                    message += "\n" + self.lines.ui("connection_backups", paths="\n".join(map(str, result.backups)))
                self.say(message, priority=Priority.HIGH, category="connection")
                ok = True
            except (ValueError, OSError) as exc:
                self.say(self.lines.ui("connection_failed", error=str(exc)), priority=Priority.HIGH, category="connection")
        if self._health_return:
            self._health_return = False
            self.open_health()
        else:
            self.refresh_health()
            if ok and not self._health_auto_done:
                self._health_auto_done = True
                self._auto_health_check()

    def reconnect(self) -> None:
        """菜单里的一键重新连接：和面板里点“重新连接”一样（合并写入、有备份）。"""
        if self._connection_panel is not None:
            self._connection_panel.hide()
        self._connection_selected(True)

    def disconnect(self) -> None:
        try:
            result = self.connection.disconnect()
            message = self.lines.ui("connection_removed")
            if getattr(result, "kept_statusline", False):
                message += "\n" + self.lines.ui("connection_statusline_kept")
            self.say(message, priority=Priority.HIGH, category="connection")
            self._cancel_connection_prompt()
        except (ValueError, OSError) as exc:
            self.say(self.lines.ui("connection_failed", error=str(exc)), priority=Priority.HIGH, category="connection")
        self.refresh_health()

    def _cancel_connection_prompt(self) -> None:
        """用户刚移除了连接：排队中或开着的连接 / 重连面板一并撤掉，免得随手一点又写回去。"""
        if self.state.save.connection_prompt == "pending":
            self.state.save.connection_prompt = "later"
            self.scheduler.mark_dirty(self._now())
            self.scheduler.flush()
        self._connection_onboarding = False
        self._connection_waiting = False
        self._connection_reconnect = False
        self._health_return = False
        if self._connection_panel is not None:
            self._connection_panel.hide()

    def set_startup(self, enabled: bool) -> None:
        try:
            self.startup.set_enabled(enabled)
        except (ValueError, OSError) as exc:
            self.say(self.lines.ui("startup_failed", error=str(exc)), priority=Priority.HIGH, category="startup")
        self.refresh_health()

    # ------------------------------------------------------------ 连接体检（3.4，只读）
    def health_inputs(self) -> HealthInputs:
        """现场采一份体检输入。只读：读配置、读注册表、看本进程的服务对象；不写文件、不联网。"""
        now = self._now().timestamp()
        claude_reason = ""
        try:
            claude = self.connection.inspect()
            claude_state, claude_detail = claude.state, claude.detail
            claude_reason = getattr(claude, "reason", "")
        except Exception as exc:  # 体检本身不能因为读配置出错而打不开
            claude_state, claude_detail = "error", str(exc)
        try:
            startup_state, startup_error = self.startup.inspect(), ""
        except OSError as exc:
            startup_state, startup_error = "error", str(exc)
        chatgpt_state = chatgpt_port = chatgpt_listening = None
        if self.chatgpt is not None:
            chatgpt_state = self.chatgpt.connection_state()
            observer = getattr(self.chatgpt, "server", None)
            if observer is not None:
                chatgpt_port = observer.server.server_address[1]
                chatgpt_listening = observer.thread.is_alive()
            elif chatgpt_state == "installed":
                chatgpt_listening = False
        server = self.link_server
        if server is not None:
            listening = server._httpd is not None and server._thread is not None and server._thread.is_alive()
            port = server.port
        else:
            listening, port = self.link_status == "ok", self.link_port
        stamina_at = self._last_limits_at
        if stamina_at is None:
            stamina_at = clean_last(self.state.save.seven_day_last).get("at")
        return HealthInputs(
            now=now, claude_state=claude_state, claude_detail=claude_detail, claude_reason=claude_reason,
            link_enabled=self.hub.link_enabled,
            last_cc_event=self._last_cc_event_at, chat_configured=self.desktop_connection.receipt.exists(),
            last_chat_event=self._last_chat_event_at, chatgpt_state=chatgpt_state,
            chatgpt_listening=chatgpt_listening, chatgpt_port=chatgpt_port, link_port=port,
            link_status=self.link_status, link_listening=listening, stamina_at=stamina_at,
            startup_state=startup_state, startup_error=startup_error)

    def health_items(self) -> list[HealthItem]:
        return run_checks(self.health_inputs(), self.lines.ui)

    def _health_texts(self) -> dict[str, str]:
        ui = self.lines.ui
        return {"title": ui("health_title"), "recheck": ui("health_recheck"), "close": ui("health_close")}

    def open_health(self) -> None:
        """打开（或刷新）体检面板：每次都现场检查一次。"""
        self._health_offer = False
        self._health_return = False
        if self._connection_panel is not None and self._connection_panel.isVisible():
            self._connection_panel.hide()  # 还没选的提示等体检面板关掉再弹
        if self._health_panel is None:
            from shion.health_ui import HealthPanel
            family = self.bubble.font_family if self.bubble is not None else "Consolas"
            self._health_panel = HealthPanel(family, clock=self.window.monotonic_time)
            self._health_panel.action_clicked.connect(self._health_action)
            self._health_panel.recheck_clicked.connect(self.refresh_health)
        self._health_panel.show_items(self.health_items(), self._health_texts())
        self._health_panel.follow(self.window.body_rect())
        self._health_panel.show()

    def refresh_health(self) -> None:
        if self._health_panel is not None and self._health_panel.isVisible():
            self._health_panel.show_items(self.health_items(), self._health_texts())
            self._health_panel.follow(self.window.body_rect())

    def _health_action(self, action: str) -> None:
        """面板上用户点的按钮。只走现有代码：连接面板、一键重新连接、连接聊天、开机自启。"""
        if action == ACT_CONNECT:
            # 未连接：走现有的连接说明面板（先说明要改哪个文件），选完回到体检面板
            self._health_panel.hide()
            self.open_connection()
            self._health_return = True
            self._connection_panel.hold(ARM_DELAY)  # 双击体检里的“连接”不能直接确认写配置
            return
        if action == ACT_RECONNECT:
            self._health_return = True
            self.reconnect()
            return
        if action == ACT_CHAT_CONNECT:
            # 现有流程会弹文件选择框；先让开，免得置顶面板挡住它
            self._health_panel.hide()
            self.manage_desktop_chat()
            self.open_health()
            return
        if action in (ACT_STARTUP_ON, ACT_STARTUP_OFF):
            self.set_startup(action == ACT_STARTUP_ON)

    def _auto_health_check(self) -> None:
        """第一次连接成功后体检一次：全部正常不打扰；有 ⚠️ / ❌ 等气泡空出来再说一句，点诗音打开面板。"""
        found = problems(self.health_items())
        self._health_notice = len(found) if found else None

    def _try_health_notice(self) -> None:
        if self._health_offer and self.window.monotonic_time() >= self._speech.until:
            self._health_offer = False
        if (self._health_notice is None or self._menu_open or self.hub.permissions.pending()
                or self.window.monotonic_time() < self._speech.until):
            return
        count, self._health_notice = self._health_notice, None
        if self._health_panel is not None and self._health_panel.isVisible():
            return
        if self.say_text(self.lines.ui("health_notice", count=count), priority=Priority.MEDIUM,
                         category="health"):
            self._health_offer = True

    # ------------------------------------------------------------ 菜单
    def _mouth_anchor(self) -> QPoint:
        return self.window.mouth_anchor()

    def open_dialogue(self) -> None:
        if self.hub.permissions.pending():
            return
        self.window.stop_motion()
        self._idle.next_at = None
        if self._dialogue is None:
            family = self.bubble.font_family if self.bubble is not None else "Consolas"
            self._dialogue = DialoguePanel(self.menu_content, self.lines, family)
            self._dialogue.chosen.connect(self.choose_dialogue)
        self._dialogue.level = self.state.affection_level
        self._dialogue.open(self.window.body_rect(), busy=self.state.eating)

    def choose_dialogue(self, kind: str, ident: str) -> None:
        if kind not in ("snacks", "talks"):
            return
        item = self.menu_content.find(kind, ident)
        if item is None or item not in self.menu_content.visible(kind, self.state.affection_level):
            return
        now = self._now()
        if kind == "snacks":
            if self.state.eating:
                return
            if not self.state.start_snack(now):
                self.state.menu_talk(now)
                self.say_text(localized(self.menu_content.full, self.lines.lang),
                              priority=Priority.MEDIUM, category="snack_full")
                self.sync()
                return
            self.window.stop_motion()
            if self._crumbs is None:
                self._crumbs = CrumbOverlay(clock=self.window.monotonic_time, autostart=self._autostart)
                set_topmost(self._crumbs, self.state.save.always_on_top)
            self._crumbs.start(self._mouth_anchor(), self.state.save.window["height"],
                               self.state.config.eating_for.total_seconds())
            self.window.start_chewing(self.state.config.eating_for.total_seconds())
        response = item.responses[0]
        if not self.state.save.bubble_muted and self._speech.allows(
                self.window.monotonic_time(), Priority.MEDIUM, "dialogue"):
            response = self.menu_content.pick(kind, item, self.lines.lang)
            self.say_text(localized(response.text, self.lines.lang), priority=Priority.MEDIUM, category="dialogue")
        if kind == "talks":
            self.state.menu_talk(now, response.expression, sleep=item.action == "sleep")
            self.react(self.state.gain_affection("talk", now, item.id))
        self.sync()
        self._try_time_speech()

    def build_menu(self) -> QMenu:
        menu = QMenu()
        menu.setToolTipsVisible(True)  # QMenu 默认不显示 tooltip；ChatGPT 状态全文要靠它
        ui = self.lines.ui
        menu.addAction(ui("menu_talk")).triggered.connect(self.open_dialogue)
        remote_menu = menu.addMenu(ui("menu_remote"))
        sessions = self.remote_sessions() if self.hub.link_enabled else []
        if len(sessions) >= 2:
            self._build_remote_multi(remote_menu, sessions)
        else:
            self._build_remote_single(remote_menu)
        enabled = self.hub.link_enabled and self._has_active_cc()
        remote_menu.setEnabled(enabled)
        if not enabled:
            hint = ui("remote_cc_only_hint")
            remote_menu.menuAction().setToolTip(hint)
            remote_menu.setToolTipsVisible(True)
            for action in remote_menu.actions():
                action.setEnabled(False)
                action.setToolTip(hint)
        self._build_rest_of_menu(menu)
        return menu

    def _build_remote_single(self, remote_menu: QMenu) -> None:
        """单会话结构（停下是 CC 全局暂停，反馈无归属）；无 CC 活动时由 build_menu 整组禁用。"""
        ui = self.lines.ui
        if self.state.paused:
            remote_menu.addAction(ui("menu_resume")).triggered.connect(lambda: self.resume_work())
        else:
            if self._ended is not None:  # 这一轮已经结束：终端发送“继续”，桌面端复制
                label = ui("menu_continue_send") if self.ended_is_terminal() else ui("menu_resume")
                act = remote_menu.addAction(label)
                act.setEnabled(not self._continue_sending)
                act.triggered.connect(self.continue_ended)
            remote_menu.addAction(ui("menu_stop")).triggered.connect(lambda: self.stop_work())
        interrupt_action = remote_menu.addAction(ui("menu_interrupt"))
        interrupt_action.setEnabled(self.can_interrupt())
        interrupt_action.triggered.connect(lambda: self.interrupt_work())
        remote_menu.addAction(ui("menu_good")).triggered.connect(lambda: self.feedback_good())
        remote_menu.addAction(ui("menu_bad")).triggered.connect(lambda: self.open_bad_feedback())

    def _build_remote_multi(self, remote_menu: QMenu, sessions: list[str]) -> None:
        """2 个及以上相关会话：每个按钮各自成子菜单，列出各会话，最后一项“全部”；只有一个对象的按钮直接生效。"""
        ui = self.lines.ui
        labels = self.session_labels(sessions)
        now = self._now()
        working = set(self.state.working_sessions(now))
        paused = [s for s in sessions if self.hub.is_session_paused(s)]
        if paused:
            self._targets_item(remote_menu, ui("menu_resume"), paused, labels,
                               lambda s: self.resume_work(s), lambda: self.resume_work())
        else:
            if self._ended is not None:  # 只记最近一个会话：一个对象，直接一项
                label = ui("menu_continue_send") if self.ended_is_terminal() else ui("menu_resume")
                act = remote_menu.addAction(label)
                act.setEnabled(not self._continue_sending)
                act.triggered.connect(self.continue_ended)
        if not self.hub.is_global_paused:
            self._targets_item(remote_menu, ui("menu_stop"), sessions, labels,
                               lambda s: self.stop_work(s), lambda: self.stop_all(sessions),
                               enabled=lambda s: not self.hub.is_session_manually_paused(s))
        busy = [s for s in sessions if s in working]
        if busy:
            self._targets_item(remote_menu, ui("menu_interrupt"), sessions, labels,
                               lambda s: self.interrupt_work([s]), lambda: self.interrupt_work(),
                               enabled=lambda s: s in working)
        else:
            remote_menu.addAction(ui("menu_interrupt")).setEnabled(False)  # 同原来：没有工作中的会话时置灰
        self._targets_item(remote_menu, ui("menu_good"), sessions, labels,
                           lambda s: self.feedback_good([s]), lambda: self.feedback_good(list(sessions)))
        self._targets_item(remote_menu, ui("menu_bad"), sessions, labels,
                           lambda s: self.open_bad_feedback([s]), lambda: self.open_bad_feedback(list(sessions)))

    def _targets_item(self, parent: QMenu, label: str, targets: list[str], labels: dict[str, str],
                      one: Callable[[str], None], everyone: Callable[[], None],
                      enabled: Optional[Callable[[str], bool]] = None) -> None:
        """目标只有一个：直接一项，作用于它；多个：子菜单（各会话 + 分隔线 + “全部”）。"""
        if len(targets) == 1:
            s = targets[0]
            act = parent.addAction(label)
            act.setEnabled(enabled is None or enabled(s))
            act.triggered.connect(lambda _=False, s=s: one(s))
            return
        sub = parent.addMenu(label)
        sub.setToolTipsVisible(True)
        for s in targets:
            full = labels.get(s, s)
            act = sub.addAction(sub.fontMetrics().elidedText(full, Qt.ElideRight, LABEL_W))
            act.setToolTip(full)  # 截断后的全文（子菜单已开 setToolTipsVisible）
            act.setEnabled(enabled is None or enabled(s))
            act.triggered.connect(lambda _=False, s=s: one(s))
        sub.addSeparator()
        sub.addAction(self.lines.ui("menu_all")).triggered.connect(lambda _=False: everyone())

    def _build_rest_of_menu(self, menu: QMenu) -> None:
        ui = self.lines.ui
        pet_menu = menu.addMenu(ui("menu_pet"))
        expression_menu = pet_menu.addMenu(ui("menu_expression"))
        expression_group = QActionGroup(expression_menu)
        expression_group.setExclusive(True)
        cur_expression = self.state.current(self._now())
        for name in EXPRESSIONS:
            act = expression_menu.addAction(ui("expression_" + name))
            act.setCheckable(True)
            act.setChecked(name == cur_expression)
            expression_group.addAction(act)
            act.triggered.connect(lambda _=False, n=name: self.select_expression(n))
        expression_menu.addSeparator()
        fixed = expression_menu.addAction(ui("menu_fix_expression"))
        fixed.setCheckable(True)
        fixed.setChecked(bool(self.state.save.fixed_expression))
        fixed.triggered.connect(self.fix_expression)
        expression_menu.addAction(ui("menu_auto_expression")).triggered.connect(lambda: self.fix_expression(False))

        activity_menu = pet_menu.addMenu(ui("menu_activity"))
        activity_group = QActionGroup(activity_menu)
        activity_group.setExclusive(True)
        for level in ACTIVITY_LEVELS:
            act = activity_menu.addAction(ui("activity_" + level))
            act.setCheckable(True)
            act.setChecked(level == self.state.save.activity_level)
            activity_group.addAction(act)
            act.triggered.connect(lambda _=False, lv=level: self.set_activity(lv))

        action_menu = pet_menu.addMenu(ui("menu_action"))
        for name in ("jump", "bed", "desk"):
            action_menu.addAction(ui("action_" + name)).triggered.connect(lambda _=False, n=name: self.do_action(n))

        size_menu = pet_menu.addMenu(ui("menu_size"))
        group = QActionGroup(size_menu)
        group.setExclusive(True)
        cur = self.state.save.window.get("height", 200)
        for h in SIZES:
            act = size_menu.addAction(str(h))
            act.setCheckable(True)
            act.setChecked(h == cur)
            group.addAction(act)
            act.triggered.connect(lambda _=False, h=h: self.set_size(h))

        pet_menu.addSeparator()
        topmost = pet_menu.addAction(ui("menu_always_on_top"))
        topmost.setCheckable(True)
        topmost.setChecked(self.state.save.always_on_top)
        topmost.triggered.connect(self.set_always_on_top)

        release = pet_menu.addAction(ui("menu_release_to_taskbar"))
        release.setCheckable(True)
        release.setChecked(self.state.save.release_to_taskbar)
        release.triggered.connect(self.set_release_to_taskbar)

        mute = menu.addAction(ui("menu_mute"))
        mute.setCheckable(True)
        mute.setChecked(self.state.save.bubble_muted)
        mute.triggered.connect(self.set_muted)

        privacy = menu.addAction(ui("menu_privacy"))
        privacy.setCheckable(True)
        privacy.setChecked(self.state.save.privacy_mode)
        privacy.triggered.connect(self.set_privacy)

        menu.addSeparator()
        connection = self.connection.inspect()
        claude_state = ui("connection_" + connection.state)
        claude_activity = ui("activity_link_" + self.claude_activity())

        def status_row(name: str, state: str, activity: Optional[str], tooltip: str = "") -> None:
            """顶层每个提供方一行：名称：连接 · 活动（activity 为 None 时只有“名称：连接”）。截断到 240，全文在 tooltip。"""
            full = (ui("menu_link_status_bare", name=name, state=state) if activity is None else
                    ui("menu_link_status", name=name, state=state, activity=activity))
            row = menu.addAction(menu.fontMetrics().elidedText(full, Qt.ElideRight, 240))
            row.setEnabled(False)
            tip = "\n".join(t for t in (full if row.text() != full else "", tooltip) if t)
            if tip:
                row.setToolTip(tip)

        status_row(ui("menu_claude"), claude_state, claude_activity)
        if self.v2.core.enabled:
            full_status = self.v2.text(ui)
            v2_status_action = menu.addAction(menu.fontMetrics().elidedText(full_status, Qt.ElideRight, 240))
            v2_status_action.setToolTip(full_status)
            v2_status_action.setEnabled(False)
        if self.chatgpt is not None:
            chat_code = self.chatgpt.connection_state()
            chat_state = ui("link_state_" + chat_code)
            chat_activity, chat_hint = self.chatgpt.activity(ui)
            # 未安装：顶层只写“ChatGPT：未安装”，不带活动轮次；原来的多行全文仍在 tooltip
            status_row(ui("menu_chatgpt"), chat_state, None if chat_code == "not_installed" else chat_activity,
                       self.chatgpt.status(ui))

        def provider_menu(name: str, state: str, activity: str, hint: Optional[str]) -> QMenu:
            """两边子菜单同一套结构：连接行、活动行，然后三个操作项。"""
            sub = ai_menu.addMenu(name)
            sub.setToolTipsVisible(True)  # 连接详情 / 被截断的状态行全文
            for text, tip in ((ui("menu_link_connection", state=state), None),
                              (ui("menu_link_activity", state=activity), hint)):
                shown = sub.fontMetrics().elidedText(text, Qt.ElideRight, 360)
                row = sub.addAction(shown)
                row.setEnabled(False)
                tip = "\n".join(t for t in (text if shown != text else "", tip or "") if t)
                if tip:
                    row.setToolTip(tip)
            sub.addSeparator()
            return sub

        ai_menu = menu.addMenu(ui("menu_ai"))
        ai_menu.setToolTipsVisible(True)  # 连接详情
        claude_menu = provider_menu(ui("menu_claude"), claude_state, claude_activity, None)
        if connection.state == "stale" and getattr(connection, "reason", "") != "conflict":
            claude_menu.addAction(ui("connection_reconnect")).triggered.connect(self.reconnect)  # 一键修复
        connection_actions = [claude_menu.addAction(ui("link_manage"))]
        connection_actions[-1].triggered.connect(lambda: self.open_connection())
        claude_menu.addAction(ui("link_disable" if self.hub.link_enabled else "link_enable")).triggered.connect(
            self.toggle_claude_link)
        if connection.state in ("connected", "stale", "error"):
            connection_actions.append(claude_menu.addAction(ui("link_remove")))
            connection_actions[-1].triggered.connect(self.disconnect)
        if connection.detail:  # 原来挂在“连接/断开”里最后添加的一项上，重排后仍挂在它
            connection_actions[-1].setToolTip(connection.detail)
        if self.chatgpt is not None:
            from shion.chatgpt import review_connection
            chat = provider_menu(ui("menu_chatgpt"), chat_state, chat_activity, chat_hint)
            chat.addAction(ui("link_manage")).triggered.connect(lambda: review_connection(self))
            chat.addAction(ui("link_disable" if self.chatgpt.enabled else "link_enable")).triggered.connect(self.toggle_chatgpt)
            chat.addAction(ui("link_remove")).triggered.connect(lambda: review_connection(self, True))

        desktop = ai_menu.addMenu(ui("desktop_menu"))
        if self.desktop_connection.receipt.exists():
            desktop.addAction(ui("desktop_remove")).triggered.connect(lambda: self.manage_desktop_chat(True))
        else:
            desktop.addAction(ui("desktop_connect")).triggered.connect(lambda: self.manage_desktop_chat())
        desktop.addAction(ui("desktop_copy")).triggered.connect(self.copy_desktop_preference)
        ai_menu.addSeparator()
        ai_menu.addAction(ui("health_menu")).triggered.connect(self.open_health)

        self._add_settings_menu(menu)

        menu.addAction(ui("weekly_report")).triggered.connect(lambda: self.open_weekly(True))
        menu.addSeparator()
        menu.addAction(ui("menu_about")).triggered.connect(self.show_about)
        menu.addAction(ui("menu_quit")).triggered.connect(self.quit)
        return menu

    def _add_settings_menu(self, menu: QMenu) -> None:
        ui = self.lines.ui
        settings_menu = menu.addMenu(ui("menu_settings"))
        settings_menu.setToolTipsVisible(True)  # 开机自启错误
        chips = settings_menu.addAction(ui("menu_show_task_chips"))
        chips.setCheckable(True)
        chips.setChecked(self.state.save.show_task_chips)
        chips.triggered.connect(self.set_show_task_chips)
        motion = settings_menu.addAction(ui("menu_work_motion"))
        motion.setCheckable(True)
        motion.setChecked(self.state.save.work_motion)
        motion.triggered.connect(self.set_work_motion_enabled)
        lang_menu = settings_menu.addMenu(ui("menu_language"))
        lang_group = QActionGroup(lang_menu)
        lang_group.setExclusive(True)
        for code, name in self.lines.available_languages():
            act = lang_menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(code == self.lines.lang)
            lang_group.addAction(act)
            act.triggered.connect(lambda _=False, c=code: self.set_language(c))

        auto = settings_menu.addAction(ui("menu_autostart"))
        auto.setCheckable(True)
        try:
            startup = self.startup.inspect()
            auto.setChecked(startup == "enabled")
            if startup == "stale":
                auto.setText(ui("menu_autostart_stale"))
        except OSError as exc:
            auto.setEnabled(False)
            auto.setToolTip(ui("startup_failed", error=str(exc)))
        auto.triggered.connect(self.set_startup)

        usage = settings_menu.addAction(ui("weekly_usage"))
        usage.setCheckable(True)
        usage.setChecked(self.state.save.usage_enabled)
        usage.triggered.connect(self.set_usage_enabled)
        default = settings_menu.addMenu(ui("budget_default"))
        hint = "" if self.state.save.usage_enabled else ui("budget_usage_required")
        default.menuAction().setEnabled(not hint)
        default.menuAction().setToolTip(hint)
        add_budget_choices(default, ui, self.state.save.task_budget_default, self.set_default_budget,
                           self._edit_budget, unlimited_first=True, disabled_hint=hint)
        settings_menu.addAction(ui("budget_default_note")).setEnabled(False)
        daily = settings_menu.addMenu(ui("budget_daily"))
        daily.menuAction().setEnabled(not hint)
        daily.menuAction().setToolTip(hint)
        add_budget_choices(daily, ui, self.state.save.daily_budget_default, self.set_daily_budget,
                           lambda: self._edit_budget(daily=True), tiers=DAILY_BUDGET_TIERS, disabled_hint=hint)
        settings_menu.addAction(ui("budget_daily_note")).setEnabled(False)
        if hint:
            settings_menu.addAction(hint).setEnabled(False)
        branding = settings_menu.addAction(ui("weekly_branding"))
        branding.setCheckable(True)
        branding.setChecked(self.state.save.weekly_branding)
        branding.triggered.connect(self.set_weekly_branding)

    def claude_activity(self) -> str:
        """菜单“活动”行：off / stopped / permission / working / idle（都来自诗音自己的状态）。"""
        if not self.hub.link_enabled:
            return "off"
        if self.state.paused:
            return "stopped"
        if self.hub.permissions.pending():
            return "permission"
        return "working" if self.state.is_working(self._now()) else "idle"

    def toggle_claude_link(self) -> None:
        """临时关闭 / 重新开启和 Claude Code 的联动。关闭时诗音表现得像没开：hook 照常调用但拿不到任何决定。"""
        enabled = not self.hub.link_enabled
        self.state.save.claude_link_enabled = enabled
        self.scheduler.mark_dirty(self._now())
        self.scheduler.flush()
        self.hub.set_link_enabled(enabled)  # 关闭：撤回授权、放行停下等待的 hook、清掉暂停和中断
        if not enabled:
            self.limits.clear()
            self._leave_pause()
            self._interrupt_waiting.clear()
            self._interrupted.clear()
            self._end_pending.clear()
            self._ended = None
            self._procs.clear()
            self._tool_wall.clear()
            self.state.reset_claude()
            self._sync_permission()  # 收起授权面板
        self.sync()  # 两个方向都从空闲开始；关闭期间的事件不补播

    def toggle_chatgpt(self):
        if self.chatgpt is not None:
            try:
                self.chatgpt.toggle()
                self._sync_observed_working()
                self.sync()
            except (OSError, ValueError) as exc:
                self.say(self.lines.ui("chatgpt_config_error", error=str(exc)))

    def show_menu(self, pos: QPoint) -> None:
        self._idle.next_at = None
        # 浏览/取消菜单不算交互，只有选中具体操作才改变状态或动作。
        menu = self.build_menu()
        self._menu_open = True
        try:
            menu.exec(pos)
        finally:
            self._menu_open = False
            menu.deleteLater()

    def show_about(self) -> None:
        box = self._about = QMessageBox(self.window)
        box.setWindowTitle(self.lines.ui("about_title"))
        box.setText(self.lines.ui("about_body", version=__version__))
        box.setTextFormat(Qt.PlainText)
        box.setStandardButtons(QMessageBox.Ok)
        box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        # exec 内布局完成后再按实际原生边框定位，避免系统默认居中盖住诗音。
        QTimer.singleShot(0, lambda: position_dialog(box, self.window.body_rect()))
        try:
            box.exec()
        finally:
            self._about = None
            box.deleteLater()
