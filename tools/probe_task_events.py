"""S0 probe for 3.4: which fields do the task / subagent hook events carry.

Not product code. Everything it writes lives under the ignored
build/probe-task-events/ directory:
  proj/.claude/settings.json   hooks for this throwaway project only
  events.jsonl                 one line per hook call (shape only, see below)
  run-<phase>.txt              what `claude -p` printed for each phase
  report.md                    summary made by --report

Hooks are registered ONLY in proj/.claude/settings.json. The user-level
~/.claude/settings.json and Shion's own hooks are never read or written;
the headless runs use --setting-sources project so user hooks do not fire.

What the hook records (nothing else):
  - event name, phase label (set by this script), time
  - every key name and its type; strings only as their length; lists as
    their length plus the shape of the first few items; dicts recursively
    (tool_input, tool_response, ...)
  - one exception: for candidate title fields (key names containing
    subject / title / content / activeForm / description) the first 12
    characters, so we can tell which field is the title.
  - the top-level tool_name verbatim (a tool name is not private), and
    which hook group fired (--group, so overlapping matchers can be told
    apart)
  - SessionStart: only the top-level key names, to confirm that the
    session loaded this project's hooks.

The hook always exits 0 and never writes to stdout, whatever happens.

Usage:
  python tools/probe_task_events.py --setup     # make proj/ and its hooks
  python tools/probe_task_events.py --run       # setup + headless phases
  python tools/probe_task_events.py --report    # summarize events.jsonl
  (--hook is what the registered hook command calls)
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "build", "probe-task-events")
PROJ = os.path.join(BASE, "proj")
EVENTS = os.path.join(BASE, "events.jsonl")

CANDIDATE_MARKS = ("subject", "title", "content", "activeform", "active_form",
                   "description")
HEAD_CHARS = 12
MAX_DEPTH = 5
LIST_SAMPLE = 3


# ---------------------------------------------------------------- hook side

def _is_candidate(key: str) -> bool:
    k = key.lower()
    return any(m in k for m in CANDIDATE_MARKS)


def _shape(value, depth: int = 0, key: str = ""):
    """Key names and types only; strings -> length (+12 chars if candidate)."""
    if isinstance(value, bool):
        return "bool"
    if value is None:
        return "null"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        out = {"t": "str", "len": len(value)}
        if key and _is_candidate(key):
            out["head"] = value[:HEAD_CHARS]
        return out
    if depth >= MAX_DEPTH:
        return type(value).__name__
    if isinstance(value, dict):
        return {"t": "dict",
                "keys": {str(k): _shape(v, depth + 1, str(k))
                         for k, v in value.items()}}
    if isinstance(value, (list, tuple)):
        return {"t": "list", "len": len(value),
                "items": [_shape(v, depth + 1, key)
                          for v in list(value)[:LIST_SAMPLE]]}
    return type(value).__name__


def _hook(group: str = "") -> None:
    import json
    import time
    raw = sys.stdin.buffer.read()
    rec = {"ts": round(time.time(), 3),
           "phase": os.environ.get("SHION_PROBE_PHASE", "")[:32],
           "group": group[:32]}
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        rec["event"] = "?"
        rec["error"] = "bad_json"
        rec["raw_len"] = len(raw)
    else:
        if isinstance(data, dict):
            name = data.get("hook_event_name")
            # Event names are fixed identifiers from Claude Code, not content.
            rec["event"] = name if isinstance(name, str) else "?"
            tool = data.get("tool_name")
            if isinstance(tool, str):
                rec["tool_name"] = tool[:128]
            if rec["event"] == "SessionStart":
                rec["keys"] = [str(k) for k in data]
            else:
                rec["shape"] = _shape(data)
        else:
            rec["event"] = "?"
            rec["shape"] = _shape(data)
    os.makedirs(BASE, exist_ok=True)
    with open(EVENTS, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def hook_main(argv: list[str]) -> None:
    # Never print, never block: swallow everything and exit 0.
    try:
        sys.stdout = open(os.devnull, "w")
        sys.stderr = open(os.devnull, "w")
    except Exception:
        pass
    try:
        group = ""
        if "--group" in argv and argv.index("--group") + 1 < len(argv):
            group = argv[argv.index("--group") + 1]
        _hook(group)
    except BaseException:
        pass
    os._exit(0)


# ------------------------------------------------------------- setup / run

HOOK_EVENTS = ("SessionStart", "TaskCreated", "TaskCompleted",
               "SubagentStart", "SubagentStop")
# (group label, matcher). The plan's matcher; read-only tools so we can see
# whether tool events inside a subagent carry agent_id (Q5); and every tool,
# to see what the desktop Code tab's task list really calls. A tool matched
# by two groups is recorded twice, once per group.
POST_MATCHERS = (("post-task", "TaskCreate|TaskUpdate|TodoWrite"),
                 ("post-read", "Read|Glob|Grep"),
                 ("post-all", ".*"))


def _hook_command(group: str) -> dict:
    # exec form (command + args), same as tools/hooks_config.py: no shell, so
    # the quoting rules of PowerShell / bash do not matter. The --group arg
    # also keeps the commands distinct so Claude Code runs each of them.
    return {"type": "command", "command": sys.executable,
            "args": [os.path.abspath(__file__), "--hook", "--group", group],
            "timeout": 5}


def setup() -> None:
    import json
    os.makedirs(os.path.join(PROJ, ".claude"), exist_ok=True)
    hooks: dict = {ev: [{"hooks": [_hook_command(ev)]}] for ev in HOOK_EVENTS}
    hooks["PostToolUse"] = [{"matcher": m, "hooks": [_hook_command(g)]}
                            for g, m in POST_MATCHERS]
    settings = {"hooks": hooks}
    path = os.path.join(PROJ, ".claude", "settings.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(settings, fh, indent=2, ensure_ascii=False)
    for i, name in enumerate(("alpha.txt", "beta.txt", "gamma.txt"), 1):
        with open(os.path.join(PROJ, name), "w", encoding="utf-8") as fh:
            fh.write("".join(f"line {n}\n" for n in range(i * 2)))
    print(f"wrote {os.path.relpath(path, ROOT)}")


ALLOWED = ["TaskCreate", "TaskUpdate", "TaskList", "TaskGet", "TodoWrite",
           "Agent", "Task", "Read", "Glob", "Grep"]
DENIED = ["Bash", "Write", "Edit", "NotebookEdit", "WebFetch", "WebSearch"]

P1 = (
    "This is a hook test. Use the task tools (TaskCreate / TaskUpdate / "
    "TaskList), not TodoWrite.\n"
    "1. With TaskCreate make exactly 3 tasks, in this order, each with a "
    "subject, a description and an activeForm:\n"
    "   A) Count lines in alpha.txt  B) Count lines in beta.txt  "
    "C) Count lines in gamma.txt\n"
    "2. Do them one by one: TaskUpdate the task to in_progress, Read the "
    "file, then TaskUpdate it to completed.\n"
    "3. While doing task B, launch one Explore subagent that uses Glob to "
    "list the *.txt files in this folder.\n"
    "4. At the end call TaskList and print every task id with its status.\n"
    "Do not use Bash or edit files."
)
P2 = (
    "New round. With TaskCreate add 2 more tasks: D) Read alpha.txt again  "
    "E) Read beta.txt again. Do each (in_progress -> Read -> completed). "
    "Then call TaskList and print every task id with its status."
)
P3 = "/compact"
P4 = (
    "After compaction: call TaskList and print every task id with its status. "
    "Then TaskCreate one task F) Read gamma.txt again, do it "
    "(in_progress -> Read -> completed), and call TaskList once more."
)
P5 = (
    "This is a hook test. Use the TodoWrite tool (not TaskCreate) to make a "
    "3 item todo list: read alpha.txt, read beta.txt, read gamma.txt. Mark "
    "each in_progress, Read the file, mark it completed. If TodoWrite is not "
    "available to you, just say so and stop. Do not use Bash."
)


def _claude(phase: str, prompt: str, *, session: str, resume: bool) -> int:
    import shutil
    import subprocess
    exe = shutil.which("claude")
    if not exe:
        print("claude command not found; stopping.")
        return 127
    args = [exe, "-p", prompt, "--setting-sources", "project",
            "--strict-mcp-config", "--model", "sonnet",
            "--max-budget-usd", "1.5",
            "--allowedTools", *ALLOWED, "--disallowedTools", *DENIED]
    args += ["--resume", session] if resume else ["--session-id", session]
    env = dict(os.environ, SHION_PROBE_PHASE=phase)
    out = os.path.join(BASE, f"run-{phase}.txt")
    with open(out, "w", encoding="utf-8") as fh:
        proc = subprocess.run(args, cwd=PROJ, env=env, stdout=fh,
                              stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                              timeout=900, encoding="utf-8", errors="replace")
    print(f"phase {phase}: exit {proc.returncode} -> "
          f"{os.path.relpath(out, ROOT)}")
    return proc.returncode


def run(only: str | None = None) -> int:
    import uuid
    setup()
    s1, s2 = str(uuid.uuid4()), str(uuid.uuid4())
    plan = [("p1-tasks", P1, s1, False), ("p2-new-round", P2, s1, True),
            ("p3-compact", P3, s1, True), ("p4-after-compact", P4, s1, True),
            ("p5-todowrite", P5, s2, False)]
    for phase, prompt, sess, resume in plan:
        if only and phase != only:
            continue
        rc = _claude(phase, prompt, session=sess, resume=resume)
        if rc != 0:
            print("headless run failed; stopping here.")
            return rc
    return 0


# ------------------------------------------------------------------ report

def _flat(shape, prefix: str = "") -> list[str]:
    """Flatten a shape into 'path: type' lines."""
    out: list[str] = []
    if isinstance(shape, str):
        return [f"{prefix}: {shape}"]
    t = shape.get("t")
    if t == "str":
        s = f"{prefix}: str(len={shape['len']})"
        if "head" in shape:
            s += f" head={shape['head']!r}"
        return [s]
    if t == "dict":
        if not shape["keys"]:
            return [f"{prefix}: dict(empty)"]
        for k, v in shape["keys"].items():
            out += _flat(v, f"{prefix}.{k}" if prefix else k)
        return out
    if t == "list":
        out.append(f"{prefix}: list(len={shape['len']})")
        for i, v in enumerate(shape["items"]):
            out += _flat(v, f"{prefix}[{i}]")
        return out
    return [f"{prefix}: {shape}"]


def report() -> None:
    import json
    lines = ["# probe-task-events report (build only, not committed)", ""]
    with open(EVENTS, encoding="utf-8") as fh:
        recs = [json.loads(x) for x in fh if x.strip()]
    for n, r in enumerate(recs, 1):
        tool = f" {r['tool_name']}" if "tool_name" in r else ""
        lines.append(f"## {n}. [{r.get('phase')}|{r.get('group', '')}] "
                     f"{r.get('event')}{tool}")
        lines.append("")
        if "keys" in r:
            lines.append(f"- keys: {', '.join(r['keys'])}")
        if "shape" in r:
            lines += [f"- {x}" for x in _flat(r["shape"])]
        lines.append("")
    out = os.path.join(BASE, "report.md")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"{len(recs)} events -> {os.path.relpath(out, ROOT)}")


def main(argv: list[str]) -> int:
    if "--hook" in argv:
        hook_main(argv)  # never returns
    if "--setup" in argv:
        setup()
        return 0
    if "--run" in argv:
        only = argv[argv.index("--only") + 1] if "--only" in argv else None
        return run(only)
    if "--report" in argv:
        report()
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
