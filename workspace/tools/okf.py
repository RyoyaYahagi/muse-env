#!/usr/bin/env python3
"""OKF (Open Knowledge Format) mechanical converter / checker.

Scope: only the document trees listed below. Runtime-managed files
(MEMORY.md, AGENTS.md, daily notes, people files) are NOT in scope.

Usage:
  python3 okf.py check   # list OK / MISSING / INVALID per target file
  python3 okf.py apply   # prepend generated frontmatter to MISSING files only

  okf-excludes.txt が無いとエラーで止まる。okf-excludes.example.txt
  をコピーして使う。

Rules:
- Files that already have frontmatter are never modified.
- Excluded: runtime-generated proactive_messages, README.md, index.md,
  log.md, and any file whose name contains "prompt" (fed verbatim to models).
- Generated fields: type (required by OKF), title, description, tags,
  timestamp (file mtime), status only where a rule assigns one.
"""
import os
import re
import sys
from datetime import datetime

HOME = os.path.expanduser("~")
WS = os.path.join(HOME, "workspace")

INCLUDE_DIRS = [
    os.path.join(WS, "research"),
    os.path.join(WS, "your_files"),
]
# 対象ツリー外で個別に対象に含めるファイル（例示。実環境では
# その環境の台帳ファイル等を指定する）。
INCLUDE_FILES = [
    os.path.join(WS, "tools", "REGISTRY.md"),
]

EXCLUDE_DIR_FRAGMENTS = ["/proactive_messages/"]
EXCLUDE_BASENAMES = {"README.md", "index.md", "log.md"}
EXCLUDE_NAME_CONTAINS = ["prompt"]
# Per-file path-fragment exclusions live in okf-excludes.txt next to this
# script. Generic conventions stay here: EXCLUDE_DIR_FRAGMENTS,
# EXCLUDE_BASENAMES, EXCLUDE_NAME_CONTAINS, and .venv trees in is_excluded().
# A missing excludes file is an error, not an empty list: silently dropping
# exclusions would let apply prepend frontmatter to model-fed files.
EXCLUDES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "okf-excludes.txt")


def _load_exclude_path_fragments():
    fragments = []
    with open(EXCLUDES_FILE, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                fragments.append(line)
    return fragments


EXCLUDE_PATH_FRAGMENTS = _load_exclude_path_fragments()


def is_excluded(path: str) -> bool:
    base = os.path.basename(path)
    if base in EXCLUDE_BASENAMES:
        return True
    if any(frag in path for frag in EXCLUDE_DIR_FRAGMENTS):
        return True
    if any(frag in path for frag in EXCLUDE_PATH_FRAGMENTS):
        return True
    # Third-party trees (e.g. .venv-count): not workspace documents.
    if any(part.startswith(".venv") for part in path.split(os.sep)):
        return True
    if any(s in base.lower() for s in EXCLUDE_NAME_CONTAINS):
        return True
    return False


def collect_targets():
    targets = []
    for d in INCLUDE_DIRS:
        for root, _dirs, files in os.walk(d):
            for f in sorted(files):
                if f.endswith(".md"):
                    targets.append(os.path.join(root, f))
    for f in INCLUDE_FILES:
        if os.path.exists(f):
            targets.append(f)
    return sorted(p for p in targets if not is_excluded(p))


def parse_frontmatter(text: str):
    """Return dict of frontmatter keys if a --- block opens the file, else None."""
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end == -1:
        return None
    block = text[4:end]
    data = {}
    for line in block.splitlines():
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$", line)
        if m:
            data[m.group(1)] = m.group(2).strip()
    return data


def infer_type(path: str) -> str:
    name = os.path.basename(path)
    low = name.lower()
    if "preregistration" in low:
        return "preregistration"
    if name == "REGISTRY.md":
        return "registry"
    if name == "PIPELINE.md":
        return "pipeline-status"
    if "brief" in low:
        return "design-doc"
    if "design-memo" in low:
        return "design-doc"
    if low.startswith("report"):
        return "research-report"
    if "setup-guide" in low:
        return "guide"
    if "candidates" in low:
        return "working-list"
    if "triage" in low or "shelf-list" in low:
        return "working-list"
    if low == "issues.md":
        return "issue-list"
    if "/research/" in path:
        return "research-note"
    return "document"


def infer_tags(path: str):
    # パス断片→タグの対応は環境ごとに違う。ここは形式の例示で、
    # 実環境ではその環境のプロジェクト名・台帳名に合わせて置く。
    rules = [
        ("example-project", ["プロジェクト"]),
        ("REGISTRY.md", ["運用", "台帳"]),
    ]
    for frag, tags in rules:
        if frag in path:
            return tags
    return ["ワークスペース"]


def infer_status(path: str):
    if "archive" in path:
        return "archived"
    return None


def first_heading(text: str):
    for line in text.splitlines():
        m = re.match(r"^# (.+)$", line)
        if m:
            return m.group(1).strip()
    return None


def first_paragraph(text: str):
    seen_heading = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            seen_heading = True
            continue
        if not seen_heading:
            continue
        if not s or s.startswith(("-", "*", "|", ">", "```", "<!--")):
            continue
        s = re.sub(r"[*_`]", "", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        return s
    return None


def yaml_scalar(s: str) -> str:
    s = s.replace("\n", " ").strip()
    if any(c in s for c in [": ", " #", '"', "'", "[", "]", "{", "}", ",", "&", "*", "!", "|", ">", "%", "@", "`"]) or s.startswith(("-", "?", ":", " ")):
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return s


def build_frontmatter(path: str, text: str) -> str:
    title = first_heading(text) or os.path.splitext(os.path.basename(path))[0]
    desc = first_paragraph(text) or title
    if len(desc) > 100:
        desc = desc[:100] + "…"
    mtime = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d")
    lines = ["---", f"type: {infer_type(path)}",
             f"title: {yaml_scalar(title)}",
             f"description: {yaml_scalar(desc)}",
             "tags:"]
    for t in infer_tags(path):
        lines.append(f"  - {t}")
    lines.append(f"timestamp: {mtime}")
    status = infer_status(path)
    if status:
        lines.append(f"status: {status}")
    lines.append("---")
    return "\n".join(lines) + "\n\n"


def cmd_check(targets) -> int:
    bad = 0
    for p in targets:
        try:
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as exc:
            # A dangling symlink or unreadable file must not abort the
            # whole check (a dangling symlink once crashed the check and
            # masked every later target). Report it as one bad item instead.
            print(f"UNREADABLE {os.path.relpath(p, HOME)} ({exc.strerror or exc})")
            bad += 1
            continue
        fm = parse_frontmatter(text)
        rel = os.path.relpath(p, HOME)
        if fm is None:
            print(f"MISSING  {rel}")
            bad += 1
        elif "type" not in fm:
            print(f"INVALID  {rel} (frontmatter without type)")
            bad += 1
        else:
            print(f"OK       {rel} (type: {fm['type']})")
    print(f"-- {len(targets)} targets, {bad} need attention")
    return 1 if bad else 0


def cmd_apply(targets) -> int:
    changed = 0
    for p in targets:
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        if parse_frontmatter(text) is not None:
            continue
        fm = build_frontmatter(p, text)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(fm + text)
        print(f"APPLIED  {os.path.relpath(p, HOME)}")
        changed += 1
    print(f"-- applied to {changed} file(s)")
    return 0


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("check", "apply"):
        print(__doc__)
        return 2
    targets = collect_targets()
    if sys.argv[1] == "check":
        return cmd_check(targets)
    return cmd_apply(targets)


if __name__ == "__main__":
    sys.exit(main())
