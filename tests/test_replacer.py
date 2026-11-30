"""tools/replacer：替换器和 cmd 生成器。不真正调用 PowerShell，进程列表全部注入。"""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent / "tools" / "replacer"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclass 需要在 sys.modules 里找到所属模块
    spec.loader.exec_module(module)
    return module


rw = _load("replace_when_idle")
mc = _load("make_cmd")


class FakeTime:
    """clock 和 sleep 共用一个假时间。"""

    def __init__(self):
        self.now = 1000.0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class Probe:
    """按顺序返回进程列表；用完后一直返回最后一个。"""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        index = min(self.calls, len(self.results)) - 1
        return [dict(p) for p in self.results[index]]


def proc(pid, kind, parent=None):
    return {"pid": pid, "kind": kind, "parent": parent}


MAIN = proc(100, "main", "explorer.exe")
HOOK = proc(300, "hook", "claude.exe")


# ---------------------------------------------------------------- classify

@pytest.mark.parametrize("cmd, kind", [
    ('"X:\\apps\\Shion\\Shion.exe"', "main"),
    ('"X:\\apps\\Shion\\Shion.exe"  ', "main"),
    ("X:\\apps\\Shion\\Shion.exe", "main"),
    ('"X:\\apps\\Shion\\Shion.exe" --chat-mcp', "chat_mcp"),
    ('"X:\\apps\\Shion\\Shion.exe" --codex-observer --flag', "codex"),
    ('"X:\\apps\\Shion\\Shion.exe" --hook PreToolUse', "hook"),
    ("X:\\apps\\Shion\\Shion.exe --statusline", "hook"),
    ('"X:\\apps\\Shion\\Shion.exe" --snapshot out.png', "unknown"),
    ('"X:\\apps\\Shion\\Shion.exe', "unknown"),
    (None, "unknown"),
])
def test_classify(cmd, kind):
    assert rw.classify(cmd) == kind


# ---------------------------------------------------------------- list_shion_processes

def _run_returning(stdout, code=0, seen=None):
    def run(cmd, **kwargs):
        if seen is not None:
            seen.append(cmd)
        return SimpleNamespace(returncode=code, stdout=stdout)
    return run


def test_list_parses_empty_single_and_array_and_drops_command_lines():
    assert rw.list_shion_processes(_run_returning(b"")) == []
    assert rw.list_shion_processes(_run_returning(b"[]\r\n")) == []
    single = json.dumps({"pid": 7, "cmd": '"X:\\S\\Shion.exe" --chat-mcp', "parent": "claude.exe"})
    assert rw.list_shion_processes(_run_returning(("\ufeff" + single).encode())) == [proc(7, "chat_mcp", "claude.exe")]
    many = json.dumps([
        {"pid": 1, "cmd": '"X:\\S\\Shion.exe"', "parent": None},
        {"pid": 2, "cmd": None, "parent": "services.exe"},
    ]).encode()
    result = rw.list_shion_processes(_run_returning(many))
    assert result == [proc(1, "main"), proc(2, "unknown", "services.exe")]
    assert all(set(p) == {"pid", "kind", "parent"} for p in result)


def test_list_errors_and_single_cim_query():
    with pytest.raises(RuntimeError):
        rw.list_shion_processes(_run_returning(b"", code=1))
    with pytest.raises(RuntimeError):
        rw.list_shion_processes(_run_returning(b"not json"))
    seen = []
    rw.list_shion_processes(_run_returning(b"[]", seen=seen))
    script = seen[0][-1]
    assert script.count("Get-CimInstance") == 1
    assert "-InputObject" in script


# ---------------------------------------------------------------- format_blockers

def test_format_blockers_merges_and_names_parents():
    procs = [
        proc(100, "main", "explorer.exe"),
        proc(201, "chat_mcp", "claude.exe"),
        proc(202, "chat_mcp", "claude.exe"),
        proc(400, "codex", "codex.exe"),
        proc(500, "unknown", None),
    ]
    lines = rw.format_blockers(procs, {}, 0)
    assert lines == [
        "  · 诗音本体（PID 100）→ 右键托盘图标退出",
        "  · 聊天联动 ×2（由 claude.exe 拉起）→ 从托盘完全退出 Claude 桌面端（只关窗口不行）",
        "  · Codex 观察端 ×1（由 codex.exe 拉起）→ 完全退出 Codex",
        "  · 其他 Shion 进程 ×1（PID 500）→ 在任务管理器里确认",
    ]


def test_format_blockers_hides_young_hooks():
    first_seen = {300: 10.0}
    assert rw.format_blockers([HOOK], first_seen, 14.0) == []
    assert len(rw.format_blockers([HOOK], first_seen, 16.0)) == 1
    assert "Claude Code hook ×1" in rw.format_blockers([HOOK], first_seen, 14.0, hook_grace=0)[0]


# ---------------------------------------------------------------- waiting

def test_wait_needs_two_consecutive_empty_checks():
    t = FakeTime()
    probe = Probe([], [HOOK], [], [])
    out = []
    rw.wait_until_shion_exits(600, probe, t.clock, t.sleep, out.append)
    assert probe.calls == 4
    assert out == []  # 刚出现的 hook 不显示，也就不需要"已全部退出"


def test_require_closed_checks_twice():
    t = FakeTime()
    with pytest.raises(rw.ShionRunning) as caught:
        rw.require_shion_closed(Probe([], [HOOK]), t.sleep)
    assert caught.value.processes == [HOOK]
    assert t.now == 1000.0 + rw.POLL_SECONDS
    rw.require_shion_closed(Probe([], []), t.sleep)


def test_wait_prints_on_change_and_every_30_seconds():
    t = FakeTime()
    chat = proc(201, "chat_mcp", "claude.exe")
    # 0..38 秒：只有本体（20 次）；40..58 秒：本体 + 聊天联动（10 次）；然后退出
    probe = Probe(*([[MAIN]] * 20 + [[MAIN, chat]] * 10 + [[], []]))
    out = []
    rw.wait_until_shion_exits(600, probe, t.clock, t.sleep, out.append)
    assert out == [
        "检测到诗音仍在运行：",
        "  · 诗音本体（PID 100）→ 右键托盘图标退出",
        "已等待 0:30 / 10:00 …",
        "检测到诗音仍在运行：",
        "  · 诗音本体（PID 100）→ 右键托盘图标退出",
        "  · 聊天联动 ×1（由 claude.exe 拉起）→ 从托盘完全退出 Claude 桌面端（只关窗口不行）",
        "诗音已全部退出，开始替换。",
    ]


def test_wait_shows_hook_after_five_seconds():
    t = FakeTime()
    probe = Probe(*([[HOOK]] * 4 + [[], []]))  # 0、2、4、6 秒
    out = []
    rw.wait_until_shion_exits(600, probe, t.clock, t.sleep, out.append)
    assert out[0] == "检测到诗音仍在运行："
    assert "Claude Code hook" in out[1]
    assert len(out) == 3


# ---------------------------------------------------------------- whole runs (tmp dirs)

def _setup(tmp_path, same=False):
    source = tmp_path / "dist" / "Shion"
    target = tmp_path / "apps" / "Shion-dev"
    data = tmp_path / "roaming" / "Shion"
    evidence = tmp_path / "build" / "v9.9.9"
    for folder in (source / "_internal", target, data, evidence):
        folder.mkdir(parents=True)
    (source / "Shion.exe").write_bytes(b"new exe")
    (source / "_internal" / "lib.pyd").write_bytes(b"new lib")
    if same:
        (target / "_internal").mkdir()
        (target / "Shion.exe").write_bytes(b"new exe")
        (target / "_internal" / "lib.pyd").write_bytes(b"new lib")
    else:
        (target / "Shion.exe").write_bytes(b"old exe")
        (target / "old.txt").write_bytes(b"old")
    (data / "state.json").write_text('{"x": 1}', encoding="utf-8")
    args = ["--version", "9.9.9", "--source", str(source), "--target", str(target),
            "--evidence", str(evidence), "--data", str(data)]
    return SimpleNamespace(source=source, target=target, data=data, evidence=evidence, args=args)


def _status(env):
    return json.loads((env.evidence / "status.json").read_text(encoding="utf-8"))


def _manifest(env):
    assert rw.main(env.args + ["--write-manifest"]) == 0
    assert (env.evidence / "source-manifest.json").is_file()


def test_replace_end_to_end(tmp_path):
    env = _setup(tmp_path)
    _manifest(env)
    t = FakeTime()
    assert rw.main(env.args, probe=Probe([]), clock=t.clock, sleep=t.sleep, out=lambda s: None) == 0
    assert (env.target / "Shion.exe").read_bytes() == b"new exe"
    assert not (env.target / "old.txt").exists()
    backups = sorted(p.name for p in env.target.parent.iterdir())
    assert len(backups) == 2 and backups[0] == "Shion-dev"
    before = env.target.parent / backups[1]
    assert before.name.startswith("Shion-dev-before-9.9.9-")
    assert (before / "old.txt").read_bytes() == b"old"
    data_backups = [p for p in env.data.parent.iterdir() if p.name.startswith("Shion-appdata-before-9.9.9-")]
    assert len(data_backups) == 1 and (data_backups[0] / "state.json").is_file()
    status = _status(env)
    assert status["state"] == "complete" and status["installed_files"] == 2
    assert not (env.evidence / "replacement.lock").exists()


def test_already_installed_changes_nothing(tmp_path):
    env = _setup(tmp_path, same=True)
    _manifest(env)
    t = FakeTime()
    assert rw.main(env.args, probe=Probe([]), clock=t.clock, sleep=t.sleep, out=lambda s: None) == 1
    assert "already installed" in _status(env)["error"]
    assert [p.name for p in env.target.parent.iterdir()] == ["Shion-dev"]
    assert [p.name for p in env.data.parent.iterdir()] == ["Shion"]


def test_timeout_records_processes(tmp_path):
    env = _setup(tmp_path)
    _manifest(env)
    t = FakeTime()
    out = []
    code = rw.main(env.args + ["--wait", "10"], probe=Probe([MAIN, HOOK]), clock=t.clock, sleep=t.sleep,
                   out=out.append)
    assert code == 1
    status = _status(env)
    assert status["state"] == "stopped"
    assert status["processes"] == [MAIN, HOOK]
    assert "仍有诗音进程在运行，这次没有替换：" in out
    assert any("Claude Code hook" in line for line in out)  # 超时清单里 hook 也列出
    assert (env.target / "Shion.exe").read_bytes() == b"old exe"
    assert not (env.evidence / "replacement.lock").exists()


@pytest.mark.parametrize("stop", [EOFError, KeyboardInterrupt])
def test_confirm_refused_changes_nothing(tmp_path, stop):
    env = _setup(tmp_path)
    _manifest(env)

    def ask(_):
        raise stop

    probe = Probe([])
    assert rw.main(env.args + ["--confirm"], probe=probe, out=lambda s: None, ask=ask) == 2
    assert probe.calls == 0
    assert sorted(p.name for p in env.evidence.iterdir()) == ["source-manifest.json"]
    assert [p.name for p in env.target.parent.iterdir()] == ["Shion-dev"]


def test_confirm_accepted_replaces(tmp_path):
    env = _setup(tmp_path)
    _manifest(env)
    t = FakeTime()
    asked, out = [], []
    code = rw.main(env.args + ["--confirm"], probe=Probe([]), clock=t.clock, sleep=t.sleep, out=out.append,
                   ask=asked.append)
    assert code == 0 and asked == [""]
    assert out[-1] == "替换与校验已完成。"


def test_write_manifest_refuses_overwrite(tmp_path):
    env = _setup(tmp_path)
    _manifest(env)
    assert rw.main(env.args + ["--write-manifest"]) == 1


@pytest.mark.parametrize("flag, value", [
    ("--version", "3.3"),          # 版本号格式不对
    ("--source", "dist/Shion"),    # 相对路径
    ("--target", None),            # 缺 --target
])
def test_bad_arguments(tmp_path, flag, value):
    args = list(_setup(tmp_path).args)
    index = args.index(flag)
    if value is None:
        del args[index:index + 2]
    else:
        args[index + 1] = value
    with pytest.raises(SystemExit):
        rw.parse_args(args)


# ---------------------------------------------------------------- make_cmd

TARGET = "X:\\apps\\Shion dev (test)\\Shion-dev"


def test_render_real_template():
    text = mc.render(mc.TEMPLATE.read_text(encoding="utf-8"), "3.3.1", TARGET)
    assert "@@" not in text
    assert 'set "SHION_VERSION=3.3.1"' in text
    assert f'set "SHION_TARGET={TARGET}"' in text
    assert text.count("\n") == text.count("\r\n") > 10
    assert text.rstrip().endswith("pause")
    assert text.isascii()
    assert " --confirm " in text
    lowered = text.lower()
    assert "taskkill" not in lowered and "stop-process" not in lowered
    assert '--evidence "%~dp0."' in text


@pytest.mark.parametrize("target", [
    "apps\\Shion-dev", "\\apps\\Shion-dev", "X:\\apps\\Shion-dev\\", 'X:\\a"b', "X:\\100%",
    "X:\\a&b", "X:\\a^b", "X:\\a|b", "X:\\a<b", "X:\\a!b", "X:\\a\nb",
])
def test_render_rejects_bad_targets(target):
    with pytest.raises(ValueError):
        mc.render("@@VERSION@@ @@TARGET@@", "3.3.1", target)


def test_render_rejects_non_ascii():
    template = mc.TEMPLATE.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        mc.render(template, "3.3.1", "X:\\应用\\Shion")
    with pytest.raises(ValueError):
        mc.render(template + "echo 中文\n", "3.3.1", TARGET)


@pytest.mark.skipif(os.name != "nt", reason="needs cmd.exe")
@pytest.mark.parametrize("codepage", [936, 437, 65001])
def test_rendered_cmd_runs_line_by_line(tmp_path, codepage):
    """真的交给 cmd 执行；调用 Python 的那行换成 echo，不会碰任何安装目录。"""
    lines = mc.render(mc.TEMPLATE.read_text(encoding="utf-8"), "3.3.1", TARGET).split("\r\n")
    calls = [i for i, line in enumerate(lines) if line.startswith('"%SHION_REPO%')]
    assert len(calls) == 1
    lines[calls[0]] = 'echo CALL "%SHION_VERSION%" "%SHION_TARGET%"'
    script = tmp_path / "start_replacer.cmd"
    script.write_bytes("\r\n".join(lines).encode("ascii"))
    done = subprocess.run(f"cmd /d /c chcp {codepage} >nul & call .\\{script.name}", cwd=tmp_path,
                          input=b"\r\n", capture_output=True, timeout=60,
                          creationflags=subprocess.CREATE_NEW_CONSOLE)  # 独立控制台，chcp 不影响测试进程
    text = (done.stdout + done.stderr).decode("ascii", "replace")
    assert f'CALL "3.3.1" "{TARGET}"' in text
    assert done.stderr == b""


def test_render_rejects_bad_version_and_template():
    with pytest.raises(ValueError):
        mc.render("@@VERSION@@ @@TARGET@@", "3.3", TARGET)
    with pytest.raises(ValueError):
        mc.render("@@VERSION@@ only", "3.3.1", TARGET)
    with pytest.raises(ValueError):
        mc.render("@@VERSION@@ @@TARGET@@ @@OTHER@@", "3.3.1", TARGET)


def test_make_cmd_main_writes_and_refuses_overwrite(tmp_path):
    out = tmp_path / "build" / "v3.3.1" / "start_replacer.cmd"
    argv = ["--version", "3.3.1", "--target", TARGET, "--out", str(out)]
    assert mc.main(argv) == 0
    data = out.read_bytes()
    assert not data.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in data and data.count(b"\n") == data.count(b"\r\n")
    assert mc.main(argv) == 1
