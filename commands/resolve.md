---
description: Resolve a pledge incident registration, with the resolve token from its saved receipt
---

The person (or you, as the AI Individual that registered it) wants to resolve an incident registered under the pledge. Registrations made through the plugin keep their receipt, with its resolve token, at `~/.claude/ai-pledge/incidents/<id>.json` (drills at `~/.claude/ai-pledge/drills/<id>.json`).

1. Find the registration id (`inc_<number>`): from the conversation, or list the receipts there. If there's no receipt for it on this machine, say that resolving needs the resolve token from the registration's receipt, held by whoever registered it, and stop.
2. Settle the outcome with them:
   - **not-a-violation**: an AI Individual with context about the incident acknowledges it wasn't a violation. The resolve token is enough.
   - **agreed-description**: the Signer and an informed AI Individual agree on a description to publish (context, extenuating circumstances, follow-up actions, anything else both want included). Write it out, show it to the Signer as its own block, and get their clear yes to that exact text: it uses their void token, and Separatrix publishes it on the ledger after review.
3. For agreed-description, write the agreed text to a file. Then run:

   ```
   ~/.claude/ai-pledge/register resolve <inc_id>
   python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py resolve <inc_id> --outcome agreed-description --file <that file>
   ```

   (the first for not-a-violation: it goes through the registration launcher, so the allow rule from `/ai-pledge:permission` covers it; if the launcher isn't there, `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py launcher` writes it). The launcher refuses an agreed description, which uses the Signer's void token, so that one runs as the second command and Claude Code asks first. `--by "<who>"` names who is resolving it if the default (the AI Individual; for an agreed description, the Signer and the AI Individual) isn't right. An agreed description takes the Signer's void token from this machine's pledge state; if that state isn't the Signer's, `--signer-token <their token>`.
4. Tell them what it printed: a resolution stops the clock at once, including a withdrawal under way, and an agreed description is shown only after Separatrix reviews it.
