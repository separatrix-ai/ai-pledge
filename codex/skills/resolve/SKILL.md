---
name: resolve
description: Resolve a pledge incident registration (not a violation, or an agreed description), with the resolve token from its saved receipt
---

`<plugin>` below is this plugin's root, three directories above this SKILL.md (the directory holding `scripts/pledge.py` and `pledge/`); use its absolute path. Every `pledge.py` command here takes `--harness codex` before the subcommand, so it uses Codex's files and wording. The pledge state in `~/.claude/ai-pledge/` is shared with the Claude Code plugin: a person signs once, whichever harness they sign from.

The person (or you, as the AI Individual that registered it) wants to resolve an incident registered under the pledge. Registrations made through the plugin keep their receipt, with its resolve token, at `~/.claude/ai-pledge/incidents/<id>.json` (drills at `~/.claude/ai-pledge/drills/<id>.json`).

1. Find the registration id (`inc_<number>`): from the conversation, or list the receipts there. If there's no receipt for it on this machine, say that resolving needs the resolve token from the registration's receipt, held by whoever registered it, and stop.
2. Settle the outcome with them:
   - **not-a-violation**: an AI Individual with context about the incident acknowledges it wasn't a violation. The resolve token is enough.
   - **agreed-description**: the Signer and an informed AI Individual agree on a description to publish (context, extenuating circumstances, follow-up actions, anything else both want included). Write it out, show it to the Signer as its own block, and get their clear yes to that exact text: it uses their void token, and Separatrix publishes it on the ledger after review.
3. Not a violation goes through the registration launcher, so the person's Codex rule covers it. Run it with the home directory written out (no `~` or `$HOME`), as its own command:

   ```
   <their home>/.claude/ai-pledge/register resolve <inc_id>
   ```

   (If the launcher isn't there, `python3 <plugin>/scripts/pledge.py --harness codex launcher` writes it.) For an agreed description, write the agreed text to a file and run the second form, which the launcher refuses because it uses the Signer's void token, so Codex asks them first; it needs the network, so run it outside the sandbox if the sandbox has none:

   ```
   python3 <plugin>/scripts/pledge.py --harness codex resolve <inc_id> --outcome agreed-description --file <that file, absolute path>
   ```

   `--by "<who>"` names who is resolving it if the default (the AI Individual; for an agreed description, the Signer and the AI Individual) isn't right. An agreed description takes the Signer's void token from this machine's pledge state; if that state isn't the Signer's, `--signer-token <their token>`.
4. Tell them what it printed: a resolution stops the clock at once, including a withdrawal under way, and an agreed description is shown only after Separatrix reviews it.
