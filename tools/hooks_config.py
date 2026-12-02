"""安装/卸载 Shion hooks 的共用逻辑（纯函数 + 读写 settings 文件）。只用标准库。"""
from __future__ import annotations

import json
import os
import ntpath
import re
import shlex
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

MARKER = "shion_hook.py"
ROOT = Path(__file__).resolve().parent.parent
EVENTS = [
    "SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest", "Stop",
    "Notification", "StopFailure",
    # 3.4 任务进度（只观察，默认 5 秒超时，不加 statusMessage）。老安装少这几个，会被判为 stale，界面提示重新连接。
    "TaskCreated", "TaskCompleted", "SubagentStart", "SubagentStop",
]
TIMEOUTS = {"SessionStart": 15, "PreToolUse": 1900, "PostToolUse": 1900, "PermissionRequest": 180}  # 要等用户点按钮，比各自的等待上限长
DEFAULT_TIMEOUT = 5
# 检查点：停下时会一直停在这里，CC 转圈处显示这段文字（官方 hooks 字段 statusMessage）
STATUS_EVENTS = ("PreToolUse", "PostToolUse")
STATUS_KEY = "hook_status_waiting"
STATUS_DEFAULT = "诗音在看着～（一直停在这里就是暂停了，右键诗音点继续）"
LANGS = ("zh", "en", "ja")

# 源码安装的 hook 不直接写 `python <脚本>`：脚本缺失 / 打不开时解释器自己以退出码 2 结束，而 CC 把 2 当成阻断。
# 这段引导代码照原样执行脚本（__file__、sys.argv 和直接运行一致），出任何错都只往 stderr 写一句、退出 0。
# -I：-c 会把当前目录放进 sys.path，隔离后 CC 工作目录里的同名模块不会被导入。
BOOTSTRAP_NOTE = "Shion hook skipped"
_BOOTSTRAP_SOURCE = f"""import os,runpy,sys
def skip(e):
 try:
  sys.stderr.write('{BOOTSTRAP_NOTE}: %s: %s'%(type(e).__name__,e)+chr(10))
 except BaseException:
  pass
sys.argv=sys.argv[1:]
try:
 runpy.run_path(sys.argv[0],run_name='__main__')
except SystemExit as e:
 if e.code not in (None,0):
  skip(e)
except BaseException as e:
 skip(e)
for s in (sys.stdout,sys.stderr):
 try:
  s.flush()
 except BaseException:
  pass
os._exit(0)"""
# 写成一行、不含双引号：在任何地方转成命令行都不用特殊处理
BOOTSTRAP = "exec('" + _BOOTSTRAP_SOURCE.replace("'", "\\'").replace("\n", "\\n") + "')"


def hook_args(script: str, event: str) -> list[str]:
    """hook 的参数列表（exec 形式，不经过 shell）。打包版是 --hook，由 Shion.exe 自己分派。"""
    if script == "--hook":
        return [script, event]
    return ["-I", "-c", BOOTSTRAP, script, event]


def default_python(root: Path = ROOT) -> str:
    """hook 用项目 .venv 里的 python 的绝对路径（exec 形式：不经过 shell，路径带空格也不用引号）。"""
    exe = root / ".venv" / "Scripts" / "python.exe"
    if not exe.exists():
        raise ValueError(f"找不到 {exe}，请先建好 .venv")
    return exe.as_posix()


def default_hook_script(root: Path = ROOT) -> str:
    return (root / "hooks" / MARKER).as_posix()


def save_language() -> str:
    """存档里的语言（与 hooks/shion_hook.py 的 read_save / ui_text 同一规则），不是 zh/en/ja 就用 zh。"""
    try:
        directory = os.environ.get("SHION_DATA_DIR")
        path = (Path(directory) if directory else Path(os.environ["APPDATA"]) / "Shion") / "state.json"
        lang = json.loads(path.read_text(encoding="utf-8")).get("language")
    except Exception:
        lang = None
    return lang if lang in LANGS else "zh"


def status_message(lang: str, root: Path = ROOT) -> str:
    """检查点 hook 的 statusMessage：按语言读 assets/lines 的 ui 文字，读不到用中文默认。"""
    try:
        raw = json.loads((root / "assets" / "lines" / f"{lang}.json").read_text(encoding="utf-8"))
        text = raw["ui"][STATUS_KEY]
        return text if isinstance(text, str) and text else STATUS_DEFAULT
    except Exception:
        return STATUS_DEFAULT


def _is_shion(hook) -> bool:
    if not isinstance(hook, dict) or hook.get("type") != "command":
        return False
    command, args = hook.get("command"), hook.get("args", [])
    if not isinstance(command, str) or not isinstance(args, list):
        return False
    # 兼容旧 shell 命令；只识别真正执行的脚本，不能按子串误删 echo/别人的脚本。
    if not args:
        try:
            parts = [p.strip('"\'') for p in shlex.split(command, posix=False)]
        except ValueError:
            return False
        if len(parts) != 3:
            return False
        command, args = parts[0], parts[1:]
    # 3.6 起的源码形式；之前的 [脚本, 事件] 也认，升级和卸载时一起清掉
    if (len(args) == 5 and args[:2] == ["-I", "-c"] and isinstance(args[2], str) and BOOTSTRAP_NOTE in args[2]):
        args = args[3:]
        if ntpath.basename(str(args[0])).lower() != MARKER:
            return False
    if len(args) != 2 or args[1] not in EVENTS or not isinstance(args[0], str):
        return False
    exe = ntpath.basename(command).lower()
    if exe == "shion.exe" and args[0] == "--hook":
        return True
    return bool(re.fullmatch(r"pythonw?(?:\d+(?:\.\d+)*)?(?:\.exe)?", exe)) and ntpath.basename(args[0]).lower() == MARKER


def validate(settings: dict) -> None:
    if not isinstance(settings, dict):
        raise ValueError("settings 文件不是 JSON 对象")
    if "hooks" not in settings:
        return
    hooks = settings["hooks"]
    if not isinstance(hooks, dict):
        raise ValueError("settings 里的 hooks 不是对象，拒绝修改")
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            raise ValueError(f"hooks.{event} 不是数组，拒绝修改")
        for group in groups:
            if (not isinstance(group, dict) or not isinstance(group.get("hooks"), list)
                    or any(not isinstance(h, dict) for h in group["hooks"])):
                raise ValueError(f"hooks.{event} 分组格式无效，拒绝修改")


def remove(settings: dict) -> dict:
    """返回去掉所有 Shion 条目的新 settings（不改入参）；清理空的组、事件和 hooks 键。"""
    validate(settings)
    out = json.loads(json.dumps(settings))
    hooks = out.get("hooks")
    if not isinstance(hooks, dict):
        return out
    changed = False
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        kept = []
        event_changed = False
        for group in groups:
            inner = group.get("hooks") if isinstance(group, dict) else None
            if not isinstance(inner, list):
                kept.append(group)
                continue
            rest = [h for h in inner if not _is_shion(h)]
            event_changed |= len(rest) != len(inner)
            if len(rest) == len(inner):
                kept.append(group)
            elif rest:
                kept.append({**group, "hooks": rest})
        if not event_changed:
            continue
        changed = True
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if changed and not hooks:
        del out["hooks"]
    return out


def merge(settings: dict, python: str, script: str, status: str | None = None) -> dict:
    """返回加入 Shion hooks 的新 settings：先清掉旧的 Shion 条目，再追加，保留其他配置。

    status：给两个检查点（PreToolUse / PostToolUse）加的 statusMessage；None 不加。"""
    out = remove(settings)
    hooks = out.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("settings 里的 hooks 不是对象，拒绝修改")
    for event in EVENTS:
        entry = {
            "type": "command",
            "command": python,
            "args": hook_args(script, event),
            "timeout": TIMEOUTS.get(event, DEFAULT_TIMEOUT),
        }
        if status and event in STATUS_EVENTS:
            entry["statusMessage"] = status
        group = {"hooks": [entry]}
        if event in ("PreToolUse", "PostToolUse", "PermissionRequest"):
            group = {"matcher": "*", **group}
        existing = hooks.setdefault(event, [])
        if not isinstance(existing, list):
            raise ValueError(f"hooks.{event} 不是数组，拒绝修改")
        existing.append(group)
    return out


def load(path: Path) -> dict:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    validate(data)
    return data


def save_with_backup(path: Path, data: dict) -> Path | None:
    """写前备份（原文件存在时），先写临时文件再替换。返回备份路径。"""
    result = apply_changes([(path, load(path), data)])
    return result.backups[0] if result.backups else None


class WriteResult(NamedTuple):
    changed: tuple[Path, ...]
    backups: tuple[Path, ...]
    kept_statusline: bool = False  # Disconnect left a user-edited statusLine untouched.


def _stage(path: Path, content: bytes) -> Path:
    fd, name = tempfile.mkstemp(prefix=path.name + ".shion-", suffix=".tmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
        return tmp
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def apply_changes(edits: list[tuple[Path, dict, dict]], *, raw_after=None, expected_raw=None) -> WriteResult:
    """全部校验/备份/暂存后依次替换；失败时恢复本次已经替换的文件。"""
    staged, backups, written = [], [], []
    try:
        def check_expected():
            written_raw = {p: content for p, _, content, _ in written}
            for target, baseline in (expected_raw or {}).items():
                actual = target.read_bytes() if target.exists() else None
                if actual != written_raw.get(target, baseline):
                    raise OSError(f"配置已被其他程序修改，请重试：{target}")
        check_expected()
        for path, before, after in edits:
            validate(after)
            if before == after:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            original = path.read_bytes() if path.exists() else None
            if expected_raw is not None and path in expected_raw and original != expected_raw[path]:
                raise OSError(f"配置已被其他程序修改，请重试：{path}")
            if load(path) != before:
                raise OSError(f"配置已被其他程序修改，请重试：{path}")
            if original is not None:
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                backup = path.with_name(f"{path.name}.shion-backup-{stamp}")
                shutil.copy2(path, backup)
                if backup.read_bytes() != original:
                    raise OSError(f"备份期间配置发生变化，请重试：{path}")
                backups.append(backup)
            content = (json.dumps(after, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            if raw_after and path in raw_after:
                content = raw_after[path]
                if json.loads(content) != after:
                    raise ValueError("暂存的配置字节不匹配")
            staged.append((path, original, content, _stage(path, content)))
        for entry in staged:
            check_expected()
            path, original, content, tmp = entry
            if (path.read_bytes() if path.exists() else None) != original:
                raise OSError(f"配置已被其他程序修改，请重试：{path}")
            os.replace(tmp, path)
            written.append(entry)
    except (ValueError, OSError) as exc:
        failures = []
        for path, original, content, _ in reversed(written):
            try:
                if path.read_bytes() != content:
                    raise OSError("配置再次发生变化，拒绝覆盖")
                if original is None:
                    path.unlink()
                else:
                    restore = _stage(path, original)
                    try:
                        os.replace(restore, path)
                    finally:
                        restore.unlink(missing_ok=True)
            except OSError as rollback:
                failures.append(f"{path}: {rollback}")
        if failures:
            raise OSError(f"{exc}；恢复失败：{'；'.join(failures)}；备份：{', '.join(map(str, backups))}") from exc
        raise
    finally:
        for _, _, _, tmp in staged:
            tmp.unlink(missing_ok=True)
    return WriteResult(tuple(e[0] for e in staged), tuple(backups))


def user_settings_path() -> Path:
    directory = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(directory) if directory else Path.home() / ".claude") / "settings.json"


def statusline_span(raw: bytes):
    """Locate the top-level JSON value, preserving its whitespace/escapes exactly."""
    text = raw.decode("utf-8-sig")
    decoder = json.JSONDecoder()
    pos, seen, found = text.index("{") + 1, set(), None
    while True:
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if text[pos] == "}":
            return text, found
        key, pos = decoder.raw_decode(text, pos)
        if key in seen:
            raise ValueError("配置含重复键，拒绝修改")
        seen.add(key)
        while text[pos].isspace():
            pos += 1
        if text[pos] != ":":
            raise ValueError("无效配置")
        pos += 1
        while text[pos].isspace():
            pos += 1
        start = pos
        _, pos = decoder.raw_decode(text, pos)
        if key == "statusLine":
            found = (start, pos)
        while text[pos].isspace():
            pos += 1
        if text[pos] == ",":
            pos += 1


def _which_path(name: str) -> str | None:
    """Find name.exe on absolute PATH entries only; unlike shutil.which on Windows, never the current directory."""
    for entry in os.environ.get('PATH', '').split(os.pathsep):
        entry = entry.strip().strip('"')
        if not entry or not Path(entry).is_absolute():
            continue
        path = Path(entry) / f'{name}.exe'
        if path.is_file():
            return str(path)
    return None


def statusline_shell() -> list[str]:
    """Use Claude Code's documented Git Bash / PowerShell order on Windows."""
    if os.name != 'nt':
        return [shutil.which('bash') or '/bin/sh', '-c']
    configured = os.environ.get('CLAUDE_CODE_GIT_BASH_PATH')
    if configured and Path(configured).is_absolute() and Path(configured).is_file():
        return [configured, '-c']
    git = _which_path('git')
    if git:
        base = Path(git).resolve().parent.parent
        # Git Bash puts mingw64/bin before cmd on PATH.
        for directory in (base, base.parent):
            for path in (directory / 'bin/bash.exe', directory / 'usr/bin/bash.exe'):
                if path.is_file():
                    return [str(path), '-c']
    for key in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
        directory = os.environ.get(key)
        if directory:
            for suffix in ('Git/bin/bash.exe', 'Programs/Git/bin/bash.exe'):
                path = Path(directory) / suffix
                if path.is_file():
                    return [str(path), '-c']
    powershell = system_root() / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    return [str(powershell), '-NoProfile', '-Command']


def system_root() -> Path:
    root = os.environ.get('SystemRoot', '')
    return Path(root) if root and Path(root).is_absolute() else Path('C:/Windows')


def statusline_command(root: Path, record: Path) -> dict:
    if getattr(sys, "frozen", False):
        args = [Path(sys.executable).resolve().as_posix(), "--statusline"]
    else:
        args = [default_python(root), (root / "hooks/shion_statusline.py").as_posix()]
    args += ["--record", record.as_posix()]
    if statusline_shell()[-1] == '-Command':
        command = '& ' + ' '.join("'" + arg.replace("'", "''") + "'" for arg in args)
    else:
        command = shlex.join(args)
    return {"type": "command", "command": command}


def _snapshot(path):
    raw = path.read_bytes() if path.exists() else None
    data = json.loads(raw.decode("utf-8-sig")) if raw is not None else {}
    validate(data)
    if raw is not None:
        statusline_span(raw)  # Reject ambiguous top-level duplicate keys.
    return data, raw


def _is_own_statusline(value, record: Path):
    """Shion's relay names this connection's record file; another tool's --statusline flag does not count."""
    command = value.get('command') if isinstance(value, dict) else None
    return (isinstance(command, str) and '--record' in command and record.as_posix() in command
            and ('--statusline' in command or 'shion_statusline.py' in command))


def runtime_command(root: Path = ROOT) -> tuple[str, str]:
    """第二项是 args 的前缀：源码脚本或打包后的 --hook；保持原有 command + args 结构。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().as_posix(), "--hook"
    return default_python(root.resolve()), default_hook_script(root.resolve())


class ConnectionStatus(NamedTuple):
    state: str  # connected / disconnected / stale / error
    detail: str = ""
    reason: str = ""  # "conflict"：statusLine 或安装记录被改过，connect() 会拒绝覆盖，要先断开再连接


class HookConnection:
    """菜单与 CLI 共用的配置服务；构造不读文件，路径可全部注入。"""
    def __init__(self, user: Path | None = None, project: Path | None = None, root: Path = ROOT):
        self.user = user if user is not None else user_settings_path()
        self.project = project if project is not None else root / ".claude" / "settings.local.json"
        self.root = root
        self.record = self.user.with_name(self.user.name + ".shion-statusline.json")

    def _record(self, settings):
        record, raw = _snapshot(self.record)
        if record:
            if (type(record.get('version')) is not int or record['version'] != 1
                    or 'original_raw' not in record or not isinstance(record.get("installed"), dict)
                    or record['installed'].get('type') != 'command'
                    or not isinstance(record['installed'].get('command'), str)
                    or not isinstance(record.get("original_raw"), (str, type(None)))
                    or settings.get("statusLine") != record["installed"]):
                raise ValueError("statusLine 或安装记录已变化，拒绝覆盖；请先核对差异")
            if record['original_raw'] is not None:
                json.loads(record['original_raw'])
        elif _is_own_statusline(settings.get('statusLine'), self.record):
            raise ValueError("statusLine 安装记录缺失，拒绝覆盖")
        return record, raw

    def inspect(self) -> ConnectionStatus:
        try:
            settings = load(self.user)
            own = [(event, group, h) for event, groups in settings.get("hooks", {}).items()
                   for group in groups for h in group["hooks"] if _is_shion(h)]
            record, _ = _snapshot(self.record)
            if not own and not record and not _is_own_statusline(settings.get('statusLine'), self.record):
                return ConnectionStatus("disconnected")
            try:
                self._record(settings)
            except ValueError:
                return ConnectionStatus("stale", reason="conflict")
            if (not record or settings.get("statusLine", {}).get('command') !=
                    statusline_command(self.root, self.record)['command']
                    or (not getattr(sys, "frozen", False)
                        and not (self.root / "hooks/shion_statusline.py").is_file())):
                return ConnectionStatus("stale")
            if len(own) != len(EVENTS):
                return ConnectionStatus("stale")
            try:
                command, prefix = runtime_command(self.root)
            except ValueError:
                return ConnectionStatus("stale")
            if not Path(command).is_file() or (prefix != "--hook" and not Path(prefix).is_file()):
                return ConnectionStatus("stale")
            expected = merge({}, command, prefix)["hooks"]
            for event in EVENTS:
                matches = [(g, h) for e, g, h in own if e == event]
                want = expected[event][0]
                if len(matches) != 1:
                    return ConnectionStatus("stale")
                group, hook = matches[0]
                # statusMessage 的语言不影响是否已连接；保留安装时的语言规则。
                if (any(hook.get(k) != v for k, v in want["hooks"][0].items())
                        or group.get("matcher") != want.get("matcher")
                        or (event in STATUS_EVENTS and not isinstance(hook.get("statusMessage"), str))):
                    return ConnectionStatus("stale")
            return ConnectionStatus("connected")
        except (ValueError, OSError) as exc:
            return ConnectionStatus("error", str(exc))

    def connect(self, lang: str = "zh", command_override=None, migrate=True) -> WriteResult:
        user, user_raw = _snapshot(self.user)
        project, project_raw = _snapshot(self.project) if migrate else ({}, None)
        record, record_raw = self._record(user)
        command, prefix = runtime_command(self.root)
        if command_override is not None:
            command, prefix = command_override
        if not Path(command).is_file() or (prefix != "--hook" and not Path(prefix).is_file()):
            raise ValueError("诗音的运行路径已失效")
        if not getattr(sys, 'frozen', False) and not (self.root / 'hooks/shion_statusline.py').is_file():
            raise ValueError("诗音的 statusLine 路径已失效")
        installed = merge(user, command, prefix, status_message(lang, self.root))
        line = statusline_command(self.root, self.record)
        if not record:
            text, span = statusline_span(user_raw or b"{}")
            record = {"version": 1, "original_raw": text[slice(*span)] if span else None,
                      "installed": line}
        original = json.loads(record['original_raw']) if record['original_raw'] is not None else None
        if isinstance(original, dict):
            line = {**original, **line}  # Keep layout options such as padding.
        updated = {**record, "installed": line}
        installed["statusLine"] = line
        # 先移除旧项目条目，避免同一事件双发；失败由 apply_changes 恢复。
        edits = [(self.record, json.loads(record_raw) if record_raw else {}, updated)]
        expected = {self.user: user_raw, self.record: record_raw}
        if migrate:
            edits.append((self.project, project, remove(project)))
            expected[self.project] = project_raw
        edits.append((self.user, user, installed))
        return apply_changes(edits, expected_raw=expected)

    def disconnect(self) -> WriteResult:
        current, current_raw = _snapshot(self.user)
        try:
            record, record_raw = self._record(current)
        except ValueError:
            return self._disconnect_lenient(current, current_raw)
        restored = remove(current)
        raw_after = {}
        if record:
            original = record["original_raw"]
            if original is None:
                restored.pop("statusLine", None)
            else:
                restored["statusLine"] = json.loads(original)
                raw = (json.dumps(restored, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
                text, span = statusline_span(raw)
                raw_after[self.user] = (text[:span[0]] + original + text[span[1]:]).encode("utf-8")
        result = apply_changes([(self.user, current, restored), (self.record, record, {})], raw_after=raw_after,
                               expected_raw={self.user: current_raw, self.record: record_raw})
        self._cleanup_statusline_files()
        return result

    def _disconnect_lenient(self, current, current_raw) -> WriteResult:
        """statusLine or the record changed by hand: still remove hooks; never overwrite someone else's statusLine."""
        record_raw = self.record.read_bytes() if self.record.exists() else None
        try:
            record = json.loads(record_raw.decode('utf-8-sig')) if record_raw is not None else {}
            original = record.get('original_raw') if isinstance(record, dict) else None
            original_value = json.loads(original) if isinstance(original, str) else None
        except (ValueError, UnicodeError, RecursionError):
            record, original, original_value = None, None, None
        restored = remove(current)
        line = current.get('statusLine')
        kept = 'statusLine' in current and not _is_own_statusline(line, self.record)
        if not kept and 'statusLine' in current:
            if original_value is not None:
                restored['statusLine'] = original_value
            else:
                restored.pop('statusLine', None)
        edits = [(self.user, current, restored)]
        usable = isinstance(record, dict)
        if record_raw is not None and usable:
            edits.append((self.record, record, {}))
        result = apply_changes(edits, expected_raw={self.user: current_raw, self.record: record_raw})
        if record_raw is not None and not usable:
            # Unparseable record: keep it as a backup instead of deleting it.
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            backup = self.record.with_name(f"{self.record.name}.shion-backup-{stamp}")
            if self.record.read_bytes() == record_raw:
                os.replace(self.record, backup)
                result = result._replace(backups=result.backups + (backup,))
        self._cleanup_statusline_files()
        return result._replace(kept_statusline=kept)

    def _cleanup_statusline_files(self):
        """断开后删除内容为 {} 的记录文件和 statusLine 输出缓存（只在本机数据目录）。"""
        try:
            if self.record.is_file() and json.loads(self.record.read_text(encoding='utf-8')) == {}:
                self.record.unlink()
        except (OSError, ValueError):
            pass
        directory = os.environ.get('SHION_DATA_DIR')
        base = Path(directory) if directory else Path(os.environ.get('APPDATA', '')) / 'Shion'
        # Per-project caches, the pre-2.1 single cache and any interrupted temporary file.
        for pattern in ('statusline-last*.bin', 'statusline-last*.tmp'):
            try:
                paths = list(base.glob(pattern)) if base.is_dir() else []
            except OSError:
                paths = []
            for path in paths:
                try:
                    if path.is_file() and not path.is_symlink():
                        path.unlink()
                except OSError:
                    pass


def run(action: str, settings_path: str | None, python: str | None = None, script: str | None = None,
        lang: str | None = None) -> int:
    path = Path(settings_path) if settings_path else user_settings_path()
    if action == "uninstall" and not path.exists():
        print(f"没有需要卸载的：{path} 不存在")
        return 0
    try:
        if settings_path is None:
            connection = HookConnection()
            result = connection.connect(lang if lang in LANGS else save_language()) if action == "install" else connection.disconnect()
            print(f"已{'安装' if action == 'install' else '卸载'}：{path}" +
                  (f"（备份：{', '.join(map(str, result.backups))}）" if result.backups else ""))
            if result.kept_statusline:
                print("statusLine 已被改动过，未修改它。")
            return 0
        connection = HookConnection(user=path)
        result = (connection.connect(lang if lang in LANGS else save_language(),
                                     (python or default_python(), script or default_hook_script()), migrate=False)
                  if action == 'install' else connection.disconnect())
        backup = result.backups[0] if result.backups else None
    except (ValueError, OSError) as e:  # json.JSONDecodeError 是 ValueError
        outcome = "请按备份位置检查并恢复文件" if "恢复失败" in str(e) else "原文件未被改写"
        print(f"失败：{path}（{e}）；{outcome}", file=sys.stderr)
        return 1
    print(f"已{'安装' if action == 'install' else '卸载'}：{path}" + (f"（备份：{backup.name}）" if backup else ""))
    if result.kept_statusline:
        print("statusLine 已被改动过，未修改它。")
    return 0
