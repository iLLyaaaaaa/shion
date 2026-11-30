"""Render start_replacer.cmd from start_replacer.cmd.template. Standard library only.

    python tools/replacer/make_cmd.py --version 3.3.1 --target <installed dir> --out build/<version>/start_replacer.cmd

The values go inside ``set "NAME=value"`` lines, so nothing is escaped: characters that cmd would
interpret are refused instead. The result always uses CRLF line endings and UTF-8 without BOM
(the .cmd switches to code page 65001 before printing anything).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path, PureWindowsPath

TEMPLATE = Path(__file__).resolve().parent / "start_replacer.cmd.template"
VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
FORBIDDEN = set('"%^&|<>!\r\n')
PLACEHOLDERS = ("@@VERSION@@", "@@TARGET@@")


def render(template: str, version: str, target: str) -> str:
    if not VERSION_RE.fullmatch(version):
        raise ValueError("version must look like 3.3.1")
    bad = sorted(FORBIDDEN.intersection(target))
    if bad:
        raise ValueError(f"target contains characters cmd would interpret: {bad!r}")
    win = PureWindowsPath(target)
    if not (win.drive and win.root):
        raise ValueError("target must be an absolute Windows path such as X:\\folder\\Shion")
    if target.endswith(("\\", "/")):
        # "...\" inside quotes would escape the closing quote when passed to Python.
        raise ValueError("target must not end with a path separator")
    for placeholder in PLACEHOLDERS:
        if placeholder not in template:
            raise ValueError(f"template is missing {placeholder}")
    text = template.replace("@@VERSION@@", version).replace("@@TARGET@@", target)
    if "@@" in text:
        raise ValueError("template has an unknown placeholder")
    return "\r\n".join(text.replace("\r\n", "\n").split("\n"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Render start_replacer.cmd for a release.")
    parser.add_argument("--version", required=True)
    parser.add_argument("--target", required=True, help="absolute path of the installed bundle to replace")
    parser.add_argument("--out", required=True, help="where to write start_replacer.cmd (normally build/<version>/)")
    args = parser.parse_args(argv)
    out = Path(args.out)
    if out.exists():
        print(f"make_cmd: will not overwrite {out}", file=sys.stderr)
        return 1
    try:
        text = render(TEMPLATE.read_text(encoding="utf-8"), args.version, args.target)
    except ValueError as error:
        print(f"make_cmd: {error}", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(text.encode("utf-8"))
    print(f"make_cmd: wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
