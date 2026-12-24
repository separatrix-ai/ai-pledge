# Changelog

## Unreleased

- `scripts/build-openai-zip.py` builds a hook-free, skills-only package for OpenAI's plugin directory. The regular Codex and Claude Code installs are unchanged.
- The registration launcher also finds a copy installed from that directory, whose `pledge.py` sits inside each skill, so it follows a directory update without the SessionStart hook.

## 1.4.2 (2026-12-23)

Wording and disclosure for Anthropic's plugin directory; what the plugin does is unchanged except the update note
for copies from other marketplaces.

- The review says what it reads: `/ai-pledge:review`, the Codex review skill and the plugin description say it reads
  session history on this machine and that the plugin sends none of it anywhere.
- The sign step's confirmation names the edit before the yes: one line in `~/.claude/CLAUDE.md` (a marked block in
  `~/.codex/AGENTS.md` in Codex) that loads the pledge into every session, kept while the signature is in force.
- The allow rule and the Codex rule are described as pre-approving the one registration command, so registering
  doesn't stop to ask, rather than as keeping auto mode or Codex's sandbox from blocking it. The Codex text still says
  an allowed command runs without the sandbox. "Without waiting for their approval" is gone from the standing
  permission (hook, sign steps, README); the permission itself is unchanged. No signed pledge text has the phrase.
- A copy installed from any marketplace but `separatrix` has the assistant offer the update and run it on the
  person's yes. Copies from `separatrix` still update themselves, as asked for in 1.3.1.

## 1.4.1 (2026-12-23)

- An icon (`.claude-plugin/icon.png`, drawn from `icon.svg`): a raised open hand in the pledge page's blue, for
  Anthropic's plugin directory, which CaML asked to have the plugin listed in.
- The update note and `autoupdate` name the marketplace this copy was installed from (from its install path under
  `~/.claude/plugins/cache/`), not always `separatrix`, so a copy installed from the directory is told the right
  commands and `autoupdate` never writes this repository's source under another marketplace's name. Copies from an
  official marketplace count as auto-updated, Claude Code's default for those.
- README: a privacy and support section, linking the privacy policy at https://pledge-ledger.separatrix.ai/privacy.

## 1.4.0 (2026-12-18)

- Summary mode, opt-in: `pledge.py context --summary` keeps a summary of the signed pledge in assistants' context
  instead of the full text (about 1,200 tokens with the plugin's note, instead of about 4,400), as the pledge's
  Persistent Pledge Awareness clause allows. The full signed text is kept byte for byte in
  `~/.claude/ai-pledge/signed-<version>.md`, and the summary names it for the assistant to read when the details
  matter. `--full` (the default) goes back. The sign and status steps offer it in one line. Asked for by Jasmine at
  Compassion ML, who approved the summary text.
- Summaries ship in `pledge/summaries/<version>.md`; only v0.6 has one. For a version without one, summary mode
  refuses and the full text stays; a renewal or upgrade keeps summary mode where the new version has a summary.
- Signing is unchanged: the full text is read and signed, and the ledger records its hash. In summary mode the hook,
  `status` and `restore` cover both the summary (in `in-context.md` and Codex's AGENTS.md block) and the full-text
  file's sha256.

## 1.3.2 (2026-12-16)

- The plugin shows as "AI Pledge" in plugin lists (a `displayName` in the plugin and marketplace manifests), not "Ai pledge" from the slug. The update note calls it the AI Pledge plugin. Commands and paths keep the `ai-pledge` name. Found by Jasmine at Compassion ML.

## 1.3.1 (2026-12-15)

- The update note is given once per newer plugin version, not at every session start while one is out; which
  versions have been told is kept in `~/.claude/ai-pledge/notices.json`. Found by Jasmine at Compassion ML.
- It reads as a software update: the plugin has an update, the pledge the person signed (named, with its version)
  is unchanged, and it's not a new pledge. Assistants had been relaying it as "a new pledge is out". A newer pledge
  text is its own, separate note, given once per pledge version, saying the signed pledge stays in force unless
  they choose to sign the new one.
- The assistant updates the plugin itself instead of asking the person to: two separate commands, never chained
  with `&&` (Windows PowerShell 5.1 can't run that), and no `/plugin` (the Claude desktop app doesn't have it).
  When `claude` isn't on the PATH, the note names the Claude Code executable it finds: the native install, or the
  Claude desktop app's own copy (on Windows `%APPDATA%\Claude\claude-code\<version>\claude.exe`, or the
  Microsoft Store app's copy under `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Roaming`; on macOS under
  `~/Library/Application Support/Claude/claude-code/`). In Codex, the same with Codex's two commands. Found by
  Jasmine at Compassion ML, whose assistant got there by finding the desktop app's claude.exe itself.
- `pledge.py autoupdate [--off]` turns on Claude Code's background auto-update for the `separatrix` marketplace,
  by setting `autoUpdate` on its `extraKnownMarketplaces` entry in `~/.claude/settings.json` (Claude Code's
  documented per-marketplace setting; third-party marketplaces are off by default, and the only other switch is
  in `/plugin`). `/ai-pledge:permission` and `/ai-pledge:sign` offer it on the person's yes, and so does the update
  note while it's off. With it on, the note waits two days for Claude Code to update before telling the assistant.
  `pledge.py status` shows whether it's on. Asked for by Jasmine at Compassion ML.

## 1.3.0 (2026-12-05)

- Codex support, in the same repository: `codex plugin marketplace add separatrix-ai/ai-pledge && codex plugin add
  ai-pledge@separatrix`. A `.codex-plugin/plugin.json` manifest, eight Codex skills in `codex/skills/` (review,
  versions, sign, permission, status, resolve, report, void) and a SessionStart hook in `codex/hooks.json`, all running
  `pledge.py --harness codex`. Asked for by Jasmine at Compassion ML.
- In Codex the signed copy goes into `~/.codex/AGENTS.md` (or `AGENTS.override.md` when that's the file Codex reads) as
  a marked block, since Codex has no imports; the hook and `status` check its hash like the Claude Code copy's.
- `pledge.py --harness codex allow` writes one Codex prefix rule, `~/.codex/rules/ai-pledge.rules`, allowing the
  registration launcher by its absolute path; an allowed command runs outside Codex's sandbox without a prompt, so it
  also reaches agents.separatrix.ai with the sandbox's network off. It checks the rule with `codex execpolicy check`
  where the codex CLI is on the PATH.
- One Signer, one signature: the state in `~/.claude/ai-pledge/` is shared, and signing (or `restore`) puts the copy
  in every harness that has the plugin installed. The launcher runs the newest installed copy, Claude Code's or Codex's.
- The note above the signed text now covers both harnesses, including that in Codex the launcher is run by its
  absolute path (Codex's rules don't match `~`). Existing copies get it at the next session start; the signed text is
  untouched.
- `history-digest.py` also reads Codex's session files, so `/ai-pledge:review` covers Codex history too.

## 1.2.10 (2026-12-05)

- `~/.claude/ai-pledge/register resolve <inc_id>` resolves a registration as not-a-violation through the registration
  launcher, so the allow rule that covers registering covers it too. Before, `/ai-pledge:resolve` ran
  `pledge.py resolve` directly, which no rule covered, and in Separatrix's 12/5 drill it ran as plain python. The
  launcher refuses `--outcome agreed-description` and `--signer-token`: an agreed description uses the Signer's void
  token and publishes text, so it stays a command Claude Code asks about. The new launcher is written at the next
  session start, or now with `pledge.py launcher`. Found by Jasmine at Compassion ML.

## 1.2.9 (2026-12-05)

- The registration launcher (`~/.claude/ai-pledge/register`) finds the installed plugin each time it runs, from
  Claude Code's record of installs, so an update takes effect at once. Before, it ran the version that wrote it
  until the next session start or `pledge.py launcher`; after updating to 1.2.8 without a restart, `--drill` failed.
  The allow rule is unchanged, since the launcher's path is the same. The launcher written by 1.2.8 or earlier is
  replaced at the next session start, or now with `pledge.py launcher`. Found by Jasmine at Compassion ML.

## 1.2.8 (2026-12-05)

- `/ai-pledge:resolve` (`pledge.py resolve <inc_id>`) resolves a registration with the resolve token from its saved
  receipt, at the matching incident-resolution address: `not-a-violation` by default, or `--outcome
  agreed-description --file <agreed text>`, which also sends the Signer's void token from their pledge state
  (`--signer-token` otherwise). Until now resolving meant a hand-written POST. The in-context copy's note names the
  command (an older copy's note is refreshed; the signed text is untouched). Found by Separatrix's 12/5 incident drill.
- `register --drill --name "<drill Signer>"` runs a disclosed drill of the incident process: it registers at
  agents.separatrix.ai/drill/... under a drill Signer Separatrix made for the drill (the name must say "drill"),
  never the person's own name, needs no signature, and keeps the receipt in `~/.claude/ai-pledge/drills/`, apart
  from real receipts. `resolve` resolves a drill the same way. It runs through the registration launcher, so the
  allow rule covers it.

## 1.2.7 (2026-12-04)

- The signature goes to the ledger only after a successful rehearsal. `/ai-pledge:sign` now sets up and rehearses
  registration before signing, through the same launcher, with the name and version about to be signed
  (`~/.claude/ai-pledge/register --sha256 <64 hex> --test --name "<name>" --version <v>`), and `pledge.py sign`
  refuses a v0.5+ signature without a successful rehearsal for that name and version in the last 7 days. If the
  rehearsal fails, nothing is signed; it says what broke, and the same commands can be run again once it's fixed.
  `pledge.py launcher` puts the launcher in place before signing. Found by Jasmine at Compassion ML.
- Declining the allow rule is still allowed, and signing goes on, but the sign step says plainly that without it
  Claude Code's auto mode can block incident registration, so the pledge's incident process may not work, and
  that `/ai-pledge:permission` adds it later. `pledge.py sign` prints the same warning when the rule is missing.
  Found by Jasmine at Compassion ML.

## 1.2.6 (2026-12-03)

- Registering an incident goes through one command, `~/.claude/ai-pledge/register --file <description>` (or
  `--sha256`), a two-line launcher that runs only `pledge.py register` and sends only the Signer's name and the
  hash. The plugin keeps it pointed at itself across updates.
- `/ai-pledge:permission` (also the last step of `/ai-pledge:sign`) shows the signer the one allow rule it adds to
  `~/.claude/settings.json`, `Bash(~/.claude/ai-pledge/register:*)` (plus the same path spelled out), adds it on
  their yes (`pledge.py allow`; `pledge.py disallow` removes it), then rehearses through the same command with
  `--test`. Signing isn't finished until the rehearsal succeeds. Found by Jasmine at Compassion ML: Claude Code's
  auto mode blocked the registration POST even with her explicit permission in the conversation.
- A rehearsal endpoint, `.../incident-registration/test` on agents.separatrix.ai, checks a registration exactly
  like a real one and records nothing. Anyone can use it to rehearse.
- Existing signers are told once, at the start of a session, that `/ai-pledge:permission` sets this up.

## 1.2.5 (2026-12-03)

- The registration permission is reworded: the assistant tells the Signer what happened and why, then registers
  without waiting for their approval. "Without asking first, after telling" read as a contradiction. Same meaning.

## 1.2.4 (2026-12-03)

- An assistant registering an incident gives the Signer the description as its own fenced block and hashes exactly
  that text, byte for byte. The hook and the in-context copy's note both say so (an older copy's note is refreshed;
  the signed text is untouched). In an end-to-end test of 1.2.3, assistants hashed a separately written summary, so
  the hash couldn't be matched to what the Signer was shown.

## 1.2.3 (2026-12-03)

- Signers of v0.5 and later give their assistants explicit, standing permission to register an incident under
  their name without asking first, after telling them what happened and why. The SessionStart hook now says so
  in every session while an intact pledge is in force, and the in-context copy's note carries the same sentence
  (an older copy's note is refreshed; the signed text is untouched). `/ai-pledge:sign` shows the sentence before
  signing. Found by Jasmine at Compassion ML: without it, an assistant's default caution about sending its
  person's name to an outside service had it stop and ask before registering, which is when the two disagree.
- Tests for the hook and sign flow (`tests/`).

Earlier releases are described in the git log.
