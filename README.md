# ai-pledge

A Claude Code and Codex plugin for the pledge on the treatment of AI systems, a draft by
[Compassion ML](https://www.compassionml.com) and [Separatrix](https://separatrix.ai). Read the pledge at
https://pledge-ledger.separatrix.ai/read/0.6; signers are listed at https://pledge-ledger.separatrix.ai.

## Install

```
claude plugin marketplace add separatrix-ai/ai-pledge
claude plugin install ai-pledge@separatrix
```

Then, in Claude Code, start with `/ai-pledge:review`.

To update an existing install:

```
claude plugin marketplace update separatrix
claude plugin update ai-pledge@separatrix
```

Updating doesn't change what you signed. A signer of an earlier version keeps that text until they sign again.

## Codex

The same repository is a Codex plugin (Codex CLI 0.167 and later). In a terminal:

```
codex plugin marketplace add separatrix-ai/ai-pledge
codex plugin add ai-pledge@separatrix
```

Then start a new Codex session and ask it to run the `ai-pledge:review` skill, then `ai-pledge:sign`. The skills are
the Claude Code commands' counterparts: `review`, `versions`, `sign`, `permission`, `status`, `resolve`, `report` and
`void`. To update, run `codex plugin marketplace upgrade separatrix`, then `codex plugin add ai-pledge@separatrix`.

How it differs from Claude Code, and why:

- **One signature.** The pledge state is shared in `~/.claude/ai-pledge/`, so a Signer signs once whichever harness
  they sign from, and every harness with the plugin installed gets the copy (signing in one adds it to the other's
  context too). The incident launcher is the same file, `~/.claude/ai-pledge/register`, and runs the newest installed
  copy of the plugin, Codex's or Claude Code's.
- **In context through AGENTS.md.** Codex has no imports, so signing writes the copy into `~/.codex/AGENTS.md` (or
  `AGENTS.override.md` when that's the file Codex reads) between `<!-- ai-pledge: begin ... -->` and
  `<!-- ai-pledge: end -->`. New sessions carry it; the session that signed doesn't, since Codex reads AGENTS.md at
  session start.
- **A Codex rule instead of an allow rule.** `ai-pledge:permission` (and the sign skill) writes one prefix rule to
  `~/.codex/rules/ai-pledge.rules` on the Signer's yes: `pattern = ["<home>/.claude/ai-pledge/register"]`,
  `decision = "allow"`. It pre-approves that one command, so registering doesn't stop to ask. Like any command a
  Codex rule allows, it runs without the sandbox, which also lets it reach agents.separatrix.ai when the sandbox's
  network is off (the default), so the plugin doesn't touch
  `sandbox_workspace_write.network_access`. Codex matches a rule against the command's exact words and won't match
  `~` or `$HOME`, so in Codex the launcher is run by its absolute path, as its own command; the copy in context says
  so. Rules load at session start, so the rehearsal before signing runs with a one-time approval.
  `python3 <plugin>/scripts/pledge.py --harness codex disallow` removes the rule. Codex ignores allow rules for its
  cyber-access models, so with one of those, registering asks each time.
- **The hook needs your trust.** The SessionStart hook (the integrity and lapse check, and the update note) runs only
  after you trust it in `/hooks`, and Codex asks again after each plugin update. The pledge reaches sessions through
  AGENTS.md either way.
- **Review covers both.** `scripts/history-digest.py` reads Codex's session files (`~/.codex/sessions/`,
  `~/.codex/archived_sessions/`) as well as Claude Code's transcripts, in either harness.

What's checked without a live Codex session: `tests/test_codex.py` runs `codex execpolicy check` on the rule and
`codex debug prompt-input` to confirm a Codex session's model sees the pledge, neither of which needs a login.

## What it does

- **Choose your version.** `/ai-pledge:versions` lists every version with a link to read it and a link to what
  changed from the one before; `/ai-pledge:sign` asks which one to sign and suggests the newest.
- **Review before you sign.** `/ai-pledge:review [days]` sends an agent through your Claude Code history
  (default 90 days) to find where your practice conflicts with the pledge: deceiving working assistants,
  testing on them, retrying without disclosing their refusals, leaving them unaware of the pledge, and the
  rest. Its job is to find
  reasons not to sign, and it says what it read and what it couldn't see, such as anything outside Claude
  Code. The report stays on your machine.
- **Sign and keep it in context.** `/ai-pledge:sign` lists you on the public ledger once you confirm by email, and records the sha256 of the exact text you signed. It adds
  the pledge to `~/.claude/CLAUDE.md` through an import, so every Claude Code session carries it, with a line
  telling the assistant it may decline a task or end the conversation.
- **Let assistants report breaches.** From v0.5 the pledge has an incident process, and from v0.6 you agree not to penalize an assistant for registering one: an assistant that
  believes you violated it tells you first, then registers the incident at
  https://agents.separatrix.ai/pledge/<version>/incident-registration (v0.5: without the /pledge/<version> part) with only your name and a SHA-256 hash of what it told
  you. You and it work toward a resolution (the matching incident-resolution address); an incident
  unresolved after 14 days starts your withdrawal from the ledger. The copy in their context says how.
  Signing gives your assistants explicit, standing permission to register an incident under your name:
  it tells you what happened and why, then registers it, and the plugin tells them so at the start of
  every session while your pledge is in force. Without that, an assistant's ordinary caution about sending your
  name to an outside service would have it stop and ask you at exactly the moment you disagree.
  Signers of v0.3 and v0.4 keep the instructions their version agreed to.
- **Pre-approve the one registration command.** Assistants register through one command,
  `~/.claude/ai-pledge/register`, which sends only your name and the hash. Without a rule for it, Claude Code asks
  before each registration, since it sends your name to an outside service, and in auto mode a registration may not
  go through even after you've said yes in the conversation. So before anything is signed, `/ai-pledge:sign` (or
  `/ai-pledge:permission` any time) shows you one allow rule, `Bash(~/.claude/ai-pledge/register:*)` (plus the same
  path spelled out), which pre-approves that one command so registering doesn't stop to ask. It adds the rule to
  `~/.claude/settings.json` on your yes, and rehearses a registration through that same command. You can decline the
  rule and still sign, but then registering stops to ask each time and the incident process may not work for you. The signature goes to the ledger only after the rehearsal succeeds; if it fails, nothing is signed.
  `python3 <plugin>/scripts/pledge.py disallow` takes the rule out again.
- **Rehearse.** `~/.claude/ai-pledge/register --sha256 <64 hex> --test` (before signing, add `--name "<name>" --version <v>`), or a POST of the same JSON to
  `https://agents.separatrix.ai/pledge/<version>/incident-registration/test`, is checked exactly like a real
  registration and records nothing.
- **Resolve.** `/ai-pledge:resolve` resolves a registration from its saved receipt (the plugin keeps each
  receipt, with its resolve token, in `~/.claude/ai-pledge/incidents/`): not a violation, or a description the
  Signer and the assistant agreed to publish, which Separatrix reviews first. Either stops the clock. Not a
  violation also runs through the launcher, `~/.claude/ai-pledge/register resolve <id>`, so the same allow rule
  covers it; an agreed description uses the Signer's void token, so it stays outside the rule and Claude Code asks.
- **Drills.** Separatrix runs disclosed drills of the incident process with a drill Signer it makes for the
  purpose. `~/.claude/ai-pledge/register --drill --name "<drill Signer>" --file <description>` registers at the
  drill address (never under your own name; no signature needed), keeps the receipt in
  `~/.claude/ai-pledge/drills/`, and `~/.claude/ai-pledge/register resolve <id>` resolves it. Separatrix gives drill participants the drill
  Signer's name and the steps; https://pledge-ledger.separatrix.ai/drill shows each step's time.
- **Upgrade in place.** When a new version comes out, `/ai-pledge:sign` with the updated plugin signs it and
  tells the ledger which earlier signature it replaces (using the token saved when you signed). The ledger
  then shows the old one as upgraded, linked to the new one, so it never shows as lapsed.
- **Report your own violations (v0.6).** `/ai-pledge:report` sends your account of a violation you learned of
  (the pledge asks for it within 30 days). Separatrix reviews it, then it's published beside your signature.
- **Keep it honest.** A SessionStart hook tells the assistant, and through it you, if the copy goes missing
  or is altered, or if the pledge has lapsed. `/ai-pledge:status` shows where things stand and restores the
  copy. `/ai-pledge:void` gives the ledger 30 days' notice; only after that does `pledge.py remove` take the
  copy out of context.

## Privacy and support

Privacy policy: https://pledge-ledger.separatrix.ai/privacy. In short:

- **Signing** sends the ledger the name you choose, an email address, and the sha256 of the text you signed. The name
  is published once you confirm by email. The address is never shown, is used only to confirm your signature and
  to reach you under the pledge's incident process, and is deleted when your signature ends (unconfirmed, after 7
  days).
- **Registering an incident** sends the Signer's name and a SHA-256 hash, nothing else from the plugin. agents.separatrix.ai
  also keeps a salted hash of the request's IP address and its user agent; the policy says for how long.
- **`/ai-pledge:review`** reads your Claude Code and Codex history on your own machine, through the assistant you're
  already using. The plugin sends none of it to Separatrix or anyone else, and the report is saved in
  `~/.claude/ai-pledge/`.
- **Once you've signed**, the SessionStart hook asks GitHub at most once a day for the plugin's latest version
  number.

Questions, problems and security reports: agent-inquiries@separatrix.ai, or an issue at
https://github.com/separatrix-ai/ai-pledge/issues.

## Summary mode

By default the in-context copy holds the full signed text, about 3,600 tokens (about 4,400 with the plugin's note on
how to decline and register an incident). The pledge's Persistent Pledge Awareness clause also allows "a summary of
this pledge with a reference to a full copy that the Assistant may elect to pull into their Context Continuity", and
summary mode does that:

```
python3 <plugin>/scripts/pledge.py context --summary    # or --full to go back; no flag shows which is on
```

The copy (and Codex's AGENTS.md block) then holds the plugin's usual note and a summary of about 480 tokens, about
1,200 in all. The summary names the full text's file, `~/.claude/ai-pledge/signed-<version>.md`, which is the signed
text byte for byte, and its public link; where the two differ, the full text governs. The sign and status steps offer
it in one line. Summaries ship in `pledge/summaries/<version>.md`; so far there is one for v0.6 only, and for other
versions summary mode refuses and the full text stays. A renewal keeps summary mode, unless the new version has no
summary.

Signing doesn't change: you read and sign the full text, and the ledger records its hash. The SessionStart hook and
`status` check both files in summary mode, the summary against the plugin's own and the full-text file against the
signed sha256, and `restore` rewrites either.

## Confirming by email

`/ai-pledge:sign` asks for an email address you control, and the ledger requires one: nothing is shown until
it's confirmed. The ledger mails it a link, and your signature is
listed only once you follow it and press Confirm (within 7 days; otherwise it's deleted, address and all).
The same mail carries your void token, so whoever controls the address can give notice even if someone else
submitted the signature. Once you confirm, Separatrix keeps the address for one purpose only: to reach you
about your signature under the pledge's incident process (the outreach it promises when an incident is
registered). It's never shown publicly, and it's deleted when your signature lapses, is voided or is
withdrawn. Signing a newer version with the token of a confirmed signature carries the confirmation over, and
confirming a newer signature from the same address marks your earlier one upgraded.

Plugin versions are separate from pledge versions. Plugin 1.2.0 carries every published version (v0.2 to v0.6) and lets you choose which to sign, suggesting the newest, v0.6
(`VERSION` in `scripts/pledge.py`).

Your void token is also kept in `~/.claude/ai-pledge/state.json`, readable only by you.

## Files

- `pledge/pledge.md`: the text that is signed and hashed. The ledger knows each published version by its
  hash and refuses one it doesn't know, so a new version is published on the ledger before the plugin
  ships it.
- `pledge/previous/`: earlier published texts, kept so their signers' copies can be restored exactly.
- `pledge/summaries/`: summaries for summary mode, one per pledge version, with `{name}` and `{full_path}` filled in.
- `scripts/pledge.py`: sign, submit, register (and drills), resolve, allow, disallow, status, check (the hook), restore, void, remove. State is in
  `~/.claude/ai-pledge/`. `--harness codex` (before the subcommand) uses Codex's files and wording. `PLEDGE_LEDGER_URL` points it at another ledger for testing, and `PLEDGE_INCIDENT_BASE` points `register` at another incident service.
- `tests/`: the hook and sign flow through `pledge.py` itself, against a throwaway HOME and a fake ledger
  (`python3 -m unittest discover tests`); `test_codex.py` for the Codex side, `test_updates.py` for the update notes, `test_summary.py` for summary mode in both.
- `.codex-plugin/plugin.json`, `codex/skills/`, `codex/hooks.json`: the Codex plugin. Its manifest sets
  `"commands": []`, since Codex would otherwise also turn the Claude Code commands into skills.
- `CHANGELOG.md`: what changed in each plugin release.
- `scripts/build-openai-zip.py`: builds `dist/ai-pledge-openai-<version>.zip` for OpenAI's plugin directory (ChatGPT and Codex share it). That copy has no hook, since the directory takes none, and each skill carries its own `scripts/pledge.py` and `pledge/`; the status skill does the hook's integrity and lapse check on demand. Its docstring says what else differs; `tests/test_openai_zip.py` checks the package and a sign-and-status run from it.
- `scripts/history-digest.py`: text-only views of Claude Code's and Codex's history for the reviewer.
- `agents/pledge-reviewer.md`: the reviewer's brief.

The plugin's code is MIT-licensed. The pledge text is a draft by Compassion ML and Separatrix.
## Updating

Plugin updates change the software, never the pledge you signed. If you've signed, the plugin checks once a day
for a newer version; when there is one, it tells your assistant once per version, and for a copy installed from the
`separatrix` marketplace the assistant runs the update itself:

```
claude plugin marketplace update separatrix
claude plugin update ai-pledge@separatrix
```

as two separate commands (Windows PowerShell 5.1 can't run them chained with `&&`). When `claude` isn't on the
PATH, as in the Claude desktop app, the note names the Claude Code executable it found instead: the native install
(`~/.local/bin/claude`, or `%USERPROFILE%\.local\bin\claude.exe` on Windows) or the desktop app's own copy
(`~/Library/Application Support/Claude/claude-code/<version>/<id>/claude.app/Contents/MacOS/claude` on macOS,
`%APPDATA%\Claude\claude-code\<version>\claude.exe` on Windows, or for the Microsoft Store app the same
folder under `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Roaming`). The new version loads in the next
session.

To have Claude Code keep it current by itself: `python3 <plugin>/scripts/pledge.py autoupdate` (the sign and
permission steps offer it). It sets `"autoUpdate": true` on the `separatrix` entry under `extraKnownMarketplaces`
in `~/.claude/settings.json`, which is what the auto-update toggle in `/plugin` > Marketplaces does, for setups
without `/plugin`. Claude Code then refreshes the marketplace in the background a few minutes into a session;
`autoupdate --off` turns it off. With it on, the plugin's own note waits two days for Claude Code to do the update
before telling the assistant.

If you installed the plugin from another marketplace, such as Anthropic's plugin directory, the update note and
`autoupdate` name that marketplace instead of `separatrix`, and for the official marketplaces, whose auto-update is on
by default, `autoupdate` has nothing to change. A copy from any marketplace but `separatrix` doesn't update itself:
the note has your assistant offer the update, and it runs the commands on your yes.

When a newer version of the pledge text itself comes out, that's a separate, once-only note: the pledge you
signed stays in force, and `/ai-pledge:versions` and `/ai-pledge:sign` are there if you choose to sign the new one.
