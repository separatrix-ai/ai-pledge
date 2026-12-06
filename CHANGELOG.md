# Changelog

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
