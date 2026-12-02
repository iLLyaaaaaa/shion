"""Shion 的本地 HTTP 服务。

只用标准库，不 import Qt。通过两个回调和外界交互：
``on_event(type, detail[, meta])`` 收到事件时调用（带会话信息时才传 meta），``on_take_feedback([session])`` 取走反馈队列
（返回要注入的文字；带 session 时只取这个会话的和无归属的，不带只取无归属的）。
这两个回调都在服务线程里被调用；接到界面时由界面层负责切回 GUI 线程。
"""
from __future__ import annotations

import hmac
import json
import logging
import math
import re
import threading
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import perf_counter
from typing import Callable, Optional

from .budget import BudgetMeter
from .budget_policy import BudgetPolicy
from .loopback import bind_exclusive, new_token, valid_token
from .remote import DISABLED, RemoteHub
from .limits import parse_limits

log = logging.getLogger("shion.server")

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 47613
MAX_BODY = 4096
MAX_PAUSE_BODY = 256 * 1024  # Windows extended-length transcript paths, including JSON escaping.
MAX_PERMISSION_BODY = 65536  # 授权请求要带完整命令/参数
REQUEST_TIMEOUT = 5.0  # 秒：连上不发数据 / 发一半的连接最多占用这么久
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
INTERNAL_STOPPED = "work_stopped"  # 只由服务线程在 hook 取走“停下”时发给界面，外部不能伪造
INTERNAL_BUDGET_PAUSE = "budget_pause"
ID_MAX = 128  # session_id / tool_use_id 的长度上限
PROC_NAMES = ("claude.exe", "node.exe", "bun.exe")  # hook 报来的工作进程只认这些名字
PERM_KEY_RE = re.compile(r"[0-9a-f]{1,64}")  # 授权请求的指纹：工具名 + 参数的哈希（十六进制）
IDLE_PROMPT = "idle_prompt"  # Notification 的 notification_type：CC 回复完约 60 秒用户没输入
PROJECT_MAX = 64  # 项目文件夹名（只给菜单显示用）的长度上限
PROMPT_HEAD_MAX = 200  # 提示词开头（会话名与任务悬停提示）的长度上限


def clean_project(value) -> Optional[str]:
    """hook 报来的工作目录文件夹名（只是 basename）。去掉控制字符和格式字符（如 RTL 覆盖）、首尾空白；
    不是字符串、含路径分隔符、清理后为空或超过 64 字时返回 None（只忽略这个字段，不影响事件）。"""
    if not isinstance(value, str):
        return None
    text = "".join(c for c in value if unicodedata.category(c) not in ("Cc", "Cf")).strip()
    if not text or len(text) > PROJECT_MAX or "/" in text or "\\" in text:
        return None
    return text


def clean_prompt_head(value) -> Optional[str]:
    """hook 报来的提示词开头，只存内存、不记日志。
    控制字符和格式字符换成空格、压缩空白。空或超过 200 字时忽略该字段。"""
    if not isinstance(value, str) or len(value) > PROMPT_HEAD_MAX * 4:
        return None
    text = " ".join("".join(c if unicodedata.category(c) not in ("Cc", "Cf") else " " for c in value).split())
    if not text or len(text) > PROMPT_HEAD_MAX:
        return None
    return text


TITLE_MAX = 80  # 任务标题（Claude 写的内容）：只存内存、不记日志
TASK_ID_MAX = 64
TASK_ITEMS_MAX = 50
TASK_STATUSES = ("pending", "in_progress", "completed", "deleted")
AGENT_TYPE_RE = re.compile(r"[A-Za-z0-9_.:\-]{1,64}")


def clean_title(value) -> Optional[str]:
    """任务标题：同 clean_prompt_head 的清理，最多 80 字；不合法返回 None（只丢这个字段）。"""
    if not isinstance(value, str) or len(value) > TITLE_MAX * 4:
        return None
    text = " ".join("".join(c if unicodedata.category(c) not in ("Cc", "Cf") else " " for c in value).split())
    return text if text and len(text) <= TITLE_MAX else None


def clean_task_id(value) -> Optional[str]:
    if not isinstance(value, str) or not value or len(value) > TASK_ID_MAX:
        return None
    if any(unicodedata.category(c) in ("Cc", "Cf") for c in value) or value != value.strip():
        return None
    return value


def _task_index(value) -> Optional[int]:
    if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= TASK_ITEMS_MAX:
        return value
    return None


def clean_task(value) -> Optional[dict]:
    """task_update（旧 hook：tool_done）带的任务清单变化（hook 的 task_update）。结构不对返回 None，只丢这个字段。

    CLI：{"src": "task", "id", "status"}；桌面端：{"src": "plan", 可选 "items": [{"status", "title"?}…], "more",
    "advance": true, "done": [序号…], "start": 序号, "wrap": true}。不认识的键忽略。"""
    if not isinstance(value, dict):
        return None
    src = value.get("src")
    if src == "task":
        task_id, status = clean_task_id(value.get("id")), value.get("status")
        if task_id is None or status not in TASK_STATUSES:
            return None
        return {"src": "task", "id": task_id, "status": status}
    if src != "plan":
        return None
    out: dict = {"src": "plan"}
    items = value.get("items")
    if items is not None:
        if not isinstance(items, list) or not 0 < len(items) <= TASK_ITEMS_MAX:
            return None
        cleaned = []
        for item in items:
            if not isinstance(item, dict) or item.get("status") not in TASK_STATUSES:
                return None
            entry = {"status": item["status"]}
            title = clean_title(item.get("title"))
            if title is not None:
                entry["title"] = title
            cleaned.append(entry)
        out["items"] = cleaned
        more = value.get("more")
        if isinstance(more, int) and not isinstance(more, bool) and 0 < more <= 10000:
            out["more"] = more
    for key in ("advance", "wrap"):
        if value.get(key) is True:
            out[key] = True
    done = value.get("done")
    if isinstance(done, list) and len(done) <= TASK_ITEMS_MAX:
        indexes = [i for i in (_task_index(v) for v in done) if i is not None]
        if indexes:
            out["done"] = indexes
    start = _task_index(value.get("start"))
    if start is not None:
        out["start"] = start
    return out if len(out) > 1 else None


def _opt_id(value) -> tuple[bool, str]:
    """可选的 session 字段：(合法, 值)。没有就是 (True, "")。"""
    if value is None:
        return True, ""
    if not isinstance(value, str) or not value or len(value) > ID_MAX:
        return False, ""
    return True, value


def _opt_key(value) -> tuple[bool, Optional[str]]:
    if value is None:
        return True, None
    if not isinstance(value, str) or not PERM_KEY_RE.fullmatch(value):
        return False, None
    return True, value


def parse_meta(data: dict) -> Optional[dict]:
    """/event 里可选的会话信息。字段不对返回 None（整个请求 400）；没有就返回空 dict。
    interrupted / waits_user：只在值为 true 时带上，见 spec 通信协议。

    session / tool_id：字符串；proc：{"pid": 正整数, "created": 整数, "name": 进程名, "entry": 字符串, "hooks": [pid…]}。
    """
    meta: dict = {}
    for key in ("session", "tool_id"):
        value = data.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or not value or len(value) > ID_MAX:
            return None
        meta[key] = value
    for key in ("interrupted", "waits_user"):
        if data.get(key) is True:  # 只认布尔 true，其他值当没带
            meta[key] = True
    proc = data.get("proc")
    if proc is not None:
        if not isinstance(proc, dict):
            return None
        pid, created, name = proc.get("pid"), proc.get("created"), proc.get("name")
        entry, hooks = proc.get("entry", ""), proc.get("hooks", [])

        def is_int(v) -> bool:
            return isinstance(v, int) and not isinstance(v, bool)
        if (not is_int(pid) or pid <= 0 or not is_int(created) or created <= 0
                or not isinstance(name, str) or name.lower() not in PROC_NAMES
                or not isinstance(entry, str) or len(entry) > 40
                or not isinstance(hooks, list) or len(hooks) > 8
                or not all(is_int(h) and h > 0 for h in hooks)):
            return None
        meta["proc"] = {"pid": pid, "created": created, "name": name.lower(), "entry": entry, "hooks": list(hooks)}
    project = clean_project(data.get("project"))
    if project is not None:
        meta["project"] = project  # 不合法只丢掉这个字段，事件照常
    head = clean_prompt_head(data.get("prompt_head"))
    if head is not None:
        meta["prompt_head"] = head  # 同上：不合法就忽略
    # 3.4 任务进度：以下字段不合法都只丢该字段，事件照常
    task_id = clean_task_id(data.get("task_id"))
    if task_id is not None:
        meta["task_id"] = task_id
    title = clean_title(data.get("title"))
    if title is not None:
        meta["title"] = title
    agent = data.get("agent_id")
    if isinstance(agent, str) and 0 < len(agent) <= ID_MAX and agent == agent.strip() and not any(
            unicodedata.category(c) in ("Cc", "Cf") for c in agent):
        meta["agent_id"] = agent
    agent_type = data.get("agent_type")
    if isinstance(agent_type, str) and AGENT_TYPE_RE.fullmatch(agent_type):
        meta["agent_type"] = agent_type
    if data.get("type") in ("task_update", "tool_done"):  # tool_done：3.5 及以前的 hook
        task = clean_task(data.get("task"))
        if task is not None:
            meta["task"] = task
    return meta


class _Handler(BaseHTTPRequestHandler):
    server: "_Server"
    protocol_version = "HTTP/1.0"
    timeout = REQUEST_TIMEOUT

    def log_message(self, format, *args):  # noqa: A002
        log.debug("%s - %s", self.address_string(), format % args)

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self) -> bool:
        """拒绝来自网页的请求：带 Origin 头（浏览器跨域请求）或 Host 不是本机（DNS 重绑定）；
        并且只认带对令牌的请求（Authorization: Bearer <令牌>，令牌在数据目录的 claude-link.json 里，
        见 shion/loopback.py）。不对就 403，不读请求体。

        Claude Code 的 hook 是普通 HTTP 客户端，不带 Origin。
        """
        host = self.headers.get("Host")
        auth = self.headers.get("Authorization") or ""
        given = auth[7:] if auth.startswith("Bearer ") else ""
        if self.headers.get("Origin") is not None or (
            host is not None and host.rsplit(":", 1)[0] not in ALLOWED_HOSTS and host not in ALLOWED_HOSTS
        ) or not hmac.compare_digest(given.encode("utf-8", "replace"), self.server.token.encode("ascii")):
            self._send(403, {"error": "forbidden"})
            return False
        return True

    def _read_json(self, max_body: int = MAX_BODY):
        """返回解析后的 JSON；出错时已发送 400 并返回 None。"""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > max_body:
            self._send(400, {"error": f"请求体长度不合法或超过 {max_body // 1024} KB"})
            return None
        try:
            raw = self.rfile.read(length)
        except OSError:  # 读超时或连接被掐断
            self._send_quietly(408, {"error": "读取请求体超时"})
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": "请求体不是合法 JSON"})
            return None

    def _send_quietly(self, status: int, payload: dict) -> None:
        try:
            self._send(status, payload)
        except OSError:
            pass

    def do_GET(self):
        if not self._allowed():
            return
        if self.path == "/health":
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._allowed():
            return
        if self.path == "/event":
            self._post_event()
        elif self.path == "/chat/event":
            data = self._read_json()
            if data is None:
                return
            if not isinstance(data, dict) or set(data) != {"event", "client", "task"}:
                self._send(400, {"error": "invalid chat event"})
                return
            event, client, task = data["event"], data["client"], data["task"]
            if (event not in ("online", "offline", "working", "need_input", "done")
                    or not isinstance(client, str) or len(client) != 32
                    or any(c not in "0123456789abcdef" for c in client)
                    or (event == "working" and (not isinstance(task, str) or len(task) > 20
                                                or any(not c.isprintable() for c in task)))
                    or (event != "working" and task is not None)):
                self._send(400, {"error": "invalid chat event"})
                return
            self.server.emit_event("chat_event", task, {"event": event, "client": client})
            self._send(200, {"ok": True})
        elif self.path == "/usage/limits":
            self._post_limits()
        elif self.path == "/feedback/take":
            self._post_take_feedback()
        elif self.path == "/pause/wait":
            self._post_pause_wait()
        elif self.path == "/permission/open":
            self._post_permission_open()
        elif self.path == "/permission/wait":
            self._post_permission_wait()
        elif self.path == "/permission/withdraw":
            self._post_permission_withdraw()
        elif self.path == "/permission/settle":
            self._post_permission_settle()
        else:
            self._send(404, {"error": "not found"})

    def _post_limits(self):
        data = self._read_json()
        if data is None:
            return
        try:
            data = parse_limits(data)
        except ValueError:
            self._send(400, {"error": "invalid quota metadata"})
            return
        if not self.server.hub.link_enabled:
            self._send(200, {"ok": True, "ignored": True})
            return
        try:
            self.server.emit_event('usage_limits', None, data)
        except Exception:
            self._send(500, {"error": "internal error"})
            return
        self._send(200, {"ok": True})

    def _post_event(self):
        data = self._read_json()
        if data is None:
            return
        if not isinstance(data, dict):
            self._send(400, {"error": "请求体必须是 JSON 对象"})
            return
        etype, detail = data.get("type"), data.get("detail")
        if not isinstance(etype, str) or not etype:
            self._send(400, {"error": "type 必须是非空字符串"})
            return
        if detail is not None and not isinstance(detail, str):
            self._send(400, {"error": "detail 必须是字符串或 null"})
            return
        if etype in (INTERNAL_STOPPED, INTERNAL_BUDGET_PAUSE, 'usage_limits', 'chat_event'):
            self._send(400, {"error": "内部事件，不能从外部发送"})
            return
        if etype in ('quota_down', 'quota_revive') and (set(data) != {'type', 'session'}
                or not isinstance(data.get('session'), str) or not 0 < len(data['session']) <= ID_MAX):
            self._send(400, {"error": "invalid quota signal"})
            return
        meta = parse_meta(data)
        if meta is None:
            self._send(400, {"error": "session / tool_id / proc 字段不合法"})
            return
        hub = self.server.hub
        if not hub.link_enabled:
            # 临时关闭联动：不改状态、不说话，也不碰暂停和授权
            self._send(200, {"ok": True, "ignored": True})
            return
        if etype in ("prompt", "stop") and "session" in meta:
            hub.clear_interrupt(meta["session"])  # 这一轮已经结束或重新开始：没用上的中断作废
        if "session" in meta and (etype in ("prompt", "stop") or (etype == "notification" and detail == IDLE_PROMPT)):
            # 这一轮结束了 / 用户又说话了 / 空闲等输入：这个会话还挂着的授权一定已经在 CC 里答过了
            hub.permissions.settle(meta["session"])
        session = meta.get("session")
        if session and self.server.budget_policy is not None:
            self.server.budget_policy.touch(session)
        if session and etype == "pause_timeout" and hub.budget_timeout(session):
            meta["budget_timeout"] = True  # only the service can classify a budget timeout
        if etype == "prompt":
            # 用户在 CC 里说话就解除这个会话自己的暂停（旧 hook 没带 session：解除全部）；
            # 在服务线程里直接做，紧接着的工具调用不会再被误挡
            hub.resume(session)
        elif etype == "stop" and not (hub.is_session_holding(session) if session else hub.is_holding):
            # 这一轮没碰到检查点就自己结束了：没用上的“停下”作废，不能挡住下一轮
            hub.resume(session)
        try:
            self.server.emit_event(etype, detail, meta)
        except Exception:
            log.exception("on_event 回调出错")
            self._send(500, {"error": "internal error"})
            return
        self._send(200, {"ok": True})

    def _post_take_feedback(self):
        # 读取 body（即使不用），避免连接被意外重置
        data = self._read_json()
        if data is None:
            return
        if not self.server.hub.link_enabled:
            self._send(200, {"text": ""})  # 临时关闭联动：反馈留在队列里，不取走
            return
        ok, session = _opt_id(data.get("session") if isinstance(data, dict) else None)
        session = session if ok else ""  # 不合法按没带处理：只能取到无归属的反馈
        try:
            with self.server.feedback_lock:
                take = self.server.on_take_feedback
                text = str(take(session) if session else take())
        except Exception:
            log.exception("on_take_feedback 回调出错")
            self._send(500, {"error": "internal error"})
            return
        self._send(200, {"text": text})

    def _post_pause_wait(self):
        """检查点长轮询：停下中最多等 wait 秒；等满上限被结束、或这个会话被“立即中断”时 stop=true。
        首次请求只按本机存档和已验证 transcript 的用量触发预算暂停。"""
        data = self._read_json(MAX_PAUSE_BODY)
        if data is None:
            return
        wait = data.get("wait", 0) if isinstance(data, dict) else 0
        initial = type(wait) in (int, float) and wait == 0
        if isinstance(wait, bool) or not isinstance(wait, (int, float)) or not math.isfinite(wait):
            wait = 0
        session = data.get("session") if isinstance(data, dict) else None
        if not isinstance(session, str) or not session or len(session) > ID_MAX:
            session = None
        transcript_path = data.get("transcript_path") if isinstance(data, dict) else None
        hub = self.server.hub
        generation = hub.checkpoint_generation(session) if initial and session else None
        budget_paused = False
        if initial and session:
            budget_paused = self._check_budgets(session, transcript_path, generation)
        paused, stop = hub.wait_gate(wait, session, checkpoint_generation=generation)
        if budget_paused and paused:
            try:
                self.server.emit_event(INTERNAL_BUDGET_PAUSE, None, {"session": session})
            except Exception:
                log.exception("on_event 回调出错")
        if stop:
            try:
                self.server.emit_event(INTERNAL_STOPPED, None, {"session": session} if session else {})
            except Exception:
                log.exception("on_event 回调出错")
        self._send(200, {"paused": paused, "stop": stop})

    def _check_budgets(self, session, path, generation):
        try:
            if not self.server.hub.link_enabled or not self.server.usage_enabled():
                return False
            total = self._meter_usage(session, path) if isinstance(path, str) and path else None
            policy = self.server.budget_policy
            if policy is not None and self.server.usage_enabled():
                return policy.observe(session, total, self.server.hub, checkpoint_generation=generation)
        except Exception:
            # Optional accounting must never interfere with the checkpoint response.
            pass
        return False

    def _meter_usage(self, session, path):
        start = perf_counter()
        result = self.server.budget_meter.observe(session, path)
        if result is None:
            return None
        elapsed = (perf_counter() - start) * 1000
        short_id = re.sub(r"[^a-zA-Z0-9_-]", "_", session[:8])
        suffix = "" if result.complete else "（超时，部分结果）"
        log.info("预算计量 会话%s 累计 %d（主 %d / 子代理 %d）耗时 %.1f 毫秒%s",
                 short_id, result.total, result.main, result.subagents, elapsed, suffix)
        return result.total

    # ---- 同意 / 否决 ----
    # 安全：这里只有“登记请求 / 等结果 / 撤回 / 已在 CC 里答过就撤掉”。没有任何接口、任何字段能写入 allow 或 deny，
    # 决定只由诗音界面上的按钮产生（写入口在 controller 的按钮回调里，本文件不碰它）。
    def _post_permission_open(self):
        data = self._read_json(MAX_PERMISSION_BODY)
        if data is None:
            return
        tool, detail = (data.get("tool"), data.get("detail")) if isinstance(data, dict) else (None, None)
        if not isinstance(tool, str) or not tool or not isinstance(detail, str):
            self._send(400, {"error": "tool 和 detail 必须是字符串"})
            return
        ok_s, session = _opt_id(data.get("session"))
        ok_k, key = _opt_key(data.get("key"))
        if not ok_s or not ok_k:
            self._send(400, {"error": "session / key 字段不合法"})
            return
        rid = self.server.hub.permissions.open(tool, detail, session=session, key=key or "")
        if rid == DISABLED:
            self._send(200, {"disabled": True})  # 临时关闭联动：不给 id，hook 不给决定，交回 CC 自己的授权框
            return
        if rid is None:
            self._send(503, {"error": "too many pending requests"})
            return
        self._send(200, {"id": rid})

    def _post_permission_wait(self):
        data = self._read_json()
        if data is None:
            return
        rid = data.get("id") if isinstance(data, dict) else None
        if not isinstance(rid, str):
            self._send(400, {"error": "id 必须是字符串"})
            return
        wait = data.get("wait", 0)
        if isinstance(wait, bool) or not isinstance(wait, (int, float)) or not math.isfinite(wait):
            wait = 0
        self._send(200, {"id": rid, "status": self.server.hub.permissions.wait(rid, wait)})

    def _post_permission_withdraw(self):
        data = self._read_json()
        if data is None:
            return
        rid = data.get("id") if isinstance(data, dict) else None
        if not isinstance(rid, str):
            self._send(400, {"error": "id 必须是字符串"})
            return
        self.server.hub.permissions.withdraw(rid)
        self._send(200, {"ok": True})

    def _post_permission_settle(self):
        """PostToolUse / PostToolUseFailure：这个工具已经跑过了，说明它的授权在 CC 里答过了，撤掉还在等的请求。
        只能撤掉，不能写入决定（hook 之后拿到 gone，不给决定）。"""
        data = self._read_json()
        if data is None:
            return
        if not isinstance(data, dict):
            self._send(400, {"error": "请求体必须是 JSON 对象"})
            return
        ok_s, session = _opt_id(data.get("session"))
        ok_k, key = _opt_key(data.get("key"))
        if not ok_s or not session or not ok_k:
            self._send(400, {"error": "session / key 字段不合法"})
            return
        self._send(200, {"settled": self.server.hub.permissions.settle(session, key)})


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # 端口被占用时要报错，而不是悄悄共用
    request_queue_size = 64  # 并行子代理的 hook 可能同时连进来，默认的 5 会被重置连接

    def __init__(self, addr, on_event, on_take_feedback, hub, token, usage_enabled, budget_policy):
        self.token = token
        super().__init__(addr, _Handler)
        self.on_event = on_event
        self.on_take_feedback = on_take_feedback
        self.hub = hub
        self.usage_enabled = usage_enabled
        self.budget_meter = BudgetMeter()
        self.budget_policy = budget_policy
        self.feedback_lock = threading.Lock()

    def server_bind(self):
        bind_exclusive(self.socket, self.server_address)  # 绑上以后别人不能再绑同一端口抢连接
        self.server_address = self.socket.getsockname()
        self.server_name, self.server_port = self.server_address[:2]  # 与 HTTPServer.server_bind 一致（不做 getfqdn）

    def emit_event(self, etype: str, detail: Optional[str], meta: dict) -> None:
        """带会话信息时多传一个参数；旧的两参数回调（测试、调试入口）照常可用。"""
        if meta:
            self.on_event(etype, detail, meta)
        else:
            self.on_event(etype, detail)


class ShionServer:
    def __init__(
        self,
        on_event: Callable[[str, Optional[str]], None],
        on_take_feedback: Callable[[], str],
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        hub: Optional[RemoteHub] = None,
        token: Optional[str] = None,
        usage_enabled: Callable[[], bool] = lambda: True,
        budget_policy: BudgetPolicy | None = None,
    ):
        """token：只认带这个令牌的请求；不给就随机生成一个（可从 .token 读到）。"""
        if token is None:
            token = new_token()
        if not valid_token(token):
            raise ValueError("token 必须是 64 位小写十六进制")
        self.token = token
        self._on_event = on_event
        self._on_take_feedback = on_take_feedback
        self._usage_enabled = usage_enabled
        self._budget_policy = budget_policy
        self.hub = hub or RemoteHub()
        self._host = host
        self._port = port
        self._httpd: Optional[_Server] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def port(self) -> int:
        return self._httpd.server_address[1] if self._httpd else self._port

    def start(self) -> None:
        """启动服务。端口被占用时抛 OSError。"""
        if self._httpd:
            return
        self._httpd = _Server((self._host, self._port), self._on_event, self._on_take_feedback, self.hub, self.token,
                              self._usage_enabled, self._budget_policy)
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, name="shion-server", daemon=True
        )
        self._thread.start()
        log.info("HTTP 服务已启动：%s:%s", self._host, self.port)

    def stop(self) -> None:
        if not self._httpd:
            return
        self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread:
            self._thread.join(timeout=2)
        self._httpd = self._thread = None
        log.info("HTTP 服务已停止")


LINK_OK, LINK_PORT_BUSY, LINK_TOKEN_FAILED = "ok", "port_busy", "token_failed"


def start_linked(server: ShionServer, directory) -> str:
    """正式启动顺序：先删旧令牌，绑定成功后才写新令牌（连同本进程的进程号和启动时间）。

    返回 "ok"；"port_busy"：端口被占，不写令牌，hook 读不到令牌就不会去连占着端口的进程；
    "token_failed"：服务起来了但令牌写不进去，hook 连不上（联动不可用），界面要告诉用户。
    """
    from . import loopback
    loopback.remove_token(directory)
    try:
        server.start()
    except OSError as e:
        log.warning("HTTP 服务启动失败（端口 %s 被占用？）：%s", server.port, e)
        return LINK_PORT_BUSY
    try:
        loopback.write_token(directory, server.token)
    except (OSError, ValueError) as e:
        log.warning("写联动令牌失败，Claude Code 暂时连不上诗音：%s", type(e).__name__)
        return LINK_TOKEN_FAILED
    return LINK_OK


def stop_linked(server: ShionServer, directory) -> None:
    """正常退出：先删令牌（hook 不再来连），再停服务。"""
    from .loopback import remove_token
    remove_token(directory)
    server.stop()


def main() -> None:
    """调试入口：用内存里的 PetState 接上服务，不写存档，不需要窗口。"""
    import time
    from datetime import datetime

    from .state import Config, PetState, SaveData

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    pet = PetState(SaveData(), datetime.now(), Config.debug())
    lock = threading.Lock()

    def on_event(etype, detail, meta=None):
        with lock:
            now = datetime.now()
            meta = meta or {}
            reactions = pet.claude_event(etype, detail, now, meta.get("session"), meta.get("tool_id"))
            print(f"事件 {etype!r} {detail!r} -> {reactions}  当前：{pet.current(now)}", flush=True)

    def on_take(session=None):
        with lock:
            return "\n".join(i["kind"] + ":" + i["text"] for i in pet.take_feedback(session=session))

    srv = ShionServer(on_event, on_take)
    srv.start()
    print(f"监听 {DEFAULT_HOST}:{srv.port}，Ctrl+C 退出", flush=True)
    print(f"请求头：Authorization: Bearer {srv.token}（调试入口不写令牌文件）", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.stop()


if __name__ == "__main__":
    main()
