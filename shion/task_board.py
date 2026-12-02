"""In-memory task chips. The caller supplies accepted events and current snapshots."""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

from .activity import Entry, describe
from .budget_policy import BudgetUsage, budget_number
from .sessions import SessionNames
from .tasks import TaskRecord

Source = Literal["claude_code", "claude_chat", "chatgpt"]
Status = Literal["waiting", "working", "done"]
WaitReason = Literal["permission", "checkpoint", "plan_ready", "need_input", "permission_unknown"]
ChipKey = tuple[str, ...]
LedgerKey = tuple[str, str, str, str]

MAX_DONE = 8
MAX_VISIBLE = 4
MAX_ITEMS = 50  # 清单里记标题的上限，超出只计数
MAX_TRACKED = 1000  # task 来源最多记多少个 ID（第 50 项以后只记 ID 和状态）
MAX_LISTS = 32  # 最多记多少个会话的清单（按最近更新淘汰）
MAX_AGENTS = 50
MAX_TOOLTIP_ITEMS = 12
CHAT_KEY = ("claude_chat",)
STATUS_ORDER = {"waiting": 0, "working": 1, "done": 2}


@dataclass(frozen=True)
class BoardInputs:
    cc_working: tuple[str, ...] = ()
    cc_holding: tuple[str, ...] = ()
    cc_permissions: tuple[str | None, ...] = ()
    cc_link_enabled: bool = True
    chat_phase: str = "idle"
    ledger_tasks: Mapping[LedgerKey, TaskRecord] = field(default_factory=dict)
    ledger_ttl: float = 300.0
    private: bool = False
    cc_usage: Callable[[str], BudgetUsage] | None = None
    lang: str = "zh"
    ledger_now: float | None = None


@dataclass(frozen=True)
class TaskChip:
    key: ChipKey
    source: Source
    name: str
    status: Status
    started_at: float
    wait_reason: WaitReason | None
    tooltip: str
    activity: str = ""
    usage_text: str = ""
    usage_color: str = ""
    progress: str = ""
    plan_header: str = ""
    plan_items: tuple[tuple[str, str], ...] = ()  # (done/current/pending, 标题)
    plan_more: int = 0
    subagents: int = 0
    unfinished: int = 0  # 这一轮结束（Stop）时清单还剩几项；0 = 普通完成（✓），>0 画 ⏸


@dataclass(frozen=True)
class BoardView:
    all_chips: tuple[TaskChip, ...]
    visible_chips: tuple[TaskChip, ...]
    overflow_count: int
    show_clear_done: bool


@dataclass
class _CcContent:
    prompt: str = ""
    tool: Entry | None = None
    tool_id: str | None = None


class _TaskList:
    """一个 CC 会话的任务清单（只在内存）。items: [键, 标题或 None, 状态]。

    task 来源（CLI）按 task_id 记；plan 来源（桌面端 update_plan）按顺序记，键是序号。"""

    def __init__(self, source: str) -> None:
        self.source = source
        self.items: list[list] = []
        self.more = 0  # plan 来源超出 50 项的数量（只计数）
        self.more_done = False  # wrap_up 把超出的那些也算完成
        self.current: str | None = None  # task 来源最近一次标成进行中的 ID

    def find(self, key) -> list | None:
        return next((item for item in self.items if item[0] == key), None)

    def progress(self) -> tuple[int, int]:
        done = sum(item[2] == "completed" for item in self.items)
        return done + (self.more if self.more_done else 0), len(self.items) + self.more

    def complete(self) -> bool:
        done, total = self.progress()
        return total > 0 and done == total

    def current_index(self) -> int | None:
        if self.source == "task" and self.current is not None:
            for index, item in enumerate(self.items):
                if item[0] == self.current and item[2] != "completed":
                    return index
        elif self.source == "plan":
            for index, item in enumerate(self.items):
                if item[2] == "in_progress":
                    return index
        return next((i for i, item in enumerate(self.items) if item[2] != "completed"), None)

    def forget_titles(self) -> None:
        for item in self.items:
            item[1] = None


@dataclass(frozen=True)
class _Timing:
    started_at: float
    sequence: int


@dataclass(frozen=True)
class _Row:
    key: ChipKey
    source: Source
    status: Status
    timing: _Timing
    wait_reason: WaitReason | None = None
    ended_at: float | None = None
    unfinished: int = 0  # 仍是 done 的一种（移除、清除、排序都一样），只多记 Stop 时还剩几项


@dataclass
class _CodexTurn:
    turn_id: str
    timing: _Timing
    ended_seen: bool = False


class TaskBoard:
    """Merge snapshots on one thread. Times use the caller's monotonic clock.

    Supply the full ledger in insertion order after its normal expiry pass.
    Chat notices come from ChatActivity.receive(), before reading its phase.
    """

    def __init__(self) -> None:
        self._sequence = 0
        self._done: OrderedDict[ChipKey, _Row] = OrderedDict()
        self._cc_active: dict[str, _Timing] = {}
        self._cc_plans: dict[str, _Timing] = {}
        self._cc_content: dict[str, _CcContent] = {}
        self._chat_timing: _Timing | None = None
        self._chat_name: str | None = None
        self._codex_turns: dict[ChipKey, _CodexTurn] = {}
        self._codex_numbers: dict[ChipKey, int] = {}
        self._lists: OrderedDict[str, _TaskList] = OrderedDict()
        self._agents: dict[str, set[str]] = {}

    # ------------------------------------------------------------ 3.4 任务清单
    def _touch(self, session: str, task_list: _TaskList) -> None:
        self._lists[session] = task_list
        self._lists.move_to_end(session)
        while len(self._lists) > MAX_LISTS:
            oldest = next(iter(self._lists))
            del self._lists[oldest]
            self._agents.pop(oldest, None)

    def note_task_created(self, session_id: str | None, task_id: str | None, title: str | None) -> None:
        if not task_id:
            return
        session = session_id or ""
        task_list = self._lists.get(session)
        if task_list is None or task_list.source != "task" or task_list.complete():
            task_list = _TaskList("task")  # 后到的来源覆盖先到的；全部完成后再来的是新清单
        item = task_list.find(task_id)
        if item is None:
            if len(task_list.items) >= MAX_TRACKED:
                return
            task_list.items.append([task_id, title if len(task_list.items) < MAX_ITEMS else None, "pending"])
        elif item[1] is None and title and task_list.items.index(item) < MAX_ITEMS:
            item[1] = title
        self._touch(session, task_list)

    def note_task_done(self, session_id: str | None, task_id: str | None) -> None:
        self.note_task_update(session_id, task_id, "completed")

    def note_task_update(self, session_id: str | None, task_id: str | None, status: str | None) -> None:
        """TaskCompleted 和 TaskUpdate 都走这里：按 ID 幂等（同一项完成两次只算一次），
        顺序不固定也没关系；不认识的 ID 忽略。"""
        session = session_id or ""
        task_list = self._lists.get(session)
        if task_list is None or task_list.source != "task" or not task_id:
            return
        item = task_list.find(task_id)
        if item is None:
            return
        if status == "deleted":
            task_list.items.remove(item)
        elif status == "in_progress":
            if item[2] != "completed":
                item[2] = "in_progress"
            task_list.current = task_id
        elif status in ("completed", "pending"):
            item[2] = status
        else:
            return
        if task_list.current == task_id and status != "in_progress":
            task_list.current = None
        if not task_list.items and not task_list.more:
            self._lists.pop(session, None)  # 删空了就当没有清单，不留 0/0
            return
        self._touch(session, task_list)

    def note_plan(self, session_id: str | None, change: Mapping) -> None:
        """桌面端 update_plan / wrap_up（server.clean_task 清理过的 src=plan）。"""
        session = session_id or ""
        items = change.get("items")
        if items is not None:
            task_list = _TaskList("plan")  # 整张替换就是新清单
            for item in items:
                if item.get("status") != "deleted":
                    task_list.items.append([len(task_list.items) + 1, item.get("title"), item.get("status")])
            task_list.more = change.get("more", 0)
            if task_list.items or task_list.more:
                self._touch(session, task_list)
            else:
                self._lists.pop(session, None)
            return
        task_list = self._lists.get(session)
        if task_list is None or task_list.source != "plan" or not task_list.items:
            return
        count = len(task_list.items)
        for index in change.get("done", ()):
            if 1 <= index <= count:
                task_list.items[index - 1][2] = "completed"
        start = change.get("start")
        if isinstance(start, int) and 1 <= start <= count:
            for item in task_list.items:
                if item[2] == "in_progress":
                    item[2] = "pending"
            task_list.items[start - 1][2] = "in_progress"
        if change.get("advance"):
            index = task_list.current_index()
            if index is not None:
                task_list.items[index][2] = "completed"
                following = next((i for i in range(index + 1, count)
                                  if task_list.items[i][2] != "completed"), None)
                if following is not None:
                    task_list.items[following][2] = "in_progress"
        # wrap_up 在中途收尾（等后台任务、停下问用户）时也会调用：还有没开始的步骤就保持原样
        if change.get("wrap") and not any(item[2] == "pending" for item in task_list.items):
            for item in task_list.items:
                item[2] = "completed"
            task_list.more_done = True
        self._touch(session, task_list)

    def note_subagent(self, session_id: str | None, agent_id: str | None, agent_type: str | None,
                      *, started: bool) -> None:
        if not agent_id:
            return
        session = session_id or ""
        agents = self._agents.get(session)
        if started:
            if not agent_type:
                return  # 类型为空的不显示
            if agents is None:
                agents = self._agents[session] = set()
            if len(agents) < MAX_AGENTS:
                agents.add(agent_id)
        elif agents is not None:
            agents.discard(agent_id)  # 只对见过 Start 的做减法，没见过的 Stop 忽略
            if not agents:
                del self._agents[session]

    def forget_titles(self) -> None:
        """打开隐私模式时调用：清掉所有清单里的标题，进度数字保留。"""
        for task_list in self._lists.values():
            task_list.forget_titles()

    def forget_all(self) -> None:
        self._lists.clear()
        self._agents.clear()

    def _start(self, now: float) -> _Timing:
        self._sequence += 1
        return _Timing(now, self._sequence)

    def _complete(self, key: ChipKey, source: Source, timing: _Timing, now: float,
                  unfinished: int = 0) -> None:
        self._done[key] = _Row(key, source, "done", timing, ended_at=now, unfinished=unfinished)
        if len(self._done) > MAX_DONE:
            oldest = min(self._done, key=lambda k: self._done[k].ended_at)
            del self._done[oldest]

    def note_cc_prompt(self, session_id: str | None, prompt: str) -> None:
        self._cc_content[session_id or ""] = _CcContent(prompt=prompt)

    def note_cc_turn(self, session_id: str | None) -> None:
        """新一轮开始：已全部完成的清单不再挂着（未完成的跨轮保留）。隐私模式下也要调用。"""
        session = session_id or ""
        task_list = self._lists.get(session)
        if task_list is not None and task_list.complete():
            del self._lists[session]

    def note_cc_tool(self, session_id: str | None, tool_id: str | None, entry: Entry) -> None:
        content = self._cc_content.setdefault(session_id or "", _CcContent())
        content.tool, content.tool_id = entry, tool_id

    def note_cc_tool_done(self, session_id: str | None, tool_id: str | None) -> None:
        content = self._cc_content.get(session_id or "")
        if content is not None and (not tool_id or content.tool_id == tool_id):
            content.tool = content.tool_id = None

    def note_cc_stop(self, session_id: str | None, *, ended_by_shion: bool, now: float) -> int:
        """一轮结束。返回清单还剩几项（0 = 没有清单或已全部完成，诗音照常说“做完啦”）。"""
        session = session_id or ""
        key = ("claude_code", session)
        timing = self._cc_active.pop(session, None) or self._cc_plans.get(session)
        self._cc_plans.pop(session, None)
        self._cc_content.pop(session, None)
        self._agents.pop(session, None)
        if ended_by_shion:
            self._done.pop(key, None)
            return 0
        if key not in self._done:
            task_list = self._lists.get(session)
            remaining = 0
            if task_list is not None:
                done, total = task_list.progress()
                remaining = max(0, total - done)
            self._complete(key, "claude_code", timing or self._start(now), now, remaining)
        return self._done[key].unfinished

    def note_cc_plan_ready(self, session_id: str | None, *, now: float) -> None:
        """Call after CC clears the working state for plan_ready."""
        session = session_id or ""
        self._done.pop(("claude_code", session), None)
        timing = self._cc_active.pop(session, None) or self._cc_plans.get(session)
        self._cc_plans[session] = timing or self._start(now)

    def note_chat(self, notice: str | None, *, task_name: str | None = None,
                  private: bool, now: float) -> None:
        if private:
            self._chat_name = None
        if notice == "working":
            self._done.pop(CHAT_KEY, None)
            self._chat_timing = self._start(now)
            self._chat_name = None if private else task_name
        elif notice == "need_input":
            self._done.pop(CHAT_KEY, None)
            if self._chat_timing is None:
                self._chat_timing = self._start(now)
        elif notice == "done":
            if CHAT_KEY not in self._done:
                self._complete(CHAT_KEY, "claude_chat", self._chat_timing or self._start(now), now)
            self._chat_timing = None

    def dismiss_done(self, key: ChipKey) -> None:
        self._done.pop(key, None)

    def clear_done(self) -> None:
        self._done.clear()

    def dismiss_plan(self, key: ChipKey) -> None:
        if len(key) == 2 and key[0] == "claude_code":
            self._cc_plans.pop(key[1], None)

    def _cc_rows(self, inputs: BoardInputs, now: float) -> list[_Row]:
        if not inputs.cc_link_enabled:
            self._cc_active.clear()
            self._cc_plans.clear()
            self._cc_content.clear()
            self.forget_all()
            return []
        working = set(inputs.cc_working)
        holding = set(inputs.cc_holding)
        permissions = {session or "" for session in inputs.cc_permissions}
        active = dict.fromkeys((*inputs.cc_working, *inputs.cc_holding,
                                *(session or "" for session in inputs.cc_permissions)))
        rows = []
        timings = {}
        for session in dict.fromkeys((*active, *self._cc_plans)):
            if session in working:
                self._cc_plans.pop(session, None)
            timing = self._cc_active.get(session) or self._cc_plans.get(session) or self._start(now)
            if session in active:
                timings[session] = timing
            reason: WaitReason | None = None
            if session in permissions:
                reason = "permission"
            elif session in holding:
                reason = "checkpoint"
            elif session in self._cc_plans:
                reason = "plan_ready"
            key = ("claude_code", session)
            self._done.pop(key, None)
            rows.append(_Row(key, "claude_code", "waiting" if reason else "working", timing, reason))
        self._cc_active = timings
        self._cc_content = {s: content for s, content in self._cc_content.items() if s in active}
        return rows

    def _chat_rows(self, phase: str, now: float) -> list[_Row]:
        if phase not in ("working", "need_input"):
            self._chat_timing = None
            if CHAT_KEY not in self._done:
                self._chat_name = None
            return []
        self._done.pop(CHAT_KEY, None)
        if self._chat_timing is None:
            self._chat_timing = self._start(now)
        if phase == "need_input":
            return [_Row(CHAT_KEY, "claude_chat", "waiting", self._chat_timing, "need_input")]
        return [_Row(CHAT_KEY, "claude_chat", "working", self._chat_timing)]

    def _codex_rows(self, inputs: BoardInputs, now: float) -> list[_Row]:
        # The observer and Qt animation clocks may have different origins on Windows.
        ledger_now = now if inputs.ledger_now is None else inputs.ledger_now
        latest: dict[ChipKey, tuple[str, TaskRecord]] = {}
        for (provider, namespace, session, turn_id), task in inputs.ledger_tasks.items():
            if provider == "chatgpt":
                latest[(provider, namespace, session)] = (turn_id, task)
        rows = []
        for key, (turn_id, task) in latest.items():
            stamp = now + (task.last - ledger_now)
            turn = self._codex_turns.get(key)
            if turn is None or turn.turn_id != turn_id:
                self._done.pop(key, None)
                turn = _CodexTurn(turn_id, self._start(stamp))
                self._codex_turns[key] = turn
            if task.state == "interrupted":
                turn.ended_seen = True
                self._done.pop(key, None)
                continue
            if task.state == "turn_ended":
                if not turn.ended_seen:
                    self._complete(key, "chatgpt", turn.timing, stamp)
                    turn.ended_seen = True
            elif (task.permission_unknown and not task.terminal
                  and task.state in ("observed_working", "uncertain")
                  and not (task.continuity_lost or task.observation_paused or task.observation_gap_at is not None
                           and task.state == "uncertain")
                  and (task.lease_supported or ledger_now - task.last < inputs.ledger_ttl)):
                rows.append(_Row(key, "chatgpt", "waiting", turn.timing, "permission_unknown"))
            elif task.state == "observed_working":
                rows.append(_Row(key, "chatgpt", "working", turn.timing))
            else:
                continue
            if key not in self._codex_numbers:
                self._codex_numbers[key] = len(self._codex_numbers) + 1
        return rows

    def snapshot(self, inputs: BoardInputs, *, now: float, session_names: SessionNames,
                 ui: Callable[..., str]) -> BoardView:
        if inputs.private:
            self._chat_name = None
            self._cc_content.clear()
            self.forget_titles()
        rows = self._cc_rows(inputs, now)
        rows.extend(self._chat_rows(inputs.chat_phase, now))
        rows.extend(self._codex_rows(inputs, now))
        done = [row for row in self._done.values()
                if inputs.cc_link_enabled or row.source != "claude_code"]
        rows.extend(done)
        rows.sort(key=lambda row: (STATUS_ORDER[row.status], row.timing.started_at, row.timing.sequence))
        cc_labels = session_names.labels((row.key[1] for row in rows if row.source == "claude_code"),
                                        inputs.private, ui)
        chips = tuple(self._chip(row, cc_labels, ui, now, inputs, session_names) for row in rows)
        return BoardView(chips, chips[:MAX_VISIBLE], max(0, len(chips) - MAX_VISIBLE), len(done) > 2)

    def _chip(self, row: _Row, cc_labels: Mapping[str, str], ui: Callable[..., str],
              now: float, inputs: BoardInputs, session_names: SessionNames) -> TaskChip:
        source_label = ui(f"task_board_source_{row.source}")
        if row.source == "claude_code":
            name = cc_labels.get(row.key[1], source_label)
        elif row.source == "claude_chat":
            name = self._chat_name or source_label
        else:
            number = self._codex_numbers[row.key]
            name = source_label if number == 1 else f"{source_label} {number}"
        status = ui(f"task_board_state_{row.wait_reason or row.status}")
        end = now if row.ended_at is None else row.ended_at
        duration = max(0, int(end - row.timing.started_at))
        tooltip = ui("task_board_tooltip", source=source_label, name=name, state=status, seconds=duration)
        activity = ""
        usage_text = usage_color = ""
        if row.source == "claude_code":
            content = self._cc_content.get(row.key[1])
            if content is not None:
                tool = describe(content.tool, ui, private=False) if content.tool is not None else ""
                if row.status == "working":
                    activity = tool if tool and (content.tool.target or not content.prompt) else content.prompt
                if content.prompt:
                    tooltip += "\n" + ui("task_board_prompt", text=content.prompt)
                if tool:
                    tooltip += "\n" + ui("task_board_working_on", text=tool)
            usage = inputs.cc_usage(row.key[1]) if row.key[1] and inputs.cc_usage else None
            if usage is not None:
                used = budget_number(usage.total, inputs.lang)
                if usage.budget is not None:
                    budget = budget_number(usage.budget, inputs.lang)
                    usage_text = f"{used} / {budget}"
                    usage_color = "over" if usage.over_limit else "near" if usage.near_limit else ""
                    limit = ui("budget_tooltip_limit", budget=budget)
                else:
                    limit = ui("budget_unlimited")
                tooltip += "\n" + ui("budget_tooltip_used", used=used, limit=limit)
        extra = {}
        if row.source == "claude_code":
            extra = self._plan_fields(row.key[1], name, inputs.private, session_names, ui)
            if "name" in extra:
                name = extra.pop("name")
                activity = ""  # 第一行让给当前任务标题；在做什么仍在悬停提示里
        return TaskChip(row.key, row.source, name, row.status, row.timing.started_at,
                        row.wait_reason, tooltip, activity, usage_text, usage_color,
                        unfinished=row.unfinished, **extra)

    def _plan_fields(self, session: str, label: str, private: bool, session_names: SessionNames,
                     ui: Callable[..., str]) -> dict:
        extra: dict = {}
        agents = len(self._agents.get(session, ()))
        if agents:
            extra["subagents"] = agents
        task_list = self._lists.get(session)
        if task_list is None:
            return extra
        done, total = task_list.progress()
        current = task_list.current_index()
        if current is not None and task_list.items[current][1]:
            extra["name"] = task_list.items[current][1]
        project = None if private else session_names.project(session)
        extra.update(progress=f"{done}/{total}",
                     plan_header=ui("task_board_plan_header", project=project or label, done=done, total=total))
        if private:
            return extra  # 隐私模式只显示数字
        marks = []
        for index, (_key, title, status) in enumerate(task_list.items[:MAX_TOOLTIP_ITEMS]):
            mark = "done" if status == "completed" else "current" if index == current else "pending"
            marks.append((mark, title or f"#{index + 1}"))
        extra.update(plan_items=tuple(marks), plan_more=total - len(marks))
        return extra
