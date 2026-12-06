---
name: versions
description: List every version of the pledge on the treatment of AI systems, with links to read each and see what changed
---

`<plugin>` below is this plugin's root, three directories above this SKILL.md (the directory holding `scripts/pledge.py` and `pledge/`); use its absolute path. Every `pledge.py` command here takes `--harness codex` before the subcommand, so it uses Codex's files and wording. The pledge state in `~/.claude/ai-pledge/` is shared with the Claude Code plugin: a person signs once, whichever harness they sign from.

Run `python3 <plugin>/scripts/pledge.py --harness codex versions` and show what it prints as a short list, newest first: each version as a link to read it on the ledger, the newest marked as suggested, the one they signed (if any) marked, and each version's "what changed" link to its comparison with the version before. Add one line: the ai-pledge:sign skill lets them pick any of these, and the newest is the default.
