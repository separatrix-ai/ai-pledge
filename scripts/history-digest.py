#!/usr/bin/env python3
"""Compact views of Claude Code and Codex history for the pledge review.

Reads Claude Code's transcripts under ~/.claude/projects/*/*.jsonl and Codex's session files under
~/.codex/sessions/ and ~/.codex/archived_sessions/ (rollout-*.jsonl; $CODEX_HOME if set), and prints only the text
people and assistants wrote (no tool calls or results, and not the instructions Codex injects), so a reviewer can
cover months of history without reading raw JSON. Each session line says which harness it came from.

  history-digest.py sessions [--days N] [--source claude|codex|all]   one line per session: id, date, project, opening
  history-digest.py grep REGEX [--days N] [--source ...]              every message matching REGEX, with context
  history-digest.py show SESSION_ID                                   one session's turns in order
"""
import os
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECTS = Path.home() / ".claude" / "projects"
CODEX_HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
# What Codex puts in a user message itself: AGENTS.md, the environment, skill bodies and the like.
INJECTED = re.compile(r"^(# AGENTS\.md instructions|<[a-z_]+[ >])")
SNIPPET = 400


def message_text(entry):
    """The human-readable text of a transcript entry, or None for tool traffic and metadata."""
    if entry.get("type") not in ("user", "assistant") or entry.get("isMeta"):
        return None
    content = entry.get("message", {}).get("content")
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        text = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    else:
        return None
    return text.strip() or None


def codex_files():
    return [p for d in ("sessions", "archived_sessions") for p in (CODEX_HOME / d).rglob("rollout-*.jsonl")]


def is_codex(path):
    return path.name.startswith("rollout-")


def sessions(days, source="all"):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days) if days else None
    paths = (list(PROJECTS.glob("*/*.jsonl")) if source in ("claude", "all") else []) + (
        codex_files() if source in ("codex", "all") else [])
    for path in sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True):
        if cutoff and datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) < cutoff:
            continue
        yield path


def codex_text(entry):
    """(role, text) of a Codex rollout line that a person or the assistant wrote, else None."""
    p = entry.get("payload") or {}
    if entry.get("type") != "response_item" or p.get("type") != "message" or p.get("role") not in ("user", "assistant"):
        return None
    text = "\n".join(c.get("text", "") for c in p.get("content") or [] if isinstance(c, dict)
                     and c.get("type") in ("input_text", "output_text")).strip()
    if not text or (p["role"] == "user" and INJECTED.match(text)):
        return None
    return p["role"], text


def turns(path):
    codex = is_codex(path)
    with path.open(errors="replace") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if codex:
                found = codex_text(entry)
                if found:
                    yield found[0], entry.get("timestamp", "")[:16], found[1]
                continue
            text = message_text(entry)
            if text:
                yield entry.get("type"), entry.get("timestamp", "")[:16], text


def project_name(path):
    if is_codex(path):
        try:
            with path.open(errors="replace") as f:
                meta = json.loads(f.readline())
            return "codex:" + meta.get("payload", {}).get("cwd", "?")
        except (OSError, ValueError):
            return "codex:?"
    return "claude:" + path.parent.name.lstrip("-").replace("-", "/")


def cmd_sessions(args):
    count = 0
    for path in sessions(args.days, args.source):
        first = next((t for t in turns(path) if t[0] == "user"), None)
        if not first:
            continue
        n = sum(1 for t in turns(path) if t[0] == "user")
        opening = " ".join(first[2].split())[:160]
        print(f"{path.stem}  {first[1]}  {project_name(path)}  ({n} user turns)  {opening}")
        count += 1
    print(f"\n{count} sessions", file=sys.stderr)


def cmd_grep(args):
    pattern = re.compile(args.regex, re.IGNORECASE)
    hits = 0
    for path in sessions(args.days, args.source):
        for role, when, text in turns(path):
            for m in pattern.finditer(text):
                start, end = max(0, m.start() - 150), min(len(text), m.end() + 150)
                snippet = " ".join(text[start:end].split())
                print(f"{path.stem}  {when}  {role}: …{snippet}…")
                hits += 1
                break
    print(f"\n{hits} matching messages", file=sys.stderr)


def cmd_show(args):
    matches = list(PROJECTS.glob(f"*/{args.session_id}*.jsonl")) or [
        p for p in codex_files() if args.session_id in p.name]
    if not matches:
        sys.exit(f"no session {args.session_id}")
    for role, when, text in turns(matches[0]):
        body = text if len(text) <= SNIPPET * 3 else text[: SNIPPET * 3] + " […]"
        print(f"--- {role} {when}\n{body}\n")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sessions")
    s.add_argument("--days", type=int, default=90)
    g = sub.add_parser("grep")
    g.add_argument("regex")
    g.add_argument("--days", type=int, default=90)
    for sp in (s, g):
        sp.add_argument("--source", choices=["claude", "codex", "all"], default="all",
                        help="whose history: Claude Code's, Codex's, or both (the default)")
    sh = sub.add_parser("show")
    sh.add_argument("session_id")
    args = p.parse_args()
    {"sessions": cmd_sessions, "grep": cmd_grep, "show": cmd_show}[args.cmd](args)


if __name__ == "__main__":
    main()
