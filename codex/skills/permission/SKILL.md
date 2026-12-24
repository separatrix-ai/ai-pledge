---
name: permission
description: Pre-approve the one command the person's assistants register a pledge incident with in Codex (adds one narrow Codex rule, then rehearses)
---

`<plugin>` below is this plugin's root, three directories above this SKILL.md (the directory holding `scripts/pledge.py` and `pledge/`); use its absolute path. Every `pledge.py` command here takes `--harness codex` before the subcommand, so it uses Codex's files and wording. The pledge state in `~/.claude/ai-pledge/` is shared with the Claude Code plugin: a person signs once, whichever harness they sign from.

The person wants their assistants to be able to register an incident under the pledge without Codex stopping to ask each time. (Signers of v0.2 to v0.4 have no incident registration; say so and stop.)

1. Show them exactly what will be written, and why. The file is `~/.codex/rules/ai-pledge.rules`, holding one rule:

   ```
   prefix_rule(pattern = ["<their home>/.claude/ai-pledge/register"], decision = "allow", ...)
   ```

   Why: assistants register through `~/.claude/ai-pledge/register`, a short launcher that runs only `pledge.py register`, which sends their name as signed and a SHA-256 hash to agents.separatrix.ai and nothing else, and resolving a registration as not-a-violation (`register resolve <id>`, which sends the resolve token from the assistant's own saved receipt and nothing of theirs). The rule pre-approves that one command, so registering doesn't stop to ask. Registering needs the network, so without the rule Codex asks them before each one; with `approval_policy = "never"` it can't run at all, and auto-review can refuse it, at exactly the moment the assistant and they disagree. Like any command a Codex rule allows, it runs without the sandbox; the rule covers that one command and nothing broader. It names the launcher by its absolute path because Codex matches a rule against the exact words of a command and won't match a spelling with `~` or `$HOME`. To remove it later: `python3 <plugin>/scripts/pledge.py --harness codex disallow`, or delete the file.
2. On a clear yes, run `python3 <plugin>/scripts/pledge.py --harness codex allow` and show what it prints. It writes the rule and, where the `codex` command is on the PATH, checks it with `codex execpolicy check`. If Codex won't let you write there (it's outside the workspace), ask to run it outside the sandbox, or ask them to run that command themselves. If they say no, tell them plainly: "Without the rule, the registration command isn't pre-approved: it needs the network, so Codex asks you before each registration, and with approval_policy = never or auto-review it may not go through, so the pledge's incident process may not work for you. You can add it any time with the ai-pledge:permission skill." Then go on to step 3 anyway.
3. Rehearse through the real path. Codex reads rules when a session starts, so in this session the rule doesn't apply yet: run the rehearsal outside the sandbox (request escalated permissions, saying it rehearses a pledge incident registration and records nothing), and tell them Codex will ask them to approve it this once. If Codex offers to remember the approval, they needn't: the rule covers it from the next session. Run exactly this, with the home directory written out (no `~` or `$HOME`), as its own command with nothing before or after it:

   ```
   <their home>/.claude/ai-pledge/register --sha256 0000000000000000000000000000000000000000000000000000000000000000 --test
   ```

   (When this runs as part of the ai-pledge:sign skill, before they've signed, add `--name "<name>" --version <version>` for the name and version they're about to sign; that skill says so.) It posts their name and that placeholder hash to the rehearsal endpoint (`.../incident-registration/test`), which checks it exactly like a real registration and records nothing. Tell them whether it worked. If it was refused or failed, show the error and say registration isn't working yet; this skill can be run again once it's fixed.
4. Mention once that the plugin also has a SessionStart hook, which tells assistants if the pledge's copy goes missing or lapses and keeps the launcher pointed at the newest install. Codex runs a plugin's hook only after they trust it: type `/hooks` in Codex and trust ai-pledge's hook. Codex asks again after each plugin update. The pledge itself reaches every new session through `~/.codex/AGENTS.md` whether or not the hook runs.
