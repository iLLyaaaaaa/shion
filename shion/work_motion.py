"""Claude Code 工作小动作的调度器。输入为单调时钟和 hook 元数据。"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import math
import random


# 所有时间以秒计，位移以原图像素计，角度以度计。
FOCUS_GRACE = 3.0                 # 最近一次工具事件之后，继续保持专注的时间
FOCUS_ENTER, FOCUS_EXIT = 0.4, 0.5  # 下沉和回升的过渡时长
FOCUS_DROP = 11.0                 # 专注时整头下沉，不转头
FOCUS_EYE_DROP = 2.0              # 专注时眼部件向下移，预览按原图像素取整
TILT_WAIT = (3.0, 6.0)             # 专注回正后额外空多久才歪头
TILT_ANGLE = (4.0, 6.0)            # 歪头幅度，两侧等概率
TILT_IN, TILT_HOLD, TILT_OUT = 0.4, 0.6, 0.6  # 歪头缓入、停留、回正
TILT_BLINK_AT, TILT_BLINK_LENGTH = 0.29, 0.18  # 回正阶段何时开始眨眼及持续多久
BLINK_CLOSED = 0.06                # 眨眼最闭时的开合比例
THINK_AFTER = 20.0                 # 单个工具运行超过这么久才思考
THINK_DOT_STEP, THINK_DOT_COUNT = 0.40, 3  # 气泡点亮间隔和点数
SUCCESS_LONG = 5.0                 # 运行超过此时长的成功结果必定符合触发条件
SUCCESS_CHANCE, SUCCESS_COOLDOWN = 0.25, 30.0  # 短工具触发概率、成功反应冷却
SUCCESS_LENGTH, SUCCESS_NOD, SUCCESS_AHOGE = 0.6, 8.0, 4.0  # 时长、点头深度、呆毛回弹幅度
SUCCESS_AHOGE_CYCLES = 2.0        # 一次点头内呆毛回弹的摆动周期数
FAILURE_COOLDOWN = 60.0            # 两次受惊之间的最短间隔
FAILURE_IN, FAILURE_HOLD, FAILURE_OUT = 0.15, 0.8, 0.35  # 后缩、停留、恢复
FAILURE_ANGLE, FAILURE_LIFT = -3.0, -4.0  # 后缩角度，向上位移
REPEAT_FAILURE_LENGTH = 1.5       # 冷却内再失败时只换波浪嘴
YAWN_AFTER, STOP_GRACE = 30 * 60.0, 5 * 60.0  # 连续工作门槛和可续接的停工时限
YAWN_GAP = (4 * 60.0, 6 * 60.0)    # 两次哈欠之间累计的工作秒数
YAWN_RISE, YAWN_HOLD, YAWN_FALL = 0.7, 1.0, 0.8  # 沿用 V3 哈欠的上抻节奏
YAWN_LIFT, YAWN_STRETCH = -8.0, 0.015  # 沿用 V3 哈欠的头部抬升和身体拉伸
SHORT_GAP = (8.0, 15.0)            # 短动作结束到下一次短动作开始的等待范围

_SHORT_LENGTH = {
    "tilt": TILT_IN + TILT_HOLD + TILT_OUT,
    "success": SUCCESS_LENGTH,
    "failure": FAILURE_IN + FAILURE_HOLD + FAILURE_OUT,
    "repeat_failure": REPEAT_FAILURE_LENGTH,
    "yawn": YAWN_RISE + YAWN_HOLD + YAWN_FALL,
}
_TOOL_EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure")


@dataclass(frozen=True)
class Face:
    base: str = "neutral"
    mouth: str | None = None


@dataclass(frozen=True)
class Motion:
    focus: bool = False
    thinking: bool = False
    short: str | None = None
    head_y: float = 0.0
    head_roll: float = 0.0
    ahoge: float = 0.0
    body_stretch: float = 0.0
    eye_scale: float = 1.0
    eye_drop: float = 0.0
    face: Face = Face()
    dots: int = 0


@dataclass(frozen=True)
class _Short:
    name: str
    start: float
    tilt: float = 0.0

    @property
    def end(self) -> float:
        return self.start + _SHORT_LENGTH[self.name]


def _smooth(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3.0 - 2.0 * u)


def _envelope(age: float, rise: float, hold: float, fall: float) -> float:
    if age < rise:
        return _smooth(age / rise)
    return 1.0 - _smooth((age - rise - hold) / fall)


@dataclass(frozen=True)
class _Focus:
    start: float
    origin: float = 0.0
    active: bool = False

    def sample(self, now: float) -> float:
        length = FOCUS_ENTER if self.active else FOCUS_EXIT
        change = float(self.active) - self.origin
        return self.origin + change * _smooth((now - self.start) / length)


class WorkMotion:
    """一个可叠加到 working 姿势上的动作调度器。

    event 先登记同一时刻的 hook，再用 sample 取帧。Stop 按会话生效。
    同一会话的无 ID 工具按一条串行调用处理。有 ID 的工具可以并行。
    """

    def __init__(self, clock: Callable[[], float], *, seed: int | None = None,
                 activity: str = "normal", yawn_gap: tuple[float, float] = YAWN_GAP):
        self._clock = clock
        self._last = clock()
        self._rng = random.Random(seed)
        self._yawn_gap = yawn_gap
        self._quiet = activity == "quiet"
        self._interacting = False
        self._sessions: set[str] = set()
        self._tools: dict[tuple[str, str], float] = {}
        self._waiting: set[str] = set()  # 授权挂起中的会话：它的工具不算在跑
        self._stopped_at = -math.inf
        self._worked = 0.0
        self._yawn_at = YAWN_AFTER
        self._focus_until = -math.inf
        self._focus = _Focus(self._last)
        self._tilt_at = math.inf
        self._short: _Short | None = None
        self._short_ready_at = -math.inf
        self._short_gap = 0.0
        self._success_at = -math.inf
        self._failure_at = -math.inf
        self._thinking_success = False

    @property
    def sessions(self) -> frozenset[str]:
        return frozenset(self._sessions)

    @property
    def active(self) -> bool:
        """有 Claude Code 会话在工作。"""
        return bool(self._sessions)

    def _running(self) -> list[float]:
        """正在跑的工具的起点；授权挂起的会话不算。"""
        return [at for (session, _), at in self._tools.items() if session not in self._waiting]

    @property
    def worked_seconds(self) -> float:
        return self._worked

    def _advance(self) -> float:
        now = self._clock()
        if not math.isfinite(now) or now < self._last:
            raise ValueError("工作动作时钟必须有限且单调递增")
        if self._sessions:
            self._worked += now - self._last
        elif now - self._stopped_at > STOP_GRACE:
            self._worked = 0.0
            self._yawn_at = YAWN_AFTER
        if self._focus.active and not self._running() and now >= self._focus_until:
            self._set_focus(False, self._focus_until)
        self._last = now
        if self._short is not None and now >= self._short.end:
            self._short = None
        return now

    def _cancel_short(self, now: float) -> None:
        if self._short is not None:
            self._short_ready_at = now + self._short_gap
            self._short = None
        self._thinking_success = False

    def set_activity(self, activity: str) -> None:
        now = self._advance()
        self._quiet = activity == "quiet"
        if self._quiet:
            self._cancel_short(now)

    def set_interacting(self, active: bool) -> None:
        """拖动、按住、捏脸、敲头、拎起共用这个即时开关。"""
        now = self._advance()
        if active == self._interacting:
            return
        self._interacting = active
        if active:
            self._cancel_short(now)
            self._focus = _Focus(now)
        elif self._running() or now < self._focus_until:
            self._set_focus(True, now)

    def _set_focus(self, active: bool, at: float) -> None:
        if active != self._focus.active:
            amount = self._focus.sample(at)
            self._focus = _Focus(at, amount, active)

    def _linger(self, now: float) -> None:
        """刚有工具活动：专注再保持 FOCUS_GRACE，之后重新排歪头。"""
        self._focus_until = now + FOCUS_GRACE
        if not self._interacting:
            self._set_focus(True, now)
        self._tilt_at = self._focus_until + FOCUS_EXIT + self._rng.uniform(*TILT_WAIT)

    def set_waiting(self, session: str, waiting: bool) -> None:
        """会话的授权请求挂起 / 结束。结束时它没做完的工具从现在重新计时。"""
        now = self._advance()
        if waiting == (session in self._waiting):
            return
        running = bool(self._running())
        if waiting:
            self._waiting.add(session)
        else:
            self._waiting.discard(session)
        mine = [key for key in self._tools if key[0] == session]
        if waiting:
            if running and not self._running():
                self._linger(now)
        elif mine:
            for key in mine:
                self._tools[key] = now
            self._linger(now)

    def drop_latest(self, session: str) -> None:
        """授权被否决：CC 不会再为这个工具发结束事件。删掉该会话最晚开始的那个，不触发短动作。"""
        mine = [key for key in self._tools if key[0] == session]
        if mine:
            self._drop([max(reversed(mine), key=self._tools.__getitem__)])

    def drop_tool(self, session: str, tool_id: str) -> None:
        """工具结束但不该有反应（被 Esc 中断、提问得到回答）。"""
        self._drop([(session, tool_id)])

    def drop_session_tools(self, session: str) -> None:
        """用户发了新消息：删掉该会话此前开始的全部工具（可能是没收到结束事件的残留）。

        排队消息会在一轮中间送达，所以会话和连续工作时长保留，不当作 Stop。
        """
        self._drop([key for key in self._tools if key[0] == session])

    def _drop(self, keys: list[tuple[str, str]]) -> None:
        """静默删掉工具：保留会话和专注余韵，不触发短动作。"""
        now = self._advance()
        keys = [key for key in keys if key in self._tools]
        if not keys:
            return
        running = bool(self._running())
        for key in keys:
            del self._tools[key]
        if running and not self._running():
            self._linger(now)

    def _start_short(self, name: str, now: float, *, tilt: float = 0.0) -> None:
        self._short = _Short(name, now, tilt)
        self._short_gap = self._rng.uniform(*SHORT_GAP)
        self._short_ready_at = self._short.end + self._short_gap

    def event(self, kind: str, *, session: str = "", tool_id: str = "",
              provider: str = "claude_code") -> str | None:
        """登记一个 hook 事件；返回这次因它立即开始的短动作名（没有就是 None）。"""
        if provider != "claude_code" or kind not in (*_TOOL_EVENTS, "Stop"):
            return None
        now = self._advance()
        if kind == "Stop":
            if session not in self._sessions:
                return None
            had_tools = bool(self._running())
            self._sessions.remove(session)
            self._waiting.discard(session)
            self._tools = {key: at for key, at in self._tools.items() if key[0] != session}
            if had_tools and not self._running():
                self._focus_until = now
                self._set_focus(False, now)
            if not self._sessions:
                self._stopped_at = now
                if now < self._focus_until:
                    self._focus_until = now
                    self._set_focus(False, now)
                self._cancel_short(now)
            return None

        key = (session, tool_id)
        if kind == "PreToolUse":
            if key in self._tools:
                return None
            self._sessions.add(session)
            self._tools[key] = now
        else:
            started = self._tools.pop(key, None)
            if started is None:
                return None
        self._linger(now)
        if kind == "PreToolUse" or self._quiet or self._interacting:
            return None

        if kind == "PostToolUseFailure":
            self._thinking_success = False
            if now >= self._failure_at + FAILURE_COOLDOWN:
                self._failure_at = now
                name = "failure"
            else:
                name = "repeat_failure"
            self._start_short(name, now)
            return name
        elif now >= self._success_at + SUCCESS_COOLDOWN:
            duration = now - started
            if duration > SUCCESS_LONG or self._rng.random() < SUCCESS_CHANCE:
                if now >= self._short_ready_at:
                    self._thinking_success = False
                    self._success_at = now
                    self._start_short("success", now)
                    return "success"
                elif duration > THINK_AFTER:
                    self._thinking_success = True
        return None

    def _choose_short(self, now: float, focus: bool) -> None:
        if not self._sessions or now < self._short_ready_at:
            return
        if self._thinking_success:
            self._thinking_success = False
            self._success_at = now
            self._start_short("success", now)
        elif self._worked >= self._yawn_at:
            gap = self._rng.uniform(*self._yawn_gap)
            self._yawn_at = self._worked + gap
            self._start_short("yawn", now)
        elif not focus and now >= self._tilt_at:
            amount = self._rng.uniform(*TILT_ANGLE) * self._rng.choice((-1, 1))
            self._start_short("tilt", now, tilt=amount)
            self._tilt_at = self._short.end + self._rng.uniform(*TILT_WAIT)

    def sample(self) -> Motion:
        now = self._advance()
        if self._interacting:
            return Motion()
        amount = self._focus.sample(now)
        focus = self._focus.active or amount > 0.0
        head_y = FOCUS_DROP * amount
        eye_drop = FOCUS_EYE_DROP * amount
        if self._quiet:
            return Motion(focus=focus, head_y=head_y, eye_drop=eye_drop)

        longest = now - min(self._running(), default=now)
        thinking = longest > THINK_AFTER
        roll, ahoge, stretch, eyes, dots = 0.0, 0.0, 0.0, 1.0, 0
        face = Face()
        if thinking:
            elapsed = longest - THINK_AFTER
            dots = 1 + int(elapsed / THINK_DOT_STEP) % THINK_DOT_COUNT
            face = Face(mouth="pout")
        self._choose_short(now, focus)
        short = self._short
        if short is not None:
            age = now - short.start
            match short.name:
                case "tilt":
                    roll += short.tilt * _envelope(age, TILT_IN, TILT_HOLD, TILT_OUT)
                    blink = (age - TILT_IN - TILT_HOLD - TILT_BLINK_AT) / TILT_BLINK_LENGTH
                    if 0 < blink < 1:
                        eyes -= (1.0 - BLINK_CLOSED) * math.sin(math.pi * blink) ** 2
                case "success":
                    phase = math.pi * age / SUCCESS_LENGTH
                    head_y += SUCCESS_NOD * math.sin(phase) ** 2
                    ahoge += SUCCESS_AHOGE * math.sin(2 * SUCCESS_AHOGE_CYCLES * phase) * math.sin(phase)
                    face = Face(base="happy", mouth="smile")
                case "failure":
                    k = _envelope(age, FAILURE_IN, FAILURE_HOLD, FAILURE_OUT)
                    roll += FAILURE_ANGLE * k
                    head_y += FAILURE_LIFT * k
                    face = Face(base="surprised", mouth="wavy")
                case "repeat_failure":
                    face = Face(base=face.base, mouth="wavy")
                case "yawn":
                    k = _envelope(age, YAWN_RISE, YAWN_HOLD, YAWN_FALL)
                    head_y += YAWN_LIFT * k
                    stretch = YAWN_STRETCH * k
                    face = Face(base="yawn")
        return Motion(focus=focus, thinking=thinking, short=short.name if short else None,
                      head_y=head_y, head_roll=roll, ahoge=ahoge, body_stretch=stretch,
                      eye_scale=eyes, eye_drop=eye_drop, face=face, dots=dots)
