import copy
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
spec = importlib.util.spec_from_file_location("hooks_config", TOOLS / "hooks_config.py")
hc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hc)

PY = "C:/p q/.venv/Scripts/python.exe"
SCRIPT = "C:/p q/hooks/shion_hook.py"
USER = {
    "model": "opusplan",
    "hooks": {
        "Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}],
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "check.sh"}]}],
        "PostToolUse": [{"hooks": [{"type": "command", "command": "post.sh"}]}],
    },
}


def shion_cmds(settings):
    """返回 (命令, 参数) 列表。"""
    return [
        (h["command"], tuple(h.get("args", ())))
        for groups in settings.get("hooks", {}).values()
        for g in groups
        for h in g["hooks"]
        if hc._is_shion(h)
    ]


def test_merge_into_empty():
    out = hc.merge({}, PY, SCRIPT)
    assert set(out["hooks"]) == set(hc.EVENTS)
    assert (PY, ("-I", "-c", hc.BOOTSTRAP, SCRIPT, "SessionStart")) in shion_cmds(out)
    assert (PY, ("-I", "-c", hc.BOOTSTRAP, SCRIPT, "PostToolUseFailure")) in shion_cmds(out)
    packaged = hc.merge({}, "C:/p q/Shion.exe", "--hook")
    assert ("C:/p q/Shion.exe", ("--hook", "Stop")) in shion_cmds(packaged)  # 打包版的形式不变
    assert all("command" in h and "args" in h for g in out["hooks"].values() for x in g for h in x["hooks"])
    assert out["hooks"]["PreToolUse"][0]["matcher"] == "*"
    assert out["hooks"]["PostToolUse"][0]["matcher"] == "*"
    assert out["hooks"]["PreToolUse"][0]["hooks"][0]["timeout"] == 1900  # 比暂停上限长
    assert out["hooks"]["PostToolUse"][0]["hooks"][0]["timeout"] == 1900  # PostToolUse 也是暂停检查点
    assert out["hooks"]["SessionStart"][0]["hooks"][0]["timeout"] == 15


def test_merge_keeps_user_config_and_is_idempotent():
    original = copy.deepcopy(USER)
    once = hc.merge(USER, PY, SCRIPT)
    assert USER == original  # 不改入参
    assert once["model"] == "opusplan"
    assert once["hooks"]["PostToolUse"][0] == USER["hooks"]["PostToolUse"][0]
    assert once["hooks"]["Stop"][0] == USER["hooks"]["Stop"][0]
    assert once["hooks"]["PreToolUse"][0] == USER["hooks"]["PreToolUse"][0]
    twice = hc.merge(once, PY, SCRIPT)
    assert twice == once
    assert len(shion_cmds(twice)) == len(hc.EVENTS)


def test_remove_restores_original():
    assert hc.remove(hc.merge(USER, PY, SCRIPT)) == USER
    assert hc.remove(hc.merge({}, PY, SCRIPT)) == {}
    assert hc.remove({"model": "x"}) == {"model": "x"}


def test_merge_rejects_bad_shapes():
    with pytest.raises(ValueError):
        hc.merge({"hooks": []}, PY, SCRIPT)
    with pytest.raises(ValueError):
        hc.merge({"hooks": {"Stop": {}}}, PY, SCRIPT)


def run_script(name, path):
    # 子进程按 UTF-8 输出、这里按 UTF-8 解码：默认的 gbk 解码偶发 UnicodeDecodeError，读线程崩掉后 stderr 变 None。
    return subprocess.run(
        [sys.executable, str(TOOLS / name), "--settings", str(path)], capture_output=True, text=True,
        encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def test_scripts_roundtrip_with_backup(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps(USER), encoding="utf-8")
    assert run_script("install_hooks.py", p).returncode == 0
    installed = json.loads(p.read_text(encoding="utf-8"))
    assert len(shion_cmds(installed)) == len(hc.EVENTS)
    backups = list(tmp_path.glob("settings.json.shion-backup-*"))
    assert len(backups) == 1 and json.loads(backups[0].read_text(encoding="utf-8")) == USER
    assert run_script("uninstall_hooks.py", p).returncode == 0
    assert json.loads(p.read_text(encoding="utf-8")) == USER


def test_install_creates_missing_file(tmp_path):
    p = tmp_path / "sub" / "settings.local.json"
    assert run_script("install_hooks.py", p).returncode == 0
    assert len(shion_cmds(json.loads(p.read_text(encoding="utf-8")))) == len(hc.EVENTS)


def test_corrupt_json_not_touched(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{坏", encoding="utf-8")
    for script in ("install_hooks.py", "uninstall_hooks.py"):
        r = run_script(script, p)
        assert r.returncode == 1 and "未被改写" in r.stderr
    assert p.read_text(encoding="utf-8") == "{坏"
    assert list(tmp_path.glob("*backup*")) == []


def test_default_python_is_absolute_venv_path(tmp_path):
    with pytest.raises(ValueError):
        hc.default_python(tmp_path)
    exe = tmp_path / ".venv" / "Scripts" / "python.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert hc.default_python(tmp_path) == exe.as_posix()
    assert hc.default_hook_script(tmp_path) == (tmp_path / "hooks" / "shion_hook.py").as_posix()


def test_old_quoted_and_shell_format_still_recognised_and_removed():
    old = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": 'python "C:/x/hooks/shion_hook.py" Stop'}]}]}}
    new = hc.merge(old, PY, SCRIPT)
    assert len(shion_cmds(new)) == len(hc.EVENTS)  # 旧条目被替换，不重复
    assert hc.remove(old) == {}


def test_uninstall_missing_or_unchanged_file_is_not_written(tmp_path):
    missing = tmp_path / "none.json"
    assert run_script("uninstall_hooks.py", missing).returncode == 0
    assert not missing.exists()
    p = tmp_path / "s.json"
    p.write_text('{"model":"x"}', encoding="utf-8")
    assert run_script("uninstall_hooks.py", p).returncode == 0
    assert p.read_text(encoding="utf-8") == '{"model":"x"}'
    assert list(tmp_path.glob("*backup*")) == []


def test_bom_settings_are_readable(tmp_path):
    p = tmp_path / "s.json"
    p.write_bytes(b"\xef\xbb\xbf" + b'{"model":"x"}')
    assert hc.load(p) == {"model": "x"}


# ---------------------------------------------------------------- 3.6 S3：hook 永远不阻断 CC
def run_entry(script, event, *, cwd=None, stdin=b"{}", env=None):
    """从生成出来的配置里取这个事件的命令，按 CC 的 exec 形式（参数列表、不经过 shell）执行。"""
    settings = json.loads(json.dumps(hc.merge({}, sys.executable, str(script))))
    entry, = [h for group in settings["hooks"][event] for h in group["hooks"]]
    assert '"' not in hc.BOOTSTRAP and "\n" not in hc.BOOTSTRAP
    assert chr(92) not in hc._BOOTSTRAP_SOURCE  # 源码里有反斜杠的话，拼成一行时会变样
    return subprocess.run([entry["command"], *entry["args"]], input=stdin, capture_output=True, shell=False,
                          cwd=cwd, env={**os.environ, **(env or {})}, timeout=30)


def note(result):
    lines = result.stderr.decode(errors="replace").strip().splitlines()
    return len(lines) == 1 and lines[0].startswith("Shion hook skipped: ")


@pytest.mark.parametrize("event", hc.EVENTS)
def test_missing_script_never_blocks(tmp_path, event):
    bare = subprocess.run([sys.executable, str(tmp_path / "shion_hook.py"), event], capture_output=True)
    assert bare.returncode == 2  # 旧形式：解释器自己报 2，CC 会当成阻断
    r = run_entry(tmp_path / "shion_hook.py", event)
    assert r.returncode == 0 and r.stdout == b"" and note(r)


@pytest.mark.parametrize("body,message", [
    ("def broken(:", True), ("import no_such_module_here", True), ("raise RuntimeError('x')", True),
    ("import sys; sys.exit(2)", True), ("raise SystemExit('拦住')", True), ("raise KeyboardInterrupt", True),
    ("import sys; sys.exit(0)", False), ("import sys; sys.exit()", False), ("pass", False),
])
def test_script_failures_never_block(tmp_path, body, message):
    script = tmp_path / "shion_hook.py"
    script.write_text(body, encoding="utf-8")
    r = run_entry(script, "PreToolUse")
    assert r.returncode == 0 and r.stdout == b""
    assert note(r) if message else r.stderr == b""


def test_a_directory_in_place_of_the_script_never_blocks(tmp_path):
    (tmp_path / "shion_hook.py").mkdir()
    r = run_entry(tmp_path / "shion_hook.py", "Stop")
    assert r.returncode == 0 and note(r)


def test_script_sees_the_same_argv_and_file_as_a_direct_run(tmp_path):
    folder = tmp_path / "带 空格 的 目录"
    folder.mkdir()
    script = folder / "shion_hook.py"
    script.write_text("import sys, json\nsys.stdout.write(json.dumps([sys.argv, __file__, __name__, "
                      "sys.stdin.buffer.read().decode()]))", encoding="utf-8")
    direct = subprocess.run([sys.executable, str(script), "Stop"], input=b"{}", capture_output=True)
    r = run_entry(script, "Stop")
    assert r.returncode == 0 and r.stderr == b""
    assert json.loads(r.stdout) == json.loads(direct.stdout) == [[str(script), "Stop"], str(script), "__main__", "{}"]


def test_modules_in_the_working_directory_are_not_imported(tmp_path):
    work = tmp_path / "project"
    work.mkdir()
    for name in ("json", "runpy", "os", "shion"):
        (work / f"{name}.py").write_text("raise SystemExit('hijacked')", encoding="utf-8")
    script = tmp_path / "shion_hook.py"
    script.write_text("import json, sys; sys.stdout.write(json.dumps('ok'))", encoding="utf-8")
    r = run_entry(script, "PreToolUse", cwd=work)
    assert (r.returncode, r.stdout, r.stderr) == (0, b'"ok"', b"")


def test_generated_command_delivers_events_to_shion(tmp_path):
    from shion.server import ShionServer
    from tests.link_support import link
    events = []
    srv = ShionServer(lambda t, d, m=None: events.append((t, m)), lambda: "", port=0)
    srv.start()
    try:
        link(srv, tmp_path)
        r = run_entry(hc.default_hook_script(), "TaskCreated", stdin=b'{"session_id": "s", "task_id": "1"}',
                      env={"SHION_PORT": str(srv.port), "SHION_DATA_DIR": str(tmp_path)})
    finally:
        srv.stop()
    assert (r.returncode, r.stdout, r.stderr) == (0, b"", b"")
    assert events == [("task_created", {"session": "s", "task_id": "1"})]


def test_old_source_form_is_replaced_and_removed():
    old = {"hooks": {e: [{"hooks": [{"type": "command", "command": PY, "args": [SCRIPT, e]}]}] for e in hc.EVENTS}}
    assert len(shion_cmds(old)) == len(hc.EVENTS) and hc.remove(old) == {}
    new = hc.merge(old, PY, SCRIPT)
    assert len(shion_cmds(new)) == len(hc.EVENTS) and all(len(args) == 5 for _, args in shion_cmds(new))


@pytest.mark.parametrize("args", [
    ["-I", "-c", "print(1)", SCRIPT, "Stop"], ["-I", "-c", "print(1)"],
    ["-I", "-c", hc.BOOTSTRAP, "C:/x/other.py", "Stop"], ["-I", "-c", hc.BOOTSTRAP, SCRIPT, "NotAnEvent"],
    ["-c", "import runpy", "-x", SCRIPT, "Stop"],
])
def test_foreign_inline_python_is_preserved(args):
    settings = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": PY, "args": args}]}]}}
    assert hc.remove(settings) == settings
