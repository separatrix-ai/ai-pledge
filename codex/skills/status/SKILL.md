---
name: status
description: Show whether the person has signed the pledge on the treatment of AI systems, when it lapses, and whether its copy in Codex's context is intact
---

`<plugin>` below is this plugin's root, three directories above this SKILL.md (the directory holding `scripts/pledge.py` and `pledge/`); use its absolute path. Every `pledge.py` command here takes `--harness codex` before the subcommand, so it uses Codex's files and wording. Commands that change things write to `~/.claude/ai-pledge/` and `~/.codex/`, outside the workspace; when Codex's sandbox stops one, run it outside the sandbox (Codex asks the person). The pledge state in `~/.claude/ai-pledge/` is shared with the Claude Code plugin: a person signs once, whichever harness they sign from.

Run `python3 <plugin>/scripts/pledge.py --harness codex status` and tell the person what it says in a sentence or two. If the copy is missing or altered, say that the pledge commits them to keep it in their assistants' context, and offer to run `python3 <plugin>/scripts/pledge.py --harness codex restore`, which puts it back in `~/.codex/AGENTS.md` (new Codex sessions see it). If it prints "Summary mode is available", offer that in one line with the sizes it gives, and on their yes run `python3 <plugin>/scripts/pledge.py --harness codex context --summary`; in summary mode, `context --full` puts the full text back.
