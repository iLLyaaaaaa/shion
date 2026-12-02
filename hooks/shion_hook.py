"""Claude Code hook 脚本：把事件转发给本机的 Shion 桌宠。

只用标准库。无论发生什么都返回 0、不输出多余内容，绝不能影响 Claude Code。
用法：shion_hook.py <SessionStart|UserPromptSubmit|PreToolUse|PostToolUse|PostToolUseFailure|PermissionRequest|Stop|Notification
                     |StopFailure|TaskCreated|TaskCompleted|SubagentStart|SubagentStop>

任务清单（只观察）：TaskCreated / TaskCompleted / SubagentStart / SubagentStop 只把 ID、标题、子代理 ID 发给诗音，
永远不输出（它们的退出码 2 或决定 JSON 会取消任务、阻止完成或阻止子代理结束）。PostToolUse 遇到 TaskUpdate 和
桌面端的清单工具时，进检查点之前先用 task_update 发出清单变化，PostToolUse 的输出不变。

停下/继续：PreToolUse 和 PostToolUse 两个检查点在用户点了“停下”时原地等，点“继续”或在 CC 里说话就放行；
等满上限输出 continue=false 结束这一轮。诗音没开、连不上、出错一律放行。
立即中断：诗音结束正在跑的工具子进程，并让这个会话的下一个检查点（PreToolUse / PostToolUse）输出 continue=false。
会话：每个事件都带 stdin 里的 session_id；prompt / PreToolUse 另带启动本 hook 的 CC 进程（按实际父进程链确认）。
同意/否决：PermissionRequest 把要执行的内容交给诗音，等用户在诗音上点按钮；只有收到明确的 allow 才输出 allow，
其余一切情况（诗音没开、超时、出错、返回内容不对）都不输出任何决定，交回 CC 自己的授权框。
用户在 CC 里自己答了授权：同一会话的 PostToolUse / PostToolUseFailure（按工具名 + 参数配对）让诗音马上收起面板。
ExitPlanMode 仅发送 plan_ready 提醒，不登记授权请求，计划确认始终由 CC 自己处理。
反馈队列：PostToolUse（工作中）和 UserPromptSubmit（空闲时）把诗音里攒的反馈作为附加上下文送出。
令牌：诗音绑定端口成功后才把令牌写进数据目录（shion/loopback.py）；读不到令牌就一个请求都不发，按诗音没开处理，
这样端口被别的进程占住时不会把命令发给它，也不会采纳它的回答。
"""
import hashlib
import json
import os
import sys
import threading
import re
import time
import unicodedata
import urllib.error
import urllib.request
from urllib.parse import urlparse
from pathlib import Path

TIMEOUT = 0.5
_down = False  # 熔断：本进程里出现过连接类失败后，不再逐个请求等超时
EVENTS = {
    "SessionStart": "session_start",
    "UserPromptSubmit": "prompt",
    "PreToolUse": "working",
    "PostToolUse": None,
    "PermissionRequest": None,
    "PostToolUseFailure": "tool_error",
    "Stop": "stop",
    "Notification": "notification",
    "StopFailure": None,
    # 只观察：永远不输出任何东西（TaskCreated / TaskCompleted / SubagentStop 的退出码 2 或决定 JSON 会拦住 CC）
    "TaskCreated": "task_created",
    "TaskCompleted": "task_done",
    "SubagentStart": "subagent_start",
    "SubagentStop": "subagent_stop",
}
OBSERVE_ONLY = ("TaskCreated", "TaskCompleted", "SubagentStart", "SubagentStop")
ROOT = Path(__file__).resolve().parent.parent


def base_url() -> str:
    return f"http://127.0.0.1:{os.environ.get('SHION_PORT') or 47613}"


def _launcher():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from shion import launcher  # 只用标准库，不 import Qt
    return launcher


def shion_running():
    """诗音的单实例命名管道在不在：True = 在；False = 确定没开；None = 不确定。实现见 shion/launcher.py。"""
    try:
        return _launcher().shion_running()
    except Exception:
        return None


_token = None  # 本进程读到的令牌；读不到时每次请求前再试一次（诗音可能刚启动）


def link_token(refresh: bool = False):
    """数据目录里的令牌（见 shion/loopback.py:read_link）：只有写它的诗音进程还活着才算数，读不到返回 None。"""
    global _token
    if refresh or _token is None:
        try:
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            from shion import loopback  # 只用标准库
            _token = loopback.read_link()
        except Exception:
            _token = None
    return _token


_FORBIDDEN = object()  # 服务端回 403：令牌对不上


def _send(path: str, payload, timeout: float, token: str):
    global _down
    try:
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(base_url() + path, data=data)
        req.add_header("Authorization", "Bearer " + token)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 本机请求不走系统代理
        with opener.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return _FORBIDDEN if e.code == 403 else None  # 服务端答了（只是不是 200）：不是连接失败
    except urllib.error.URLError:
        _down = True  # 连接阶段失败：诗音没在听，别再逐个等超时
        return None
    except Exception:
        return None  # 读超时、返回内容不对等：只算这一次失败


def request(path: str, payload=None, timeout: float = TIMEOUT):
    """成功返回解析后的 JSON，失败返回 None。连接阶段失败后熔断：之后的请求直接返回 None。
    没有有效令牌时不连接、直接返回 None：不把内容发给可能占着端口的别的进程。
    收到 403（例如诗音重启换了令牌）时重读一次令牌，换了才用新令牌重试一次；403 说明请求没被处理，重试安全。"""
    if _down:
        return None
    token = link_token()
    if not token:
        return None
    result = _send(path, payload, timeout, token)
    if result is _FORBIDDEN:
        fresh = link_token(refresh=True)
        result = _send(path, payload, timeout, fresh) if fresh and fresh != token and not _down else None
    return None if result is _FORBIDDEN else result


def read_save_strict():
    """存档内容；读不到、损坏或不是对象时返回 None（需要区分“读失败”时用，例如隐私模式）。"""
    try:
        directory = os.environ.get("SHION_DATA_DIR")
        path = (Path(directory) if directory else Path(os.environ["APPDATA"]) / "Shion") / "state.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def read_save() -> dict:
    """存档内容；读失败按空存档（各项取默认）处理。"""
    return read_save_strict() or {}


def remote_setting(name: str, default: int, low: int, high: int) -> int:
    remote = read_save().get("remote")
    value = remote.get(name) if isinstance(remote, dict) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return max(low, min(value, high))


PAUSE_POLL = 25.0  # 每次长轮询最多等多久（服务端上限 30 秒）
STOP_REASON = "用户通过诗音让这一轮工作停下，请等待用户指示"
TIMEOUT_REASON = "用户很久没有回应，这一轮先结束，请等待用户指示"


def pause_limit() -> int:
    return remote_setting("pause_timeout", 1800, 60, 1880)


def pause_gate(limit: float, poll: float = PAUSE_POLL, session=None, transcript_path=None):
    """检查点（PreToolUse / PostToolUse）。用户点了“停下”后在这里原地等，直到在诗音上选择。

    返回 None = 放行（选了“继续”或在 CC 里说了话）；("stop", 理由) = 选了“结束这一轮”；
    ("timeout", 理由) = 等满上限，按“结束这一轮”处理。
    诗音没开、请求失败、返回内容不对，都按“没暂停、没停下”处理，绝不把 CC 卡住。
    """
    extra = {"session": session} if session else {}
    first = {"wait": 0, **extra}
    if session and isinstance(transcript_path, str) and 0 < len(transcript_path) <= 32767:
        try:
            transcript_path.encode("utf-8")
        except UnicodeEncodeError:
            pass  # A malformed path must not suppress the pause check.
        else:
            first["transcript_path"] = transcript_path
    result = request("/pause/wait", first)
    deadline = time.monotonic() + limit
    while True:
        if not isinstance(result, dict):
            return None
        if result.get("stop") is True:
            return ("stop", ui_text("hook_stop", STOP_REASON))
        if result.get("paused") is not True:
            return None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            request("/event", {"type": "pause_timeout", **extra})
            return ("timeout", ui_text("hook_stop_timeout", TIMEOUT_REASON))
        wait = min(poll, remaining)
        result = request("/pause/wait", {"wait": wait, **extra}, timeout=wait + 3)


# ---------------------------------------------------------------- 找到启动本 hook 的 CC 进程
CC_NAMES = ("claude.exe", "node.exe", "bun.exe")
CHAIN_MAX = 8


def _winproc():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from shion import winproc  # 只用标准库 ctypes，不 import Qt
    return winproc


def process_table() -> dict:
    """{pid: (父 pid, 可执行文件名)}，见 shion/winproc.py。出错返回空 dict。"""
    try:
        return _winproc().process_table()
    except Exception:
        return {}


def process_created(pid: int):
    try:
        return _winproc().process_created(pid)
    except Exception:
        return None


def find_cc_process(table=None, me=None, claude_pid=None, created=process_created):
    """从本进程沿父进程链往上找 CC 进程：有 CLAUDE_PID 时必须在链上找到它，否则取最近的 claude/node/bun。

    返回 {"pid", "created", "name", "entry", "hooks": [本 hook 到 CC 之间的 pid]}，找不到返回 None。
    """
    table = process_table() if table is None else table
    pid = os.getpid() if me is None else me
    if claude_pid is None:
        raw = os.environ.get("CLAUDE_PID", "")
        claude_pid = int(raw) if raw.isdigit() else None
    chain = []
    while pid in table and pid not in chain and len(chain) < CHAIN_MAX:
        chain.append(pid)
        parent = table[pid][0]
        if parent not in table:
            return None
        name = table[parent][1].lower()
        if (claude_pid is None or parent == claude_pid) and name in CC_NAMES:
            when = created(parent)
            if not when:
                return None
            entry = os.environ.get("CLAUDE_CODE_ENTRYPOINT", "")[:40]
            return {"pid": parent, "created": when, "name": name, "entry": entry, "hooks": chain}
        pid = parent
    return None


PERMISSION_POLL = 10.0
FEEDBACK_TIMEOUT = 3.0
DETAIL_LIMIT = 12000  # 超出上限的授权内容不发送，交回 CC 自己处理


def permission_limit() -> int:
    return remote_setting("permission_timeout", 120, 10, 170)


def _clip(text, limit: int = DETAIL_LIMIT) -> str:
    text = str(text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def describe_permission(tool_name, tool_input, limit: int = DETAIL_LIMIT) -> str:
    """把要授权的操作写成给人看的文字：命令、文件完整路径、网址等。"""
    ti = tool_input if isinstance(tool_input, dict) else {}
    kind = TOOL_KIND.get(tool_name, "other")
    if kind == "bash" and ti.get("command"):
        desc = ti.get("description")
        return _clip(str(ti["command"]) + (f"\n# {desc}" if desc else ""), limit)
    if kind in ("edit", "write") and (ti.get("file_path") or ti.get("notebook_path")):
        return _clip(ti.get("file_path") or ti.get("notebook_path"), limit)
    if tool_name == "WebFetch" and ti.get("url"):
        return _clip(ti["url"], limit)
    if tool_name == "WebSearch" and ti.get("query"):
        return _clip(ti["query"], limit)
    try:
        return _clip(json.dumps(ti, ensure_ascii=False, indent=2), limit)
    except Exception:
        return _clip(ti, limit)


def ui_text(key: str, default: str) -> str:
    """按存档语言读 assets/lines 里的 ui 文字（给 CC 看的理由），读不到就用默认中文。"""
    lang = read_save().get("language")
    lang = lang if lang in ("zh", "en", "ja") else "zh"
    try:
        raw = json.loads((ROOT / "assets" / "lines" / f"{lang}.json").read_text(encoding="utf-8"))
        text = raw["ui"][key]
        return text if isinstance(text, str) and text else default
    except Exception:
        return default


def deny_message() -> str:
    return ui_text("hook_deny", "用户通过诗音否决了这个操作")


def permission_key(tool_name, tool_input) -> str:
    """工具名 + 参数的指纹。PermissionRequest 没有 tool_use_id，靠它和随后的 PostToolUse 配对。"""
    raw = json.dumps([tool_name, tool_input], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _session_field(data: dict) -> dict:
    sid = data.get("session_id")
    return {"session": sid} if isinstance(sid, str) and 0 < len(sid) <= 128 else {}


def settle_permission(data: dict) -> None:
    """工具已经跑过（PostToolUse / PostToolUseFailure）：它的授权在 CC 里答过了，让诗音收起还挂着的面板。"""
    session = _session_field(data)
    if session:
        request("/permission/settle", {**session, "key": permission_key(data.get("tool_name"), data.get("tool_input"))})


def permission_decision(data: dict, limit: float, poll: float = PERMISSION_POLL):
    """返回 {"behavior": "allow"} / {"behavior": "deny", "message": …}，或 None（不给决定）。

    allow 只在服务器明确回答 status == "allow"（且 id 对得上）时才会出现。
    """
    tool = data.get("tool_name")
    if not isinstance(tool, str) or not tool or tool == "AskUserQuestion":
        return None  # 提问不是同意/否决，交给 CC
    if tool == "ExitPlanMode":
        sid = data.get("session_id")
        request("/event", {"type": "plan_ready", **({"session": sid} if isinstance(sid, str) and 0 < len(sid) <= 128 else {})})
        return None  # 只提醒去看计划，不登记、不轮询、不给决定
    if len(describe_permission(tool, data.get("tool_input"), limit=10**9)) > DETAIL_LIMIT:
        return None  # 内容长到面板放不下：用户看不全就不能替他决定，交回 CC 自己的授权框
    detail = describe_permission(tool, data.get("tool_input"))
    opened = request(
        "/permission/open",
        {"tool": tool, "detail": detail, **_session_field(data),
         "key": permission_key(tool, data.get("tool_input"))},
        timeout=2.0,
    )
    rid = opened.get("id") if isinstance(opened, dict) else None
    if not isinstance(rid, str) or not rid:
        return None
    deadline = time.monotonic() + limit
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            request("/permission/withdraw", {"id": rid})
            return None
        wait = min(poll, remaining)
        answer = request("/permission/wait", {"id": rid, "wait": wait}, timeout=wait + 3)
        if not isinstance(answer, dict) or answer.get("id") != rid:
            return None
        status = answer.get("status")
        if status == "allow":
            return {"behavior": "allow"}
        if status == "deny":
            return {"behavior": "deny", "message": deny_message()}
        if status != "pending":
            return None


def emit(obj) -> None:
    sys.stdout.buffer.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def take_feedback(session=None) -> str:
    # 超时要比 bridge 等 GUI 线程的时间（1.5 秒）长：否则 hook 先放弃、GUI 线程随后仍清空队列，反馈就丢了
    # 带 session：只取给这个会话的反馈（和没指定会话的）
    result = request("/feedback/take", {"session": session} if session else {}, timeout=FEEDBACK_TIMEOUT)
    text = result.get("text") if isinstance(result, dict) else ""
    return text if isinstance(text, str) else ""


def launch_shion() -> None:
    try:
        _launcher().launch_shion(ROOT)
    except Exception:
        pass


def probe_health():
    """/health 探测。熔断不能挡住它：刚拉起诗音的几秒里要反复探测；令牌也重新读（新启动的诗音换了令牌）。"""
    global _down
    _down = False
    link_token(refresh=True)
    return request("/health")


def ensure_running() -> None:
    if probe_health():
        return
    launch_shion()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        time.sleep(0.2)
        if probe_health():
            return


MAX_DETAIL = 1000
TOOL_KIND = {
    "Read": "read", "NotebookRead": "read",
    "Edit": "edit", "MultiEdit": "edit", "NotebookEdit": "edit",
    "Write": "write",
    "Bash": "bash", "PowerShell": "bash",
    "Grep": "search", "Glob": "search",
    "WebFetch": "web", "WebSearch": "web",
    "Agent": "agent", "Task": "agent",
}


def _short(text, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def describe_tool(tool_name, tool_input) -> dict:
    """把工具调用概括成 {"tool": 类别, "target": 简短目标}。不包含命令内容，文件只取文件名。"""
    kind = TOOL_KIND.get(tool_name, "other")
    ti = tool_input if isinstance(tool_input, dict) else {}
    target = ""
    if kind in ("read", "edit", "write"):
        path = ti.get("file_path") or ti.get("notebook_path") or ""
        target = _short(re.split(r"[\\/]", str(path))[-1], 60) if path else ""
    elif kind == "search":
        target = _short(ti.get("pattern") or "", 20)
    elif kind == "web":
        target = _short(urlparse(str(ti.get("url") or "")).hostname or ti.get("query") or "", 60)
    elif kind == "agent":
        target = _short(ti.get("description") or "", 20)
    return {"tool": kind, "target": target}


def read_input() -> dict:
    try:
        raw = sys.stdin.buffer.read()
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def build_detail(name: str, data: dict):
    """各事件发给桌宠的 detail（字符串或 None）。"""
    if name == "PreToolUse":
        return json.dumps(describe_tool(data.get("tool_name"), data.get("tool_input")), ensure_ascii=False)
    if name == "PostToolUseFailure":
        return _short(data.get("tool_name") or "", 40) or None
    if name == "Notification":
        kind = data.get("notification_type")  # 官方字段：permission_prompt / idle_prompt / …
        return _short(kind, 40) if isinstance(kind, str) and kind else None
    return None


PROJECT_MAX = 64


def project_name(cwd) -> str:
    """工作目录的文件夹名（只取最后一段，不发完整路径），给诗音菜单区分会话用。拿不到返回空串。"""
    if not isinstance(cwd, str):
        return ""
    name = re.split(r"[\\/]", cwd.rstrip("\\/"))[-1].strip()
    return name if 0 < len(name) <= PROJECT_MAX and not name.endswith(":") else ""


PROMPT_HEAD_MAX = 200


def prompt_head(text) -> str:
    """提示词开头（去掉控制/格式字符、压缩空白，最多 40 字），只给诗音菜单区分同一项目的多个会话。拿不到返回空串。"""
    if not isinstance(text, str):
        return ""
    text = "".join(c if unicodedata.category(c) not in ("Cc", "Cf") else " " for c in text[:400])
    return " ".join(text.split())[:PROMPT_HEAD_MAX]


TITLE_MAX = 80
TASK_ID_MAX = 64
TASK_ITEMS_MAX = 50
TASK_PAYLOAD_MAX = 3600  # 服务端 /event 请求体上限 4096 字节，留出会话等字段的余量
AGENT_TYPE_RE = re.compile(r"[A-Za-z0-9_.:\-]{1,64}")
TASK_STATUSES = ("pending", "in_progress", "completed", "deleted")

# 任务清单工具的名字和参数结构（S0 探针，2026-11-30 实测）。
# 桌面端 Code 标签的两个是 App 的内部 MCP 工具，名字和参数可能随 App 版本变：改这张表就行，解析失败一律静默跳过。
CLI_TASK_TOOLS = {"update": "TaskUpdate"}
CLI_TASK_KEYS = {"id": "taskId", "status": "status"}
DESKTOP_PLAN_TOOLS = {"plan": "mcp__ccd_turn__update_plan", "wrap": "mcp__ccd_turn__wrap_up"}
DESKTOP_PLAN_KEYS = {"items": "items", "title": "content", "status": "status",
                     "advance": "advance", "done": "done", "start": "start"}


def task_title(text, limit: int = TITLE_MAX) -> str:
    """任务标题：同 prompt_head 的清理（去 Cc/Cf、压缩空白），最多 80 字。拿不到返回空串。"""
    if not isinstance(text, str):
        return ""
    text = "".join(c if unicodedata.category(c) not in ("Cc", "Cf") else " " for c in text[:limit * 4])
    return " ".join(text.split())[:limit]


def _task_id(value) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if not value or len(value) > TASK_ID_MAX or any(unicodedata.category(c) in ("Cc", "Cf") for c in value):
        return ""
    return value


def _index(value):
    """update_plan 的序号：从 1 开始的正整数，不合法返回 None。"""
    if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= TASK_ITEMS_MAX:
        return value
    return None


def titles_allowed() -> bool:
    """隐私模式下、或存档读不到（拿不准是不是隐私模式）时不发标题。"""
    save = read_save_strict()
    return save is not None and save.get("privacy_mode") is not True


def task_update(tool_name, tool_input, with_titles: bool):
    """PostToolUse 里的任务清单变化（用 task_update 发出）。认不出、结构不对返回 None。
    只取 ID、状态、序号和标题；不取描述、activeForm、recap 等其他内容。"""
    ti = tool_input if isinstance(tool_input, dict) else {}
    if tool_name == CLI_TASK_TOOLS["update"]:
        task_id, status = _task_id(ti.get(CLI_TASK_KEYS["id"])), ti.get(CLI_TASK_KEYS["status"])
        if not task_id or status not in TASK_STATUSES:
            return None
        return {"src": "task", "id": task_id, "status": status}
    if tool_name == DESKTOP_PLAN_TOOLS["wrap"]:
        return {"src": "plan", "wrap": True}
    if tool_name != DESKTOP_PLAN_TOOLS["plan"]:
        return None
    k = DESKTOP_PLAN_KEYS
    out = {"src": "plan"}
    items = ti.get(k["items"])
    if isinstance(items, list) and items:
        parsed = []
        for item in items[:TASK_ITEMS_MAX]:
            if not isinstance(item, dict) or item.get(k["status"]) not in TASK_STATUSES:
                return None
            entry = {"status": item[k["status"]]}
            title = task_title(item.get(k["title"])) if with_titles else ""
            if title:
                entry["title"] = title
            parsed.append(entry)
        out["items"] = parsed
        if len(items) > TASK_ITEMS_MAX:
            out["more"] = len(items) - TASK_ITEMS_MAX
    if ti.get(k["advance"]) is True:
        out["advance"] = True
    done = ti.get(k["done"])
    if isinstance(done, list):
        indexes = [i for i in (_index(v) for v in done[:TASK_ITEMS_MAX]) if i is not None]
        if indexes:
            out["done"] = indexes
    start = _index(ti.get(k["start"]))
    if start is not None:
        out["start"] = start
    return out if len(out) > 1 else None


def fit_task(task: dict) -> dict:
    """把清单压到请求体上限以内：先缩短、再去掉标题。超过上限的请求会被服务端整条拒收。"""
    def size(value) -> int:
        return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))
    if size(task) <= TASK_PAYLOAD_MAX or "items" not in task:
        return task
    for limit in (40, 20, 0):
        items = []
        for item in task["items"]:
            item = {"status": item["status"], **({"title": item["title"][:limit]} if limit and "title" in item else {})}
            items.append(item)
        fitted = {**task, "items": items}
        if size(fitted) <= TASK_PAYLOAD_MAX:
            return fitted
    return fitted


def observe_payload(name: str, data: dict) -> dict:
    """TaskCreated / TaskCompleted / SubagentStart / SubagentStop 发给诗音的内容。
    只有会话、项目名、任务 ID、标题（隐私模式或读档失败不发）、子代理 ID 和类型；不发描述和子代理的回复。"""
    payload = {"type": EVENTS[name], **_session_field(data)}
    project = project_name(data.get("cwd"))
    if project:
        payload["project"] = project
    if name in ("TaskCreated", "TaskCompleted"):
        task_id = _task_id(data.get("task_id"))
        if task_id:
            payload["task_id"] = task_id
        title = task_title(data.get("task_subject")) if titles_allowed() else ""
        if title:
            payload["title"] = title
    else:
        agent = data.get("agent_id")
        if isinstance(agent, str) and 0 < len(agent) <= 128:
            payload["agent_id"] = agent
        agent_type = data.get("agent_type")
        if isinstance(agent_type, str) and AGENT_TYPE_RE.fullmatch(agent_type):
            payload["agent_type"] = agent_type
    return payload


def post_tool_task(data: dict):
    """PostToolUse 的任务清单变化；任何异常都当没有（不能影响 PostToolUse 原有的输出）。"""
    try:
        tool = data.get("tool_name")
        if tool not in (CLI_TASK_TOOLS["update"], *DESKTOP_PLAN_TOOLS.values()):
            return None
        task = task_update(tool, data.get("tool_input"), tool == DESKTOP_PLAN_TOOLS["plan"] and titles_allowed())
        return fit_task(task) if task is not None else None
    except Exception:
        return None


def session_meta(name: str, data: dict) -> dict:
    """事件里附带的会话信息：session_id、tool_use_id；prompt / PreToolUse 附带 CC 进程。
    UserPromptSubmit 另带提示词开头 prompt_head（隐私模式下不发；存档读不到时拿不准是不是隐私模式，也不发）。"""
    meta = {}
    for key, field in (("session", "session_id"), ("tool_id", "tool_use_id")):
        value = data.get(field)
        if isinstance(value, str) and value and len(value) <= 128:
            meta[key] = value
    project = project_name(data.get("cwd"))
    if project:
        meta["project"] = project
    save = read_save_strict() if name == "UserPromptSubmit" else None
    if save is not None and save.get("privacy_mode") is not True:
        head = prompt_head(data.get("prompt"))
        if head:
            meta["prompt_head"] = head
    if name in ("UserPromptSubmit", "PreToolUse"):
        try:
            proc = find_cc_process()
        except Exception:
            proc = None
        if proc:
            meta["proc"] = proc
    return meta


def main() -> None:
    data = read_input()
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    if name not in EVENTS:
        return
    # 只有 SessionStart 且联动没被临时关闭时才会拉起诗音；存档读不到 / 缺字段 = 默认开启
    can_launch = name == "SessionStart" and read_save().get("claude_link_enabled") is not False
    if not can_launch and shion_running() is False:
        return  # 诗音没开：放行，交回 CC 自己处理
    if name in OBSERVE_ONLY:
        request("/event", observe_payload(name, data))
        return  # 只观察：不输出、不等待、不拉起诗音
    if name == "StopFailure" or (name == "Notification" and
                                 str(data.get("notification_type", "")).startswith("quota_auto_resume_")):
        signal = ('quota_down' if name == 'StopFailure' and data.get('error') == 'rate_limit' else
                  'quota_revive' if name == 'Notification' and
                  data.get('notification_type') == 'quota_auto_resume_fired' else None)
        session = _session_field(data)
        if signal and session:
            request('/event', {'type': signal, **session})
        return  # Only routing metadata and an enum; no error/notification text.
    etype = EVENTS[name]
    meta = session_meta(name, data)
    session = meta.get("session")
    if name in ("PostToolUse", "PostToolUseFailure"):
        settle_permission(data)  # 先做：PostToolUse 之后可能在检查点等很久
    if name == "PostToolUseFailure":
        # 不是检查点：实测（2.1.289）CC 不理会 PostToolUseFailure 返回的 continue=false，中断标记留给下一个检查点
        if data.get("is_interrupt"):
            # 用户在 CC 里按了 Esc：工具结束，不算出错；带标记，诗音也不为它庆祝
            request("/event", {"type": "tool_done", **meta, "interrupted": True})
            return
    if can_launch:
        ensure_running()
    if name == "PostToolUse":
        # 清单变化先单独发：工具已经执行过了，而下面的检查点可能结束这一轮、等到超时或被 CC 中断。
        # 只发这一次（advance 重复会多推进一步）；诗音没开 / 连不上时和其他请求一样立即放弃
        task = post_tool_task(data)
        if task is not None:
            request("/event", {"type": "task_update", **_session_field(data), "task": task})
        # 检查点：工具做完、开始写文字之前也能停住；继续以后才取反馈，停下时反馈留给下一次 UserPromptSubmit
        gate = pause_gate(pause_limit(), session=session, transcript_path=data.get("transcript_path"))
        if gate is not None:
            emit({"continue": False, "stopReason": gate[1]})
            return
        request("/event", {"type": "tool_done", **meta})
        text = take_feedback(session)
        if text:
            emit({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}})
        return
    if name == "PermissionRequest":
        decision = permission_decision(data, permission_limit())
        if decision is not None:
            emit({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": decision}})
        return
    if name == "PreToolUse":
        gate = pause_gate(pause_limit(), session=session, transcript_path=data.get("transcript_path"))
        if gate is not None:
            reason = gate[1]
            # 结束这一轮：continue=false（官方：优先于事件专属决定），同时 deny 保证这次工具不执行
            emit({"continue": False, "stopReason": reason, "hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }})
            return
    detail = build_detail(name, data)
    payload = {"type": etype, **meta}
    if detail is not None:
        payload["detail"] = detail[:MAX_DETAIL]
    if name == "PreToolUse" and data.get("tool_name") == "AskUserQuestion":
        payload["waits_user"] = True  # 在等用户回答，不是工具跑得久；只发标记，不发工具名和问题
    request("/event", payload)
    if name == "UserPromptSubmit":
        text = take_feedback(session)
        if text:
            sys.stdout.buffer.write((text + "\n").encode("utf-8"))
            sys.stdout.buffer.flush()


def _guarded_main() -> None:
    try:
        main()
    except BaseException:
        pass


def run_hook(argv=None) -> int:
    """永远返回 0：退出码 2 会让 CC 拦下工具、任务或子代理。"""
    try:
        _run_hook(argv)
    except BaseException as e:
        try:
            sys.stderr.write(f"Shion hook skipped: {type(e).__name__}: {e}\n")
            sys.stderr.flush()
        except BaseException:
            pass
    return 0


def _run_hook(argv) -> None:
    if argv is not None:
        sys.argv = [sys.argv[0], *argv]
    # 总时限：服务器卡住（收了连接不回包）时 socket 超时只管单次操作，这里兜底强制退出
    worker = threading.Thread(target=_guarded_main, daemon=True)
    worker.start()
    event = sys.argv[1:2]
    # PreToolUse / PostToolUse 可能要等用户点“继续”，总时限 = 暂停上限 + 余量；其余事件很快
    worker.join(12 if event == ["SessionStart"] else (pause_limit() + 30 if event in (["PreToolUse"], ["PostToolUse"]) else (permission_limit() + 10 if event == ["PermissionRequest"] else (6.0 if event == ["UserPromptSubmit"] else 2.5))))
    try:
        sys.stdout.flush()
    except BaseException:
        pass


if __name__ == "__main__":
    os._exit(run_hook())
