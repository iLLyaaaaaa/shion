"""S0 probe for 3.5: how long do Claude Code tool calls really take.

Not product code. Reads the local session transcripts and writes only tool
names and numbers to the ignored build/probe-tool-timing/ directory
(summary.json, summary.md). No paths, project names or session ids.

Fields used, nothing else:
  record:   type, timestamp, entrypoint, version, isSidechain,
            permissionDecision.decision / .source / .reasonType
  tool_use: type, id, name
  tool_result: type, tool_use_id, is_error
json.loads necessarily builds each whole line in memory; every other field
(tool input, output, text, toolUseResult, cwd, ...) is never accessed, kept
or written, and the parsed line is dropped right after these fields are read.
Tool use ids are only used in memory for pairing.

Duration = tool_result record time - tool_use record time. It covers hooks,
the auto-mode classifier and execution, not the time the model spends writing
the tool input.

Usage:
  python tools/probe_tool_timing.py [--root DIR] [--out DIR]
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Iterable, NamedTuple

ROOT = Path(__file__).resolve().parents[1]

# report rows; "Bash/PowerShell" is the two combined
MAIN_TOOLS = ("Read", "Grep", "Glob", "Edit", "Write", "MultiEdit",
              "Bash/PowerShell", "Bash", "PowerShell", "WebSearch", "WebFetch")
# Shion's categories (same grouping as hooks/shion_hook.py TOOL_KIND,
# with edit + write merged into "typing")
CATEGORY = {
    "Read": "read", "NotebookRead": "read",
    "Grep": "search", "Glob": "search",
    "Bash": "bash", "PowerShell": "bash",
    "WebFetch": "web", "WebSearch": "web",
    "Edit": "typing", "MultiEdit": "typing", "NotebookEdit": "typing",
    "Write": "typing",
}
CATEGORIES = ("typing", "read", "search", "bash", "web")
PROP_CATEGORIES = ("read", "search", "bash", "web")
SHORT_LIMITS = (0.3, 1.0, 2.0)
GAP_LIMITS = (0.5, 1.0, 2.0, 3.0, 5.0)
UNKNOWN_THRESHOLD = 0.30
TOOL_NAME = re.compile(r"^[A-Za-z_]{1,40}$")
VERSION = re.compile(r"^\d+\.\d+\.\d+$")
ENTRYPOINTS = ("claude-desktop", "cli", "sdk-cli")


class Call(NamedTuple):
    key: str          # tool_use id, in memory only
    name: str
    start: float
    end: float | None
    status: str       # auto / unknown / waited / denied / unpaired
    reason: str       # permission reasonType: classifier / mode / rule / ...
    error: bool
    entry: str
    side: bool


def safe_name(name) -> str:
    if not isinstance(name, str):
        return "(其他)"
    if name.lower().startswith("mcp__"):
        return "MCP"
    return name if TOOL_NAME.match(name) else "(其他)"


def parse_time(value) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def classify(permission) -> tuple[str, str]:
    """Return (status, reasonType) for a result record's permissionDecision."""
    if not isinstance(permission, dict):
        return "unknown", ""
    source = str(permission.get("source") or "")
    reason = str(permission.get("reasonType") or "")
    # "hook" may be a PermissionRequest hook that waited for a person
    if source.startswith("user") or source == "hook":
        return "waited", reason
    if permission.get("decision") == "reject":
        return "denied", reason       # auto-denied: the tool never ran
    if permission.get("decision") == "accept":
        return "auto", reason
    return "unknown", reason


def iter_calls(lines: Iterable[str], versions: set | None = None) -> list[Call]:
    """Pair tool_use / tool_result in one transcript, in start-time order."""
    calls: dict[str, Call] = {}
    for line in lines:
        if '"tool_use' not in line:   # both item types contain this
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        kind = record.get("type")
        if kind not in ("assistant", "user"):
            continue
        message = record.get("message")
        items = message.get("content") if isinstance(message, dict) else None
        when = parse_time(record.get("timestamp"))
        if not isinstance(items, list) or when is None:
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if kind == "assistant" and item.get("type") == "tool_use":
                key = item.get("id")
                if not isinstance(key, str) or key in calls:
                    continue
                entry = record.get("entrypoint")
                calls[key] = Call(
                    key, safe_name(item.get("name")), when, None, "unpaired",
                    "", False, entry if entry in ENTRYPOINTS else "(其他)",
                    bool(record.get("isSidechain")))
                version = record.get("version")
                if versions is not None and isinstance(version, str) \
                        and VERSION.match(version):
                    versions.add(version)
            elif kind == "user" and item.get("type") == "tool_result":
                call = calls.get(item.get("tool_use_id"))
                if call is None or call.end is not None or when < call.start:
                    continue
                status, reason = classify(record.get("permissionDecision"))
                calls[call.key] = call._replace(
                    end=when, status=status, reason=reason,
                    error=bool(item.get("is_error")))
        del record, message, items
    return sorted(calls.values(), key=lambda c: c.start)


def percentile(ordered: list[float], q: float) -> float:
    """Linear interpolation on an already sorted, non-empty list."""
    pos = (len(ordered) - 1) * q
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def describe(values: list[float], limits: tuple[float, ...]) -> dict:
    ordered = sorted(values)
    out: dict = {"n": len(ordered)}
    if ordered:
        for p in (25, 50, 75, 90):
            out[f"p{p}"] = round(percentile(ordered, p / 100), 3)
        for limit in limits:
            out[f"lt{limit}"] = round(
                sum(v < limit for v in ordered) / len(ordered), 4)
    return out


def adjacent_gaps(sequence: list[Call | None], usable: set[str]):
    """Yield (prev, next, gap, overlapped) for neighbours that both count.

    gap = next start - previous end; parallel calls overlap, which is
    clamped to 0 and flagged. None or a non-usable status breaks the chain.
    """
    for prev, nxt in zip(sequence, sequence[1:]):
        if prev is None or nxt is None:
            continue
        if prev.status not in usable or nxt.status not in usable:
            continue
        raw = nxt.start - prev.end
        yield prev, nxt, max(0.0, raw), raw < 0


def collect(files: Iterable[Path]):
    """Return (per-file sequences, versions, duplicate count).

    A call copied into a resumed / forked transcript is counted once; in the
    other files its slot is None so no gap is measured across it. The copy
    that has a result wins.
    """
    versions: set[str] = set()
    parsed = []
    for path in sorted(files):
        with path.open(encoding="utf-8", errors="replace") as handle:
            parsed.append(iter_calls(handle, versions))
    owner: dict[str, tuple[int, bool]] = {}
    total = 0
    for index, calls in enumerate(parsed):
        for call in calls:
            total += 1
            paired = call.end is not None
            if call.key not in owner or (paired and not owner[call.key][1]):
                owner[call.key] = (index, paired)
    sequences = [
        [c if owner[c.key][0] == index else None for c in calls]
        for index, calls in enumerate(parsed)]
    return sequences, versions, total - len(owner)


def isolated_keys(sequences) -> set[str]:
    """Calls whose time span overlaps no other call in the same transcript.

    Calls issued in one batch can wait in a queue (or for the model to finish
    the rest of the message), which inflates their transcript duration.
    """
    alone: set[str] = set()
    for sequence in sequences:
        spans = [c for c in sequence if c is not None and c.end is not None]
        latest_end = float("-inf")
        for index, call in enumerate(spans):
            follows = spans[index + 1].start if index + 1 < len(spans) else None
            if latest_end <= call.start and                     (follows is None or call.end <= follows):
                alone.add(call.key)
            latest_end = max(latest_end, call.end)
    return alone


def durations(calls: list[Call], statuses: set[str], pick) -> dict:
    return describe([c.end - c.start for c in calls
                     if c.status in statuses and pick(c)], SHORT_LIMITS)


def matches(tool: str):
    names = ("Bash", "PowerShell") if tool == "Bash/PowerShell" else (tool,)
    return lambda c: c.name in names


def gap_stats(sequences, usable: set[str]) -> dict:
    same: dict[str, list] = {k: [] for k in CATEGORIES}
    switch: list = []
    pairs: dict[str, list] = {}
    for sequence in sequences:
        for prev, nxt, gap, overlap in adjacent_gaps(sequence, usable):
            a, b = CATEGORY.get(prev.name), CATEGORY.get(nxt.name)
            if a is None or b is None:
                continue
            if a == b:
                same[a].append((gap, overlap))
            elif a in PROP_CATEGORIES and b in PROP_CATEGORIES:
                switch.append((gap, overlap))
                pairs.setdefault(f"{a} → {b}", []).append((gap, overlap))

    def row(items):
        out = describe([g for g, _ in items], GAP_LIMITS)
        out["overlap"] = sum(o for _, o in items)
        return out

    return {
        "same": {k: row(v) for k, v in same.items()},
        "same_all_props": row([x for k in PROP_CATEGORIES for x in same[k]]),
        "switch": row(switch),
        "switch_pairs": {k: row(v) for k, v in
                         sorted(pairs.items(), key=lambda kv: -len(kv[1]))},
    }


def analyse(sequences, versions, duplicates, file_count) -> dict:
    calls = [c for s in sequences for c in s if c is not None]
    status = Counter(c.status for c in calls)
    paired = len(calls) - status["unpaired"]
    share = status["unknown"] / len(calls) if calls else 0.0
    auto, widened = {"auto"}, {"auto", "unknown"}
    others = Counter(c.name for c in calls if c.name not in MAIN_TOOLS
                     and c.status == "auto")
    reasons = ("classifier", "mode", "rule")
    alone = isolated_keys(sequences)
    return {
        "files": file_count,
        "versions": sorted(versions, key=lambda v: tuple(map(int, v.split(".")))),
        "hygiene": {
            "calls": len(calls), "paired": paired,
            "unpaired": status["unpaired"], "auto": status["auto"],
            "unknown": status["unknown"], "waited": status["waited"],
            "denied": status["denied"],
            "auto_errors": sum(c.error for c in calls if c.status == "auto"),
            "duplicates": duplicates,
            "unknown_share": round(share, 4),
        },
        "with_unknown": share > UNKNOWN_THRESHOLD,
        "tools": {t: durations(calls, auto, matches(t)) for t in MAIN_TOOLS},
        "tools_main_thread": {
            t: durations(calls, auto, lambda c, t=t: matches(t)(c) and not c.side)
            for t in MAIN_TOOLS},
        "tools_isolated": {
            t: durations(calls, auto,
                         lambda c, t=t: matches(t)(c) and c.key in alone)
            for t in MAIN_TOOLS},
        "tools_overlapped": {
            t: durations(calls, auto,
                         lambda c, t=t: matches(t)(c) and c.key not in alone)
            for t in MAIN_TOOLS},
        "categories_isolated": {
            k: durations(calls, auto, lambda c, k=k:
                         CATEGORY.get(c.name) == k and c.key in alone)
            for k in CATEGORIES},
        "tools_with_unknown": {
            t: durations(calls, widened, matches(t)) for t in MAIN_TOOLS},
        "unknown_by_tool": {
            t: sum(c.status == "unknown" for c in calls if matches(t)(c))
            for t in MAIN_TOOLS},
        "categories": {
            k: durations(calls, auto, lambda c, k=k: CATEGORY.get(c.name) == k)
            for k in CATEGORIES},
        "by_reason": {
            t: {r: durations(calls, auto,
                             lambda c, t=t, r=r: matches(t)(c) and c.reason == r)
                for r in reasons} for t in MAIN_TOOLS},
        "other_tools": {
            name: durations(calls, auto, lambda c, n=name: c.name == n)
            for name, _ in others.most_common()},
        "gaps": gap_stats(sequences, auto),
        "gaps_with_unknown": gap_stats(sequences, widened),
        "entrypoints": {
            entry: dict(Counter(c.name for c in calls
                                if c.entry == entry).most_common())
            for entry in sorted({c.entry for c in calls})},
    }


# ------------------------------------------------------------------ output

def _pct(value) -> str:
    return f"{value * 100:.0f}%"


def table(head: str, rows: Iterable[tuple[str, dict]],
          limits: tuple[float, ...], extra: tuple = ()) -> list[str]:
    columns = [head, "次数", "P25", "P50", "P75", "P90"]
    columns += [f"<{limit:g}s" for limit in limits]
    columns += [title for title, _ in extra]
    out = ["| " + " | ".join(columns) + " |",
           "|---|" + "---:|" * (len(columns) - 1)]
    for label, row in rows:
        cells = [label, str(row["n"])]
        if row["n"]:
            cells += [f"{row[f'p{p}']:.2f}" for p in (25, 50, 75, 90)]
            cells += [_pct(row[f"lt{limit}"]) for limit in limits]
        else:
            cells += ["—"] * (4 + len(limits))
        cells += [str(fn(label, row)) for _, fn in extra]
        out.append("| " + " | ".join(cells) + " |")
    return out + [""]


def markdown(result: dict) -> str:
    h = result["hygiene"]
    extra: tuple = ()
    if result["with_unknown"]:
        wide = result["tools_with_unknown"]
        extra = (
            ("含未知：次数", lambda t, _: wide[t]["n"]),
            ("含未知：P50", lambda t, _:
                f"{wide[t]['p50']:.2f}" if wide[t]["n"] else "—"),
            ("含未知：<1s", lambda t, _:
                _pct(wide[t]["lt1.0"]) if wide[t]["n"] else "—"),
        )
    lines = [
        f"记录文件 {result['files']} 个；工具调用时的 CC 版本 "
        f"{(result['versions'] or ['?'])[0]} ～ {(result['versions'] or ['?'])[-1]}",
        "",
        f"去重后调用 {h['calls']}（重复副本 {h['duplicates']}）；配对 {h['paired']}，"
        f"没配上 {h['unpaired']}。自动放行 {h['auto']}（其中出错 {h['auto_errors']}），"
        f"授权未知 {h['unknown']}（占全部 {h['unknown_share'] * 100:.1f}%），"
        f"等过人 / hook 决定 {h['waited']}，自动拒绝 {h['denied']}。",
        "", "## 时长（秒，只算自动放行）", ""]
    lines += table("工具", result["tools"].items(), SHORT_LIMITS, extra)
    lines += ["只算主线程：", ""]
    lines += table("工具", result["tools_main_thread"].items(), SHORT_LIMITS)
    lines += ["独立调用（时间段不和同一记录里的其他调用交叠）：", ""]
    lines += table("工具", result["tools_isolated"].items(), SHORT_LIMITS)
    lines += ["按诗音类别（只算独立调用）：", ""]
    lines += table("类别", result["categories_isolated"].items(), SHORT_LIMITS)
    lines += ["有交叠的调用：", ""]
    lines += table("工具", result["tools_overlapped"].items(), SHORT_LIMITS)
    lines += ["按诗音类别（全部自动放行）：", ""]
    lines += table("类别", result["categories"].items(), SHORT_LIMITS)
    lines += ["按授权原因拆分（P50 秒 / 次数）：", "",
              "| 工具 | classifier | mode | rule |", "|---|---:|---:|---:|"]
    for tool, by in result["by_reason"].items():
        cells = [f"{r['p50']:.2f} / {r['n']}" if r["n"] else "—"
                 for r in by.values()]
        lines.append(f"| {tool} | " + " | ".join(cells) + " |")
    lines += ["", "其余工具：", ""]
    lines += table("工具", result["other_tools"].items(), SHORT_LIMITS)
    lines += ["## 相邻调用间隔（上一个结束 → 下一个开始，秒；负数按 0）", ""]
    overlap = (("交叠", lambda _, row: row["overlap"]),)
    for title, key in (("只算自动放行", "gaps"),
                       ("含授权未知", "gaps_with_unknown")):
        if key == "gaps_with_unknown" and not result["with_unknown"]:
            continue
        g = result[key]
        lines += [f"### {title}", "", "同类连续：", ""]
        lines += table("类别", [*g["same"].items(),
                              ("道具类合计", g["same_all_props"])],
                       GAP_LIMITS, overlap)
        lines += ["道具类之间换类别：", ""]
        lines += table("从 → 到", [("全部", g["switch"]),
                                 *g["switch_pairs"].items()],
                       GAP_LIMITS, overlap)
    lines += ["## 按来源的工具名（调用次数，含全部状态）", ""]
    for entry, names in result["entrypoints"].items():
        lines.append(f"- `{entry}`：" + "、".join(
            f"{n} {c}" for n, c in names.items()))
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path,
                        default=Path.home() / ".claude" / "projects")
    parser.add_argument("--out", type=Path,
                        default=ROOT / "build" / "probe-tool-timing")
    args = parser.parse_args()
    files = list(args.root.rglob("*.jsonl"))
    sequences, versions, duplicates = collect(files)
    result = analyse(sequences, versions, duplicates, len(files))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "summary.md").write_text(markdown(result), encoding="utf-8")
    h = result["hygiene"]
    print(f"files {len(files)}, calls {h['calls']}, auto {h['auto']}, "
          f"unknown {h['unknown']} ({h['unknown_share'] * 100:.1f}% of all), "
          f"waited {h['waited']}, denied {h['denied']}, "
          f"unpaired {h['unpaired']}, duplicates {duplicates}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
