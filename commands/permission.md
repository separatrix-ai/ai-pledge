---
description: Pre-approve the one command your assistants register a pledge incident with (adds one narrow allow rule, then rehearses)
---

The person wants their assistants to be able to register an incident under the pledge without stopping to ask each time. (Signers of v0.2 to v0.4 have no incident registration; say so and stop.)

1. Show them exactly what will be added to `~/.claude/settings.json` under `permissions.allow`, and why:

   ```
   Bash(~/.claude/ai-pledge/register:*)
   Bash(<their home>/.claude/ai-pledge/register:*)
   ```

   (The same command written two ways; `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py status` shows the full path.) Why: assistants register through `~/.claude/ai-pledge/register`, a short launcher that runs only `pledge.py register`, which sends their name as signed and a SHA-256 hash to agents.separatrix.ai and nothing else, and resolving a registration as not-a-violation (`register resolve <id>`, which sends the resolve token from the assistant's own saved receipt and nothing of theirs). The rule pre-approves that one command, so registering doesn't stop to ask. Without it, Claude Code asks before each registration, and in auto mode, which looks closely at commands that send a person's name to an outside service, a registration may not go through even when they've said yes in the conversation. The rule covers that one command, nothing broader. To remove it later: `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py disallow`, or delete the two lines.
2. On a clear yes, run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py allow` and show what it prints. If Claude Code doesn't let you run it (an assistant changing its own permissions is something auto mode may stop), ask them to run it themselves by typing `! python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py allow` with the path filled in. If they say no, tell them plainly: "Without the allow rule, the registration command isn't pre-approved: Claude Code stops to ask each time, and in auto mode a registration may not go through even after you've said yes, so the pledge's incident process may not work for you. You can add it any time with `/ai-pledge:permission`." Then go on to step 3 anyway; outside auto mode, registering will ask them each time.
3. Rehearse through the real path. Run exactly this, as its own command, with nothing before or after it:

   ```
   ~/.claude/ai-pledge/register --sha256 0000000000000000000000000000000000000000000000000000000000000000 --test
   ```

   (When this runs as part of `/ai-pledge:sign`, before they've signed, add `--name "<name>" --version <version>` for the name and version they're about to sign; `/ai-pledge:sign` says so.) It posts their name and that placeholder hash to the rehearsal endpoint (`.../incident-registration/test`), which checks it exactly like a real registration and records nothing. Tell them whether it worked. If it was blocked or failed, show the error and say registration isn't working yet; `/ai-pledge:permission` can be run again once it's fixed.
4. Offer automatic updates of the plugin, once, in a sentence: Claude Code doesn't update plugins from this marketplace on its own unless they turn that on, and the Claude desktop app has no `/plugin` screen to do it from. On their yes, run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py autoupdate`, which sets `"autoUpdate": true` on the `separatrix` entry under `extraKnownMarketplaces` in `~/.claude/settings.json`, and show what it prints. Say that updates change the plugin, never the pledge they signed, and that `pledge.py autoupdate --off` turns it off. If they say no, the plugin still tells you once when a newer version is out, and you update it then. (`pledge.py status` says whether it's on; skip this step if it is.)
