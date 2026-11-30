"""Replace an installed Shion bundle after every Shion process exits, keeping verified backups.

Normally launched by start_replacer.cmd (rendered by tools/replacer/make_cmd.py into build/<version>/).
Standard library only and a single file: the .cmd runs it with ``python -I``, which does not put the
script's own directory on sys.path.

    python -I replace_when_idle.py --version 3.3.1 --source <dist/Shion> --target <installed dir> \
        --evidence <build/<version>> [--wait 600]
    python -I replace_when_idle.py --write-manifest --version 3.3.1 --source <dist/Shion> --evidence <dir>

Nothing is ever force-closed: the replacer waits, tells the user which Shion process is still running
and how to quit it, and gives up after --wait seconds.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time

VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
POLL_SECONDS = 2.0       # interval between process checks
CONFIRM_CHECKS = 2       # consecutive empty checks before Shion counts as exited (hooks start and stop all the time)
PROGRESS_SECONDS = 30.0  # how often "已等待 …" is printed while something is still running
HOOK_GRACE = 5.0         # a --hook/--statusline process younger than this is waited for but not shown

# One Win32_Process query for everything: parent names come from the same snapshot.
# -InputObject keeps the output a JSON array even with zero or one process (Windows PowerShell 5.1
# would unroll a one-element array sent down the pipeline).
PS_LIST = "; ".join((
    "$ErrorActionPreference = 'Stop'",
    "[Console]::OutputEncoding = [Text.Encoding]::UTF8",
    "$all = @(Get-CimInstance Win32_Process)",
    "$names = @{}",
    "foreach ($p in $all) { $names[[int]$p.ProcessId] = $p.Name }",
    "$shion = @($all | Where-Object { $_.Name -eq 'Shion.exe' } | ForEach-Object "
    "{ [pscustomobject]@{ pid = [int]$_.ProcessId; cmd = $_.CommandLine; "
    "parent = $names[[int]$_.ParentProcessId] } })",
    "ConvertTo-Json -InputObject $shion -Compress -Depth 2",
))

KIND_BY_ARG = {
    "--chat-mcp": "chat_mcp",
    "--codex-observer": "codex",
    "--hook": "hook",
    "--statusline": "hook",
}
KIND_ORDER = ("main", "chat_mcp", "codex", "hook", "unknown")
KIND_TEXT = {
    "main": ("诗音本体", "右键托盘图标退出"),
    "chat_mcp": ("聊天联动", "从托盘完全退出 Claude 桌面端（只关窗口不行）"),
    "codex": ("Codex 观察端", "完全退出 Codex"),
    "hook": ("Claude Code hook", "CC 调用工具时的短命进程，通常几秒内自行退出"),
    "unknown": ("其他 Shion 进程", "在任务管理器里确认"),
}
SHOW_PIDS = ("main", "unknown")


@dataclass(frozen=True)
class Paths:
    version: str
    evidence: Path
    source: Path
    target: Path
    manifest: Path
    stage: Path
    backup: Path
    failed: Path
    data: Path
    data_backup: Path

    @classmethod
    def build(cls, version, source, target, evidence, data, manifest=None, stamp=None) -> "Paths":
        stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        evidence, source, target, data = (_absolute(p) for p in (evidence, source, target, data))
        manifest = _absolute(manifest) if manifest else evidence / "source-manifest.json"
        parent, name = target.parent, target.name
        return cls(
            version=version, evidence=evidence, source=source, target=target, manifest=manifest,
            stage=parent / f"{name}-staging-{version}-{stamp}",
            backup=parent / f"{name}-before-{version}-{stamp}",
            failed=parent / f"{name}-failed-{version}-{stamp}",
            data=data,
            data_backup=data.with_name(f"{data.name}-appdata-before-{version}-{stamp}"),
        )


def _absolute(path) -> Path:
    if not Path(path).is_absolute():
        raise ValueError(f"Replacement requires absolute paths: {path}")
    # abspath only normalises "..": unlike resolve() it does not follow reparse points,
    # so check_path still sees them.
    return Path(os.path.abspath(path))


def report(paths: Paths, state, **details):
    status = paths.evidence / "status.json"
    temp = status.with_suffix(".json.tmp")
    safe = json.dumps({
        "state": state,
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        **details,
    }, ensure_ascii=False, indent=2)
    profile = os.environ.get("USERPROFILE")
    if profile:
        safe = safe.replace(json.dumps(profile, ensure_ascii=False)[1:-1], "<user>")
    temp.write_text(safe + "\n", encoding="utf-8")
    os.replace(temp, status)


def check_path(path):
    for part in (path, *path.parents):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError("A source or destination path contains a reparse point.")


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inventory(root: Path) -> dict:
    check_path(root)
    result, pending = {}, [root]
    while pending:
        for entry in os.scandir(pending.pop()):
            if entry.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise RuntimeError(f"reparse entry: {entry.path}")
            if entry.is_dir(follow_symlinks=False):
                pending.append(Path(entry.path))
            elif entry.is_file(follow_symlinks=False):
                rel = Path(entry.path).relative_to(root).as_posix()
                result[rel] = file_hash(Path(entry.path))
            else:
                raise RuntimeError("Unsupported filesystem entry.")
    return result


def equal(a: dict, b: dict, what: str):
    if a.keys() != b.keys():
        raise RuntimeError(f"{what}: file list mismatch ({len(a)} vs {len(b)})")
    bad = [k for k in a if a[k] != b[k]]
    if bad:
        raise RuntimeError(f"{what}: SHA-256 mismatch for {len(bad)} file(s).")


# ---------------------------------------------------------------- Shion processes

class ShionRunning(RuntimeError):
    def __init__(self, processes):
        super().__init__("Shion is still running. Quit Shion and any clients using it.")
        self.processes = list(processes)


def classify(cmd) -> str:
    """Kind of a Shion.exe process from its command line (see shion/__main__.py)."""
    if cmd is None:  # elevated processes hide their command line
        return "unknown"
    text = cmd.strip()
    if text.startswith('"'):
        end = text.find('"', 1)
        if end < 0:
            return "unknown"
        rest = text[end + 1:]
    else:
        parts = text.split(None, 1)
        rest = parts[1] if len(parts) > 1 else ""
    args = rest.split()
    if not args:
        return "main"
    return KIND_BY_ARG.get(args[0], "unknown")


def list_shion_processes(run=subprocess.run) -> list[dict]:
    """[{pid, kind, parent}] for every running Shion.exe. Command lines never leave this function."""
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        done = run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", PS_LIST],
                   capture_output=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError("Could not check whether Shion is running.") from error
    if done.returncode:
        raise RuntimeError("Could not check whether Shion is running.")
    text = (done.stdout or b"").decode("utf-8", "replace").strip().lstrip("\ufeff")
    if not text:
        return []
    try:
        items = json.loads(text)
        if isinstance(items, dict):
            items = [items]
        return [{"pid": int(item["pid"]), "kind": classify(item.get("cmd")), "parent": item.get("parent") or None}
                for item in items]
    except (ValueError, TypeError, KeyError) as error:
        raise RuntimeError("Could not read the Shion process list.") from error


def format_blockers(procs, first_seen, now, hook_grace=HOOK_GRACE) -> list[str]:
    """One line per kind: count, PIDs or parents, and what to do. Young hook processes are left out."""
    groups: dict[str, list[dict]] = {}
    for proc in procs:
        if proc["kind"] == "hook" and now - first_seen.get(proc["pid"], now) < hook_grace:
            continue
        groups.setdefault(proc["kind"], []).append(proc)
    lines = []
    for kind in KIND_ORDER:
        group = sorted(groups.get(kind, ()), key=lambda p: p["pid"])
        if not group:
            continue
        label, advice = KIND_TEXT[kind]
        head = label if kind == "main" and len(group) == 1 else f"{label} ×{len(group)}"
        if kind in SHOW_PIDS:
            head += "（PID " + "、".join(str(p["pid"]) for p in group) + "）"
        else:
            parents = sorted({p["parent"] for p in group if p["parent"]})
            if parents:
                head += "（由 " + "、".join(parents) + " 拉起）"
        gap = "" if head.endswith("）") else " "
        lines.append(f"  · {head}{gap}→ {advice}")
    return lines


def _clock_text(seconds) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def require_shion_closed(probe=None, sleep=time.sleep):
    """Two empty checks POLL_SECONDS apart; a single one can fall between two hook processes."""
    probe = probe or list_shion_processes
    for check in range(CONFIRM_CHECKS):
        if check:
            sleep(POLL_SECONDS)
        procs = probe()
        if procs:
            raise ShionRunning(procs)


def wait_until_shion_exits(seconds, probe=None, clock=time.monotonic, sleep=time.sleep, out=print):
    probe = probe or list_shion_processes
    start = clock()
    deadline = start + seconds
    next_progress = start + PROGRESS_SECONDS
    first_seen: dict[int, float] = {}
    shown: list[str] = []
    empty_checks = 0
    while True:
        procs = probe()
        now = clock()
        alive = {p["pid"] for p in procs}
        first_seen = {pid: first_seen.get(pid, now) for pid in alive}
        if not procs:
            empty_checks += 1
            if empty_checks >= CONFIRM_CHECKS:
                if shown:
                    out("诗音已全部退出，开始替换。")
                return
        else:
            empty_checks = 0
            if now >= deadline:
                raise ShionRunning(procs)
            lines = format_blockers(procs, first_seen, now)
            if lines != shown:
                if lines:
                    out("检测到诗音仍在运行：")
                    for line in lines:
                        out(line)
                shown = lines
            if now >= next_progress:
                out(f"已等待 {_clock_text(now - start)} / {_clock_text(seconds)} …")
                while next_progress <= now:
                    next_progress += PROGRESS_SECONDS
        sleep(POLL_SECONDS)


# ---------------------------------------------------------------- replacement

def restore_old(paths: Paths, moved_new, old):
    # A short retry handles a transient file lock without stopping any process.
    for attempt in range(10):
        try:
            if moved_new:
                paths.target.rename(paths.failed)
                moved_new = False
            paths.backup.rename(paths.target)
            break
        except OSError:
            if attempt == 9:
                raise
            time.sleep(0.5)
    equal(old, inventory(paths.target), "restored installation")


def replace(paths: Paths, probe=None, sleep=time.sleep):
    require_shion_closed(probe, sleep)
    data = paths.data
    for path in (paths.source, paths.target, paths.stage, paths.backup, paths.failed, data, paths.data_backup):
        if not path.is_absolute():
            raise RuntimeError("Replacement requires absolute paths.")
        check_path(path)
    for path in (paths.stage, paths.backup, paths.failed, paths.data_backup):
        if path.exists():
            raise RuntimeError(f"Will not overwrite existing directory: {path}")
    if not (data / "state.json").is_file():
        raise RuntimeError("The Shion save is missing. Installation was left in place.")
    if not (paths.source / "Shion.exe").is_file() or not (paths.target / "Shion.exe").is_file():
        raise RuntimeError("Shion.exe is missing from the source or the installed bundle.")

    expected = json.loads(paths.manifest.read_text(encoding="utf-8"))
    equal(expected, inventory(paths.source), "built package")
    old = inventory(paths.target)
    if old == expected:
        raise RuntimeError(f"The verified {paths.version} bundle is already installed.")

    data_before = inventory(data)
    paths.data_backup.parent.mkdir(exist_ok=True)
    shutil.copytree(data, paths.data_backup)
    equal(data_before, inventory(paths.data_backup), "data backup")
    shutil.copytree(paths.source, paths.stage)
    equal(expected, inventory(paths.stage), "staged package")
    equal(old, inventory(paths.target), "installation before replacement")
    equal(data_before, inventory(data), "data before replacement")
    require_shion_closed(probe, sleep)

    try:
        paths.target.rename(paths.backup)
        paths.stage.rename(paths.target)
        equal(expected, inventory(paths.target), "installed package")
        equal(old, inventory(paths.backup), "old package backup")
        equal(data_before, inventory(paths.data_backup), "data backup after replacement")
        equal(data_before, inventory(data), "original data after replacement")
    except (Exception, KeyboardInterrupt) as error:
        if not paths.backup.exists():
            raise
        try:
            restore_old(paths, not paths.stage.exists(), old)
        except Exception as rollback_error:
            raise RuntimeError(
                f"Replacement failed: {error}. Rollback could not be verified: {rollback_error}. "
                f"Check {paths.target}, {paths.backup} and {paths.failed}."
            ) from rollback_error
        raise RuntimeError(f"Replacement failed and the previous installation was restored: {error}") from error

    report(paths, "complete", installed_files=len(expected), old_files=len(old), saved_files=len(data_before),
           old_package=str(paths.backup), data_backup=str(paths.data_backup))
    print(f"Shion {paths.version} installed and verified. Previous package: {paths.backup}")
    print(f"Verified Shion data backup: {paths.data_backup}")


def write_manifest(source: Path, manifest: Path) -> int:
    if manifest.exists():
        print(f"Will not overwrite an existing manifest: {manifest}", file=sys.stderr)
        return 1
    if not (source / "Shion.exe").is_file():
        print("Shion.exe is missing from the source.", file=sys.stderr)
        return 1
    files = inventory(source)
    manifest.write_text(json.dumps(files, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {len(files)} file hashes to {manifest}")
    return 0


# ---------------------------------------------------------------- command line

def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Replace an installed Shion bundle once Shion has exited.")
    parser.add_argument("--version", required=True, help="version being installed, e.g. 3.3.1")
    parser.add_argument("--source", required=True, help="absolute path of the built bundle (dist/Shion)")
    parser.add_argument("--target", help="absolute path of the installed bundle to replace")
    parser.add_argument("--evidence", required=True, help="absolute directory for status.json and the lock")
    parser.add_argument("--manifest", help="SHA-256 manifest of the source (default: <evidence>/source-manifest.json)")
    parser.add_argument("--data", help="Shion save directory (default: %%APPDATA%%/Shion)")
    parser.add_argument("--wait", type=int, default=0, metavar="SECONDS")
    parser.add_argument("--write-manifest", action="store_true", help="only write the source manifest and exit")
    parser.add_argument("--confirm", action="store_true", help="ask for Enter before doing anything")
    args = parser.parse_args(argv)
    if not VERSION_RE.fullmatch(args.version):
        parser.error("--version must look like 3.3.1")
    if args.wait < 0:
        parser.error("--wait must be nonnegative")
    if not args.write_manifest and not args.target:
        parser.error("--target is required")
    if args.data is None:
        appdata = os.environ.get("APPDATA")
        if not appdata:
            parser.error("--data is required when APPDATA is not set")
        args.data = str(Path(appdata) / "Shion")
    for name in ("source", "target", "evidence", "manifest", "data"):
        value = getattr(args, name)
        if value is not None and not Path(value).is_absolute():
            parser.error(f"--{name} must be an absolute path")
    if not Path(args.evidence).is_dir():
        parser.error("--evidence must be an existing directory")
    return args


def confirmed(version, ask, out) -> bool:
    """True only after the user presses Enter; Ctrl+C or a closed stdin means no."""
    out(f"Shion {version} 替换器")
    out("请先退出诗音。如果用了 Claude 桌面端的聊天联动，也要从托盘退出 Claude。")
    out("确认后按回车开始检查（检测到仍在运行会告诉你是哪个），或按 Ctrl+C 取消。")
    try:
        ask("")
    except (EOFError, KeyboardInterrupt):
        out("已取消，没有做任何改动。")
        return False
    out("开始检查。校验和复制需要一些时间，看到结果前请不要关闭窗口。")
    return True


def main(argv=None, probe=None, clock=time.monotonic, sleep=time.sleep, out=print, ask=input):
    args = parse_args(argv)
    if args.write_manifest:
        evidence = _absolute(args.evidence)
        manifest = _absolute(args.manifest) if args.manifest else evidence / "source-manifest.json"
        return write_manifest(_absolute(args.source), manifest)
    if args.confirm and not confirmed(args.version, ask, out):
        return 2
    paths = Paths.build(args.version, args.source, args.target, args.evidence, args.data, args.manifest)
    # Exclusive creation prevents two copies of the replacer from racing.
    lock = paths.evidence / "replacement.lock"
    try:
        with lock.open("x"):
            pass
    except FileExistsError:
        out("没有替换：另一个替换器还在运行，或者上次被中断，留下了锁文件。")
        print(f"Replacement is already running or was interrupted. Check {lock}.", file=sys.stderr)
        return 1
    try:
        if args.wait:
            report(paths, "waiting", wait_seconds=args.wait)
            wait_until_shion_exits(args.wait, probe, clock, sleep, out)
        report(paths, "checking")
        replace(paths, probe, sleep)
        out("替换与校验已完成。")
        return 0
    except ShionRunning as error:
        out("仍有诗音进程在运行，这次没有替换：")
        for line in format_blockers(error.processes, {}, 0, hook_grace=0):
            out(line)
        print(f"Shion replacement stopped: {error}", file=sys.stderr)
        report(paths, "stopped", error=str(error), processes=error.processes)
        out(f"替换停止，请查看 {paths.evidence / 'status.json'}")
        return 1
    except Exception as error:
        print(f"Shion replacement stopped: {error}", file=sys.stderr)
        report(paths, "stopped", error=str(error))
        out(f"替换停止，请查看 {paths.evidence / 'status.json'}")
        return 1
    finally:
        lock.unlink()


def _tolerant_console():
    # -I ignores PYTHONIOENCODING; when output goes to a log file in a legacy code page,
    # an unencodable character must not crash the replacer halfway.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")


if __name__ == "__main__":
    _tolerant_console()
    sys.exit(main())
