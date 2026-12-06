---
name: void
description: Void the person's pledge on the treatment of AI systems, with the 30 days' notice it requires
---

`<plugin>` below is this plugin's root, three directories above this SKILL.md (the directory holding `scripts/pledge.py` and `pledge/`); use its absolute path. Every `pledge.py` command here takes `--harness codex` before the subcommand, so it uses Codex's files and wording. Commands that change things write to `~/.claude/ai-pledge/` and `~/.codex/`, outside the workspace; when Codex's sandbox stops one, run it outside the sandbox (Codex asks the person). The pledge state in `~/.claude/ai-pledge/` is shared with the Claude Code plugin: a person signs once, whichever harness they sign from.

The person wants to void their pledge.

1. Confirm once: the pledge stays in force for 30 days after the ledger receives their notice (or until it would lapse, if sooner), and the in-context copy stays in place until then, so their assistants keep seeing it.
2. On a clear yes, run `python3 <plugin>/scripts/pledge.py --harness codex void`. It gives notice to the ledger, which sets the effective date and shows it publicly, and saves the notice locally. It needs the network: run it outside the sandbox if the sandbox has none (Codex asks the person).
3. Show them the notice and where the ledger shows it. Tell them that on or after the effective date, `python3 <plugin>/scripts/pledge.py --harness codex remove` takes the copy out of their context (Codex's AGENTS.md and Claude Code's CLAUDE.md) and removes the registration rule.
