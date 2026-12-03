"""用标准库测试复制后的 exe；不导入源码中的业务模块，不运行 Claude。"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import re
import secrets
import uuid


def isolated_environment(home: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("PYTHON", "PYINSTALLER", "_PYI", "QT_", "PYSIDE", "SHION_"))
           and key.upper() not in ("VIRTUAL_ENV", "CONDA_PREFIX")}
    home.mkdir()
    drive, tail = os.path.splitdrive(str(home))
    windows = os.environ.get("SystemRoot", r"C:\Windows")
    env.update(HOME=str(home), USERPROFILE=str(home), HOMEDRIVE=drive, HOMEPATH=tail,
               APPDATA=str(home / "AppData" / "Roaming"), CLAUDE_CONFIG_DIR=str(home / ".claude"),
               PATH=os.pathsep.join((str(Path(windows) / "System32"), windows)),
               CODEX_HOME=str(home / ".codex"), SHION_OBSERVER_PORT=str(free_port()),
               QT_QPA_PLATFORM="offscreen", SHION_INSTANCE_NAME=f"ShionBundle-{uuid.uuid4().hex}")
    return env


def log_errors(text: str) -> list[str]:
    """shion.log 里级别为 ERROR / CRITICAL 的行（格式：时间 日期 名称 级别 消息），加上 Traceback 行；
    消息正文里碰巧带 “ERROR” 字样的 INFO 行不算。"""
    pattern = re.compile(r"^\S+ \S+ \S+ (ERROR|CRITICAL) ")
    return [line for line in text.splitlines() if pattern.match(line) or line.startswith("Traceback")]


def wait_for(predicate, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            value = predicate()
            if value:
                return value
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    raise RuntimeError("等待复制后的程序响应超时")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def read_link_token(directory: Path) -> str:
    """诗音绑定端口后写进数据目录的令牌（见 shion/loopback.py）；没有就返回空串。"""
    try:
        return json.loads((directory / "claude-link.json").read_text(encoding="utf-8"))["token"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def http(port, path, data=None, data_dir=None):
    token = read_link_token(data_dir) if data_dir is not None else ""
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                 data=None if data is None else json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": "Bearer " + token} if token else {})})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=2) as response:
        return json.loads(response.read())


def manifest(directory: Path) -> dict[str, str]:
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob("*") if p.is_file()}


def exe_identity(exe: Path) -> dict:
    """标准库读取 PE 版本与图标资源；以 datafile 加载，不执行目标代码。"""
    version = ctypes.WinDLL("version", use_last_error=True)
    version.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    version.GetFileVersionInfoSizeW.restype = wintypes.DWORD
    version.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    version.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR,
                                     ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT)]
    size = version.GetFileVersionInfoSizeW(str(exe), None)
    if not size:
        raise ctypes.WinError(ctypes.get_last_error())
    buffer = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(str(exe), 0, size, buffer):
        raise ctypes.WinError(ctypes.get_last_error())
    result = {"strings": {}, "icons": []}
    for field in ("CompanyName", "FileDescription", "FileVersion", "InternalName", "OriginalFilename",
                  "ProductName", "ProductVersion"):
        value, length = ctypes.c_void_p(), wintypes.UINT()
        if not version.VerQueryValueW(buffer, f"\\StringFileInfo\\040904B0\\{field}",
                                      ctypes.byref(value), ctypes.byref(length)):
            raise ValueError(f"Missing version field: {field}")
        result["strings"][field] = ctypes.wstring_at(value, length.value).rstrip("\0")
    value, length = ctypes.c_void_p(), wintypes.UINT()
    if not version.VerQueryValueW(buffer, "\\", ctypes.byref(value), ctypes.byref(length)):
        raise ValueError("Missing fixed version resource")
    fixed = struct.unpack("<13I", ctypes.string_at(value, 52))
    result["file_version"] = [fixed[2] >> 16, fixed[2] & 0xffff, fixed[3] >> 16, fixed[3] & 0xffff]
    result["product_version"] = [fixed[4] >> 16, fixed[4] & 0xffff, fixed[5] >> 16, fixed[5] & 0xffff]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    kernel.LoadLibraryExW.restype = wintypes.HMODULE
    kernel.FindResourceW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p]
    kernel.FindResourceW.restype = wintypes.HANDLE
    kernel.SizeofResource.argtypes = [wintypes.HMODULE, wintypes.HANDLE]
    kernel.SizeofResource.restype = wintypes.DWORD
    kernel.LoadResource.argtypes = [wintypes.HMODULE, wintypes.HANDLE]
    kernel.LoadResource.restype = wintypes.HANDLE
    kernel.LockResource.argtypes = [wintypes.HANDLE]
    kernel.LockResource.restype = ctypes.c_void_p
    kernel.FreeLibrary.argtypes = [wintypes.HMODULE]
    module = kernel.LoadLibraryExW(str(exe), None, 2)
    if not module:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        def resource(kind, name):
            handle = kernel.FindResourceW(module, name, kind)
            if not handle:
                raise ctypes.WinError(ctypes.get_last_error())
            size = kernel.SizeofResource(module, handle)
            pointer = kernel.LockResource(kernel.LoadResource(module, handle))
            if not pointer or not size:
                raise ctypes.WinError(ctypes.get_last_error())
            return ctypes.string_at(pointer, size)

        group = resource(14, 1)  # PyInstaller 的第一个 RT_GROUP_ICON。
        reserved, kind, count = struct.unpack_from("<HHH", group)
        if reserved != 0 or kind != 1:
            raise ValueError("Invalid icon group")
        for index in range(count):
            width, height, _, _, _, bits, size, name = struct.unpack_from("<BBBBHHIH", group, 6 + index * 14)
            data = resource(3, name)
            if len(data) != size or data[:8] != b"\x89PNG\r\n\x1a\n":
                raise ValueError("Invalid embedded PNG icon")
            result["icons"].append({"size": [width or 256, height or 256], "bits": bits,
                                    "sha256": hashlib.sha256(data).hexdigest()})
    finally:
        kernel.FreeLibrary(module)
    return result


def own_processes(exe: Path, terminate=False) -> list[int]:
    """只查询/结束本次唯一临时 exe 路径对应的进程，句柄查询与结束之间不重新按 PID 打开。"""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                 wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    pids = (wintypes.DWORD * 32768)()
    used = wintypes.DWORD()
    if not psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(used)):
        raise ctypes.WinError(ctypes.get_last_error())
    result = []
    for pid in pids[:used.value // ctypes.sizeof(wintypes.DWORD)]:
        rights = 0x1000 | (0x0001 | 0x100000 if terminate else 0)
        handle = kernel.OpenProcess(rights, False, pid)
        if not handle:
            continue
        try:
            size = wintypes.DWORD(32768)
            path = ctypes.create_unicode_buffer(size.value)
            if kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)) and Path(path.value) == exe:
                result.append(pid)
                if terminate:
                    if not kernel.TerminateProcess(handle, 0):
                        raise ctypes.WinError(ctypes.get_last_error())
                    kernel.WaitForSingleObject(handle, 5000)
        finally:
            kernel.CloseHandle(handle)
    return result


def process_memory(pid: int) -> dict:
    """进程当前工作集 / 专用内存（字节），用 psapi，标准库即可。"""
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                    ("PrivateUsage", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return {"working_set": counters.WorkingSetSize, "peak_working_set": counters.PeakWorkingSetSize,
                "private": counters.PrivateUsage}
    finally:
        kernel.CloseHandle(handle)


def quit_gracefully(pid: int, timeout: float = 20.0) -> int:
    """给目标进程的所有线程投 WM_QUIT（Qt 的 Windows 事件循环收到后走 QCoreApplication.quit，即正常退出路径），
    等它退出并返回退出码。超时抛错，不强制结束（由调用方的 finally 清理）。"""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    user = ctypes.WinDLL("user32", use_last_error=True)

    class ThreadEntry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ThreadID", wintypes.DWORD),
                    ("th32OwnerProcessID", wintypes.DWORD), ("tpBasePri", wintypes.LONG),
                    ("tpDeltaPri", wintypes.LONG), ("dwFlags", wintypes.DWORD)]

    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Thread32First.argtypes = kernel.Thread32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(ThreadEntry)]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    user.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    handle = kernel.OpenProcess(0x100000 | 0x1000, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        snapshot = kernel.CreateToolhelp32Snapshot(0x4, 0)  # TH32CS_SNAPTHREAD
        entry = ThreadEntry()
        entry.dwSize = ctypes.sizeof(entry)
        posted = 0
        try:
            more = kernel.Thread32First(snapshot, ctypes.byref(entry))
            while more:
                if entry.th32OwnerProcessID == pid and user.PostThreadMessageW(entry.th32ThreadID, 0x0012, 0, 0):
                    posted += 1
                more = kernel.Thread32Next(snapshot, ctypes.byref(entry))
        finally:
            kernel.CloseHandle(snapshot)
        if not posted:
            raise RuntimeError("没有投递成功任何 WM_QUIT")
        if kernel.WaitForSingleObject(handle, int(timeout * 1000)) != 0:
            raise RuntimeError("正常退出超时")
        code = wintypes.DWORD()
        kernel.GetExitCodeProcess(handle, ctypes.byref(code))
        return code.value
    finally:
        kernel.CloseHandle(handle)


class MockHooks:
    def __init__(self):
        self.events = []
        self.limits = []
        self.gate = {"paused": False}
        self.decision = "allow"
        self.feedback = ""
        self.token = secrets.token_hex(32)
        self.unauthorized = 0
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def authorized(self):
                if self.headers.get("Authorization") == "Bearer " + owner.token:
                    return True
                owner.unauthorized += 1
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False

            def do_GET(self):
                if self.authorized():
                    self.respond({"ok": True})

            def do_POST(self):
                if not self.authorized():
                    return
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                if self.path == "/event":
                    owner.events.append(data)
                    answer = {"ok": True}
                elif self.path == '/usage/limits':
                    owner.limits.append(data)
                    answer = {'ok': True}
                elif self.path == "/pause/wait":
                    answer = owner.gate
                elif self.path == "/feedback/take":
                    answer = {"text": owner.feedback}
                elif self.path == "/permission/open":
                    answer = {"id": "bundle-request"}
                elif self.path == "/permission/wait":
                    answer = {"id": "bundle-request", "status": owner.decision}
                else:
                    answer = {"ok": True}
                self.respond(answer)

            def respond(self, answer):
                content = json.dumps(answer).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def link(self, directory: Path) -> None:
        """像诗音一样把令牌写进 hook 读取的数据目录：用正式的 shion.loopback.write_token，
        写入者是当前（活着的）烟测进程，hook 的 read_link 核对进程号和启动时间能通过。"""
        import sys
        root = str(Path(__file__).resolve().parent.parent)
        if root not in sys.path:
            sys.path.insert(0, root)
        from shion.loopback import write_token
        write_token(directory, self.token)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


def check_bundle(bundle: Path, evidence: Path, expected_version: str) -> dict:
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "subprocess.log").write_bytes(b"")
    for previous in evidence.glob("*.png"):
        previous.unlink()
    report = {"checks": [], "timings_seconds": {}, "snapshots": []}

    def require(condition, name):
        if not condition:
            raise AssertionError(name)
        report["checks"].append(name)

    with tempfile.TemporaryDirectory(prefix="Shion-bundle-") as temporary:
        base = Path(temporary)
        relocated = base / "诗音 with spaces" / "Shion"
        shutil.copytree(bundle, relocated)
        exe = relocated / "Shion.exe"
        cwd = base / "unrelated working directory"
        cwd.mkdir()
        env = isolated_environment(base / "home")
        before = manifest(relocated)
        real_settings = Path(os.environ.get("USERPROFILE", "")) / ".claude" / "settings.json"
        settings_before = hashlib.sha256(real_settings.read_bytes()).hexdigest() if real_settings.is_file() else None

        def run(args, payload=None, expected=0, timeout=30, environment=None):
            started = time.monotonic()
            result = subprocess.run([str(exe), *args], cwd=cwd, env=environment or env,
                                    input=json.dumps(payload or {}, ensure_ascii=False).encode("utf-8"),
                                    capture_output=True, timeout=timeout)
            label = " ".join(args[:2])
            report["timings_seconds"][label] = round(time.monotonic() - started, 3)
            with (evidence / "subprocess.log").open("ab") as log:
                log.write((label + f" -> {result.returncode}\n").encode("utf-8") + result.stdout + result.stderr + b"\n")
            require(result.returncode == expected,
                    f"exit {label}: {result.returncode}; {result.stderr.decode('utf-8', 'replace')}")
            return result

        try:
            require(not (relocated / ".venv").exists(), "copy-without-venv")
            content = exe.read_bytes()
            pe = struct.unpack_from("<I", content, 0x3C)[0]
            require(struct.unpack_from("<H", content, pe + 24 + 68)[0] == 2, "windows-gui-subsystem")
            require(struct.unpack_from("<H", content, pe + 4)[0] == 0x8664, "windows-x64-machine")
            identity = report["identity"] = exe_identity(exe)
            require(all(identity["strings"][field] == "Shion" for field in (
                "ProductName", "FileDescription", "InternalName")), "shion-product-name")
            require(identity["strings"]["CompanyName"] == "iLLyaaaaaa", "release-company-name")
            require(all(identity["strings"][field] == expected_version for field in (
                "FileVersion", "ProductVersion")), "release-string-version")
            fixed = [int(part) for part in expected_version.split(".")] + [0]
            require(identity["file_version"] == identity["product_version"] == fixed, "release-fixed-version")
            sizes = (256, 64, 48, 32, 16)
            require(sorted(item["size"][0] for item in identity["icons"]) == sorted(sizes)
                    and all(item["size"][0] == item["size"][1] and item["bits"] == 32
                            for item in identity["icons"]), "embedded-five-size-icon")
            for size in sizes:
                name = "shion.png" if size == 256 else f"shion-{size}.png"
                png = (relocated / "_internal/assets/icon" / name).read_bytes()
                require(png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack_from(">II", png, 16) == (size, size),
                        f"window-icon-{size}")
            connection = json.loads(run(["--self-check-connection", env["HOME"]]).stdout)
            require(connection["ok"], "frozen-HookConnection")
            require(all(not str(p).lower().startswith(str(Path(__file__).resolve().parent.parent).lower())
                        for p in connection["sys_path"]), "no-source-in-frozen-sys-path")
            report["connection"] = connection
            # 护栏拒绝不匹配的 HOME，且不尝试读取用户配置。
            run(["--self-check-connection", str(base)], expected=1)

            # V3 渲染链路（冻结 exe 里的 scipy / Pillow / V3 素材）：全部状态、捏脸、换边、三个 scene，
            # 见 shion/bundle_check_v3.py。结果 JSON 另存证据。
            v3_json = base / "v3-selfcheck.json"
            started = time.monotonic()
            run(["--self-check-v3", str(v3_json)], timeout=300)
            v3 = json.loads(v3_json.read_text(encoding="utf-8"))
            require(v3["frozen"] and v3["checks"] and v3["states"] == 16, "frozen-v3-self-check")
            require(v3["scipy"] and v3["pillow"] and any(m.startswith("scipy.ndimage") for m in v3["scipy_modules"]),
                    "frozen-scipy-pillow-load")
            require({"work-typing-frame", "work-prop-book-image", "work-prop-magnifier-image",
                     "work-prop-terminal-image", "work-prop-telescope-image"} <= set(v3["checks"]),
                    "frozen-typing-and-prop-assets")
            require({"lift-art-not-read-before-lift", "lift-art-all-read", "lift-tuck-right-pose"} <= set(v3["checks"]),
                    "frozen-lift-assets")
            shutil.copy2(v3_json, evidence / v3_json.name)
            report["v3"] = {key: v3[key] for key in ("scipy", "pillow", "opened_count", "scene_widths")}
            report["v3"]["seconds"] = round(time.monotonic() - started, 1)

            # 包内素材清单反查：只有 spec 清单里的文件，没有 V2 精灵 / raw / parts / 工具素材。
            from tools.v3_bundle_files import MOUTH_NAMES, runtime_files
            expected_assets = set(runtime_files(Path(__file__).resolve().parent.parent))
            internal = relocated / "_internal"
            packed = {p.relative_to(internal).as_posix() for sub in ("sprites", "weekly")
                      for p in (internal / "assets" / sub).rglob("*") if p.is_file()}
            require(packed == expected_assets, "bundle-v3-assets-equal-list")
            require({p.name for p in (internal / "assets/sprites/v3/parts").iterdir()}
                    == {f"mouth_{name}.png" for name in MOUTH_NAMES}, "bundle-work-motion-mouths-only")
            require(not (internal / "assets/sprites/raw").exists()
                    and {p.name for p in (internal / "assets/sprites").glob("*.png")} == {"fx_z.png"}, "no-v2-sprites-raw-parts")
            require(not any((internal / name).exists() for name in ("tests", "build", ".venv")), "no-tests-build-venv")
            report["v3_asset_files"] = len(packed)

            # 原生平台负责字体回退与实际发布画面；另保留一张 offscreen 验证平台插件。
            native_env = {**env, "QT_QPA_PLATFORM": "windows"}
            snapshots = [
                ("offscreen-idle", []), ("idle", []),
                ("working", ["--state", "working", "--nod", "--at", "0.2"]),
                ("bed", ["--state", "bed", "--at", "1"]),
                ("desk", ["--state", "desk", "--at", "0.2"]),
                ("gesture-pinch", ["--gesture", "pinch", "--at", "0.3"]),
                ("side-right", ["--side", "right"]),
                *[(f"work-{name}", ["--work-motion", name])
                  for name in ("focus", "thinking", "success", "failure", "tilt")],
                ("work-thinking-right", ["--work-motion", "thinking", "--side", "right"]),
                *[(name, ["--state", name]) for name in ("yawn", "slump", "collapse", "cheer")],
                ("dialogue", ["--panel", "dialogue", "--lang", "ja"]),
                *[(f"connection-{lang}", ["--panel", "connection", "--with-pet", "--lang", lang])
                  for lang in ("zh", "en", "ja")],
                ("icons", ["--icon-preview"]),
                *[(f"about-{lang}", ["--panel", "about", "--lang", lang]) for lang in ("zh", "en", "ja")],
            ]
            for name, args in snapshots:
                output = base / f"{name}.png"
                run(["--snapshot", str(output), *args],
                    environment=env if name == "offscreen-idle" else native_env)
                png = output.read_bytes()
                require(png[:8] == b"\x89PNG\r\n\x1a\n" and all(
                    n > 20 for n in struct.unpack_from(">II", png, 16)), f"snapshot-{name}")
                shutil.copy2(output, evidence / output.name)
                report["snapshots"].append(output.name)

            with MockHooks() as mock:
                env["SHION_PORT"] = str(mock.server.server_port)
                mock.link(Path(env["APPDATA"]) / "Shion")
                payload = {"session_id": "临时会话", "tool_name": "Read", "tool_input": {"file_path": "测试.txt"},
                           "tool_use_id": "bundle-tool", "notification_type": "idle_prompt",
                           "last_assistant_message": "不应转发的回复", "task_id": "1", "task_subject": "任务标题",
                           "task_description": "不应转发的描述", "agent_id": "agent-1", "agent_type": "Explore"}
                record = base / 'statusline-record.json'
                record.write_text(json.dumps({'version': 1, 'original_raw': json.dumps({
                    'type': 'command', 'command': 'echo SHION-STATUSLINE'})}), encoding='utf-8')
                quota = {'used_percentage': 42, 'resets_at': 2000000000}
                relayed = run(['--statusline', '--record', str(record)], {
                    **payload, 'rate_limits': {'five_hour': quota}, 'transcript_path': 'not-read'})
                require(relayed.stdout.strip() == b'SHION-STATUSLINE' and not relayed.stderr,
                        'statusline-chains-original')
                require(mock.limits == [{'session': '临时会话', 'five_hour': quota}],
                        'statusline-allowlist-authenticated')
                for event, kind in (("SessionStart", "session_start"), ("UserPromptSubmit", "prompt"),
                                    ("PreToolUse", "working"), ("PostToolUse", "tool_done"),
                                    ("PostToolUseFailure", "tool_error"), ("Stop", "stop"),
                                    ("Notification", "notification"), ("TaskCreated", "task_created"),
                                    ("TaskCompleted", "task_done"), ("SubagentStart", "subagent_start"),
                                    ("SubagentStop", "subagent_stop")):
                    result = run(["--hook", event], payload)
                    require(not result.stdout and not result.stderr, f"silent-{event}")
                    require(mock.events[-1]["type"] == kind and mock.events[-1]["session"] == "临时会话",
                            f"stdin-event-{event}")
                    if event == "Stop":
                        require("detail" not in mock.events[-1], "stop-no-reply")
                    if event.startswith(("Task", "Subagent")):
                        require(not any("不应转发" in str(v) for v in mock.events[-1].values()),
                                f"observe-only-{event}")
                    if event == "PreToolUse":
                        require("测试.txt" in mock.events[-1]["detail"], "utf8-stdin")
                for decision in ("allow", "deny", "gone"):
                    mock.decision = decision
                    result = run(["--hook", "PermissionRequest"], payload)
                    if decision == "gone":
                        require(not result.stdout, "permission-no-implicit-allow")
                    else:
                        output = json.loads(result.stdout)["hookSpecificOutput"]["decision"]
                        require(output["behavior"] == decision, f"permission-{decision}")
                        if decision == "deny":
                            require("诗音" in output["message"], "utf8-deny-output")
                mock.feedback = "测试反馈：继续加油"
                require(run(["--hook", "UserPromptSubmit"], payload).stdout.decode("utf-8").strip() == mock.feedback,
                        "utf8-feedback-output")
                require(json.loads(run(["--hook", "PostToolUse"], payload).stdout)["hookSpecificOutput"][
                    "additionalContext"] == mock.feedback, "feedback-json-output")
                mock.gate = {"stop": True}
                for event in ("PreToolUse", "PostToolUse"):
                    require(json.loads(run(["--hook", event], payload).stdout)["continue"] is False,
                            f"stop-output-{event}")
                result = run(["--hook", "PermissionRequest"], {**payload, "tool_name": "ExitPlanMode"})
                require(not result.stdout and mock.events[-1]["type"] == "plan_ready", "plan-ready-only")
                require(mock.unauthorized == 0, "hook-sends-link-token")
            env["SHION_PORT"] = str(free_port())
            require(not run(["--hook", "Stop"]).stdout, "server-down-silent")
            require(json.loads(run(["--console-send", "--pid", "0", "--created", "0", "--text", "继续"],
                                   expected=1).stdout) == {"ok": False, "reason": "gone"}, "console-helper-json")

            # 无 mock 服务，SessionStart 必须自行启动同一复制路径的 exe。
            run(["--hook", "SessionStart"], {"session_id": "auto-launch"})
            port = int(env["SHION_PORT"])
            wait_for(lambda: http(port, "/health", data_dir=Path(env["APPDATA"]) / "Shion") == {"ok": True})
            try:
                http(port, "/health")
                require(False, "server-rejects-missing-token")
            except urllib.error.HTTPError as error:
                require(error.code == 403, "server-rejects-missing-token")
            pids = own_processes(exe)
            require(bool(pids), "session-start-launches-relocated-exe")
            report["launched_pids"] = pids
            data = Path(env["APPDATA"]) / "Shion"
            wait_for(lambda: (data / "state.json").is_file() and (data / "shion.log").is_file())
            require("SHION_DATA_DIR" not in env, "default-appdata-save-and-log")
            run(["--hook", "PreToolUse"], {"session_id": "auto-launch", "tool_name": "Read"})
            wait_for(lambda: "→ working" in (data / "shion.log").read_text(encoding="utf-8"))
            run(["--hook", "Stop"], {"session_id": "auto-launch"})
            wait_for(lambda: "→ done" in (data / "shion.log").read_text(encoding="utf-8"))
            require(True, "live-gui-hook-events")
            for name in ("state.json", "shion.log"):
                shutil.copy2(data / name, evidence / name)
            offscreen_log = (data / "shion.log").read_text(encoding="utf-8")
            require("tray=unavailable" in offscreen_log, "offscreen-tray-unavailable")
            own_processes(exe, terminate=True)
            require(not own_processes(exe), "own-process-cleanup")

            # 真实窗口隔离启动：独立 HOME / 数据目录 / 端口 / 单实例名（不会和正在用的 Shion-dev 冲突，
            # 也不碰真实 ~/.claude）；等预热做完（R1 口径：启动 25 秒后）记工作集，再正常退出一次检查退出码。
            # 用原生平台（会在桌面上显示约半分钟的诗音）才和真实内存可比，offscreen 没有窗口表面。
            live_env = isolated_environment(base / "home-live")
            live_env.update(QT_QPA_PLATFORM="windows", SHION_PORT=str(free_port()))
            require(live_env["SHION_INSTANCE_NAME"] != env["SHION_INSTANCE_NAME"] and "SHION_DATA_DIR" not in live_env
                    and str(base) in live_env["APPDATA"] and str(base) in live_env["CLAUDE_CONFIG_DIR"], "live-isolated")
            live_data = Path(live_env["APPDATA"]) / "Shion"
            live = subprocess.Popen([str(exe)], cwd=cwd, env=live_env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                wait_for(lambda: (live_data / "shion.log").is_file(), 30)
                time.sleep(25)
                require(live.poll() is None, "live-v3-still-running-after-prewarm")
                samples = []
                for _ in range(5):
                    samples.append(process_memory(live.pid))
                    time.sleep(1)
                middle = sorted(samples, key=lambda item: item["working_set"])[2]
                report["live_memory_mb"] = {"working_set": round(middle["working_set"] / 1e6, 1),
                                            "private": round(middle["private"] / 1e6, 1),
                                            "peak_working_set": round(max(x["peak_working_set"] for x in samples) / 1e6, 1)}
                exit_code = quit_gracefully(live.pid)
                report["live_exit_code"] = exit_code
                require(exit_code == 0, "live-graceful-exit-code-0")
            finally:
                if live.poll() is None:
                    live.kill()
            live_log = (live_data / "shion.log").read_text(encoding="utf-8", errors="replace")
            require(not log_errors(live_log), "live-log-clean")
            tray_states = re.findall(r"\btray=(visible|unavailable|failed)\b", live_log)
            require(tray_states in (["visible"], ["unavailable"]), "live-tray-startup")
            report["live_tray"] = tray_states[0]
            observer_file = json.loads((live_data / "chatgpt-observer.json").read_text(encoding="utf-8"))
            require(observer_file["port"] == int(live_env["SHION_OBSERVER_PORT"]) != 47614, "live-observer-port-isolated")
            require((live_data / "state.json").is_file(), "live-saved-state-on-exit")
            shutil.copy2(live_data / "shion.log", evidence / "shion-live.log")
            settings_after = hashlib.sha256(real_settings.read_bytes()).hexdigest() if real_settings.is_file() else None
            require(settings_before == settings_after, "real-claude-settings-untouched")
            require(before == manifest(relocated), "program-directory-unchanged")
            require(not list(relocated.rglob(".claude")), "no-config-in-program-directory")
            require(not list(relocated.rglob("python.exe")), "no-external-python-interpreter")
            report["ok"] = True
        except BaseException as exc:
            report.update(ok=False, error=str(exc))
            raise
        finally:
            own_processes(exe, terminate=True)
            (evidence / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
