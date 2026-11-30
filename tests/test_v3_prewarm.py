"""3.3.1-A：预热失败退避重试、捏脸任务失败/取消后可以再请求、放弃后换边不卡死。"""
import logging
from concurrent.futures import Future

from shion.v3_prewarm import BLINK_LEVELS, CHEEK_KEY, FRAME_LIMIT, MAX_FAILURES, RETRY_DELAYS
from tests.test_v3_prewarm_thread import CatchingExecutor, _fake_prewarmer

LOGGER = "shion.v3.prewarm"


def _setup(expression="neutral"):
    """同步执行器（异常交给 future）+ 可控时钟。"""
    p, frames, _ = _fake_prewarmer(expression)
    executor = p.executor = CatchingExecutor()
    t = [0.0]
    p._clock = lambda: t[0]
    return p, frames, executor, t


def _flaky_build(fail_times):
    """前 fail_times 次抛 MemoryError，之后正常出帧。"""
    calls = [0]

    def build(settings, level):
        calls[0] += 1
        if calls[0] <= fail_times:
            raise MemoryError("fake")
        return ("frame", settings.expression, level)
    return build, calls


def _ready_frames(p, frames, expression):
    """让该表情的睁眼帧和闭眼档都在缓存里。"""
    frames[(expression, 1.0)] = "open"
    frames[(expression, BLINK_LEVELS[0])] = "closed"


def _enable_cheek(p, fail_times):
    """打开捏脸配置，_prepare_cheek 前 fail_times 次失败，成功时记进 _v3_cheek_done。"""
    p.surface.cheek.config = {"any": 1}
    calls = [0]

    def prepare(settings):
        calls[0] += 1
        if calls[0] <= fail_times:
            raise MemoryError("fake")
        p.surface._v3_cheek_done.add(settings.expression)
    p._prepare_cheek = prepare
    return calls


def _records(caplog, level):
    return [r for r in caplog.records if r.name == LOGGER and r.levelno == level]


# ---- 1. 帧失败一次：退避期内不提交，过了退避期重试成功 ----
def test_failed_frame_is_retried_after_the_backoff(caplog):
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    p, frames, executor, t = _setup()
    p._build, calls = _flaky_build(1)
    p.request("neutral")
    p.collect()
    key = ("neutral", 1.0)
    assert key not in frames and p.failed[key].count == 1
    submitted = executor.calls
    t[0] += RETRY_DELAYS[0] - 0.01
    p.request("neutral")
    assert executor.calls == submitted               # 还在退避期
    t[0] += 0.02
    p.request("neutral")
    p.collect()
    assert executor.calls == submitted + 1
    assert frames[key] == ("frame", "neutral", 1.0)
    assert key not in p.failed
    assert any("重试成功" in r.getMessage() for r in _records(caplog, logging.INFO))


# ---- 兜底：fake clock 下退避期内每帧调用都不重新提交 ----
def test_calls_every_frame_during_the_backoff_do_not_resubmit():
    p, frames, executor, t = _setup()
    p._build, _ = _flaky_build(10)
    p.request("neutral")
    p.collect()
    submitted = executor.calls
    for _ in range(200):                              # 模拟 0.99 秒里的每一帧
        t[0] += RETRY_DELAYS[0] * 0.99 / 200
        p.request("neutral")
        p.collect()
    assert executor.calls == submitted and ("neutral", 1.0) not in frames


# ---- 2. 捏脸失败：requested 清掉，退避后可以重新提交 ----
def test_failed_cheek_prepare_can_be_requested_again_after_the_backoff():
    p, frames, executor, t = _setup()
    _ready_frames(p, frames, "neutral")
    calls = _enable_cheek(p, 1)
    key = (CHEEK_KEY, "neutral")
    p.request_cheek("neutral")
    p.collect()
    assert calls[0] == 1
    assert key not in p.requested
    assert not p.side_ready("neutral")
    p.request_cheek("neutral")                        # 退避期内：不提交
    assert calls[0] == 1
    t[0] += RETRY_DELAYS[0]
    p.request_cheek("neutral")
    p.collect()
    assert calls[0] == 2
    assert key not in p.failed
    assert p.side_ready("neutral")


# ---- 3. 连续失败 MAX_FAILURES 次就放弃；放弃后换边不卡死 ----
def test_gives_up_after_max_failures_and_side_ready_stops_waiting(caplog):
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    p, frames, executor, t = _setup()
    p._build, build_calls = _flaky_build(10 ** 6)
    cheek_calls = _enable_cheek(p, 10 ** 6)
    for _ in range(MAX_FAILURES + 3):                 # 多跑几轮：放弃后不该再提交
        p.request("neutral", (1.0, BLINK_LEVELS[0]))
        p.request_cheek("neutral")
        p.collect()
        t[0] += max(RETRY_DELAYS) + 1
    for key in [("neutral", 1.0), ("neutral", BLINK_LEVELS[0]), (CHEEK_KEY, "neutral")]:
        assert p.failed[key].gave_up and p.failed[key].count == MAX_FAILURES
    assert build_calls[0] == 2 * MAX_FAILURES and cheek_calls[0] == MAX_FAILURES
    assert p.side_ready("neutral")
    # 每个 key 恰好两条 WARNING：第一次失败 + 放弃
    warnings = _records(caplog, logging.WARNING)
    assert len(warnings) == 2 * 3
    first = [r for r in warnings if r.exc_info]
    assert len(first) == 3 and all(r.exc_info[0] is MemoryError for r in first)
    assert sum("放弃" in r.getMessage() for r in warnings) == 3


def test_failure_record_keeps_no_exception_object():
    p, frames, executor, t = _setup()
    p._build, _ = _flaky_build(1)
    p.request("neutral")
    p.collect()
    record = p.failed[("neutral", 1.0)]
    assert not any(isinstance(v, BaseException) for v in vars(record).values())


# ---- 4. 捏脸任务被取消：requested 清掉，不算失败 ----
class CancellingExecutor:
    def __init__(self):
        self.calls = 0

    def submit(self, fn, *args):
        self.calls += 1
        f = Future()
        f.cancel()
        return f


def test_cancelled_cheek_task_is_not_a_failure_and_can_be_requested_again():
    p, frames, _, t = _setup()
    _enable_cheek(p, 0)
    executor = p.executor = CancellingExecutor()
    key = (CHEEK_KEY, "neutral")
    p.request_cheek("neutral")
    assert key in p.requested
    p.collect()
    assert key not in p.requested and key not in p.failed
    p.request_cheek("neutral")
    assert executor.calls == 2


def test_cancelled_reactions_task_can_be_requested_again():
    p, frames, _, t = _setup()
    executor = p.executor = CancellingExecutor()
    p.request_reactions(["neutral"], ["smile"])
    p.collect()
    assert (CHEEK_KEY, "reactions") not in p.requested
    p.request_reactions(["neutral"], ["smile"])
    assert executor.calls == 2


# ---- 5. settings 是窗口持有的可变对象：原地改 expression 后淘汰保护跟着走 ----
def test_eviction_protects_the_expression_set_in_place_on_settings():
    p, frames, executor, t = _setup("neutral")
    for i in range(FRAME_LIMIT):
        p.request(f"other{i}")
        p.collect()
    assert len(frames) == FRAME_LIMIT
    p.settings.expression = "happy"                   # 窗口原地改，不替换对象
    p.request_blinks("happy")
    p.collect()                                       # 触发淘汰
    assert len(frames) == FRAME_LIMIT
    assert all(("happy", level) in frames for level in BLINK_LEVELS)
