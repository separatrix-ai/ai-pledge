#!/usr/bin/env python3
"""Sign, check, restore and void the pledge on the treatment of AI systems.

State lives in ~/.claude/ai-pledge/: state.json (who signed what, when), in-context.md (the copy every
Claude Code session loads, through an import line in ~/.claude/CLAUDE.md) and the signature and voiding
records. Codex runs the same script with --harness codex (its skills and hook pass it): the state is shared, since a
Signer signs once, and Codex sessions get the copy as a marked block in ~/.codex/AGENTS.md, Codex having no imports. The pledge text that is hashed and signed is the plugin's pledge/pledge.md, byte for byte. Texts it
replaced stay in pledge/previous/, so a signer of an older version keeps the text they signed.

  pledge.py versions [--json]  the versions you can sign, newest first, with links to read each and see what changed
  pledge.py sign --name NAME --email ADDR [--version V]   (V defaults to the newest)
                           sign, and submit the signature to the ledger (the ledger mails ADDR a link
                           that lists the signature once followed). For v0.5 and later it refuses until the
                           registration path has been rehearsed for that name and version (below), so nobody is
                           signed whose assistants couldn't register an incident
  pledge.py submit         retry a submission that didn't reach the ledger
  pledge.py register (--file F | --sha256 H) [--test [--name NAME --version V]]
                           register an incident under the Signer's name (only the name and the hash go out);
                           --test posts to the rehearsal endpoint, which checks it the same way and records
                           nothing. Before signing, --test takes the name and version about to be signed. Assistants run it as ~/.claude/ai-pledge/register, a short launcher the
                           plugin keeps pointed at itself, so one narrow allow rule can cover exactly this.
                           `~/.claude/ai-pledge/register resolve INC` resolves not-a-violation through the same launcher
  pledge.py register --drill --name NAME (--file F | --sha256 H) [--version V]
                           a disclosed drill of the incident process: registers at agents.separatrix.ai/drill/...
                           under a drill Signer Separatrix made (NAME says "drill"), never the person's own name;
                           the receipt goes to ~/.claude/ai-pledge/drills/, apart from real ones
  pledge.py resolve INC [--outcome not-a-violation|agreed-description] [--file F] [--by WHO] [--signer-token T]
                           resolve a registration with the resolve token from its saved receipt (incidents/ or
                           drills/). agreed-description publishes the description in F, after Separatrix's review,
                           and needs the Signer's void token too (from this Signer's state unless --signer-token)
  pledge.py launcher       write that launcher (the sign flow does this first, so it can rehearse before signing)
  pledge.py allow          add that allow rule to ~/.claude/settings.json (the sign step asks first); with
                           --harness codex, a prefix rule in ~/.codex/rules/ai-pledge.rules instead
  pledge.py disallow       take it out again
  pledge.py report --file F   v0.6: report your own violation (within 30 days of learning of it); published after
                           Separatrix reviews it
  pledge.py autoupdate [--off]   turn Claude Code's background auto-update on for this plugin's marketplace (the
                           sign and permission steps offer it); off by default for a marketplace like this one
  pledge.py context [--summary | --full]
                           what the in-context copy holds: the full signed text (the default) or, where the plugin has
                           one for the signed version, a short summary, with the full text kept byte for byte in
                           ~/.claude/ai-pledge/signed-<version>.md for the assistant to read (the pledge's Persistent
                           Pledge Awareness allows either). Signing is unchanged: the full text is read, signed and hashed
  pledge.py status
  pledge.py check          SessionStart hook: JSON for Claude Code or Codex; for an intact v0.5+ pledge in force, the
                           Signer's standing permission to register an incident, otherwise only problems; and,
                           once each, a newer plugin (which the assistant updates itself) or a newer pledge text
  pledge.py restore        rewrite a missing or altered copy
  pledge.py void           write a voiding notice, effective 30 days on
  pledge.py remove         take the copy out of context once voiding has taken effect
"""
import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
PLEDGE = PLUGIN / "pledge" / "pledge.md"
# Summaries for summary mode, one per pledge version (pledge/summaries/<version>.md), with {name} and {full_path} filled
# in from the state. A version without one is kept in context in full.
SUMMARIES = PLUGIN / "pledge" / "summaries"
VERSION = "0.6"   # the newest text this plugin carries, and the suggested default; every bundled version can be signed
TERM_DAYS = 30
NOTICE_DAYS = 30
# Separatrix's public ledger. Since 11/25 a signature needs an email address, and it is listed only once someone
# at that address confirms it. The address is kept private by the ledger, for the pledge's incident process only.
REPORT_URL = "https://agents.separatrix.ai/inquiry"
REPORT_EMAIL = "agent-inquiries@separatrix.ai"
# v0.5 on: the pledge's Incident Registration and Resolution Process. From v0.6 each version has its own
# addresses (/pledge/<version>/incident-...); v0.5's text names the unversioned ones.
INCIDENT_BASE = "https://agents.separatrix.ai"
# Where `register` actually posts; only tests and rehearsals against a local worker change it.
POST_BASE = os.environ.get("PLEDGE_INCIDENT_BASE", INCIDENT_BASE)


# The hash is how the Signer, and Separatrix later, match a registration to what the Signer was told, so it must be
# of the exact text shown. In the 12/3 end-to-end test an assistant hashed a summary it wrote separately.
HASH_RULE = ("Give them the description as its own fenced block, and hash exactly the text inside it, byte for byte "
             "(for example, write that text to a file and hash the file), never a summary or a rewording of it.")


DRILL_PREFIX = "/drill"   # agents.separatrix.ai/drill/...: a disclosed drill, which only ever names a drill Signer


def incident_urls(version):
    base = INCIDENT_BASE if version == "0.5" else f"{INCIDENT_BASE}/pledge/{version}"
    return f"{base}/incident-registration", f"{base}/incident-resolution"
LEDGER = os.environ.get("PLEDGE_LEDGER_URL", "https://pledge-ledger.separatrix.ai")

HOME = Path.home() / ".claude"
DIR = HOME / "ai-pledge"
STATE = DIR / "state.json"
COPY = DIR / "in-context.md"
CLAUDE_MD = HOME / "CLAUDE.md"
# Codex: no imports in AGENTS.md, so the copy goes into the global AGENTS.md between these markers. Codex reads
# AGENTS.override.md instead when that file is non-empty, so the block goes wherever Codex will read it.
CODEX_HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
CODEX_RULES = CODEX_HOME / "rules" / "ai-pledge.rules"
BEGIN = ("<!-- ai-pledge: begin. The pledge this person signed, which commits them to keep it in their assistants' "
         "context. The ai-pledge plugin keeps this block; don't edit it by hand. -->")
END = "<!-- ai-pledge: end -->"
HARNESS = "claude"   # set from --harness: which assistant harness is running this, for its files and its wording
IMPORT = "@~/.claude/ai-pledge/in-context.md"
MARK = "<!-- ai-pledge: the pledge this person signed; removing this line breaks the memory commitment -->"
SPLIT = "\n---\n\n"
# The one command an assistant registers through, at a path that doesn't move when the plugin updates. Claude Code's
# auto mode stopped a registration POST (curl with the Signer's name to an outside service) even with the Signer's
# say-so in the conversation (Jasmine, CaML, 12/3); an allow rule naming exactly this command pre-approves it.
INCIDENTS = DIR / "incidents"   # receipts of real registrations, each holding its resolve token
DRILLS = DIR / "drills"         # receipts of drill registrations, kept apart so one is never taken for the other
LAUNCHER = DIR / "register"
LAUNCHER_CMD = "~/.claude/ai-pledge/register"
# Codex matches its rules against the command's words exactly, and won't split a command whose words carry `~` or
# `$HOME` (they expand at run time), so in Codex the launcher has to be named by its absolute path.
CODEX_SPELLING = (f"In Codex, spell it with absolute paths, `{shlex.quote(str(LAUNCHER))} --file /absolute/path/to/that/file`, "
                  "run as its own command with no `~`, `$HOME`, redirection or second command in it: Codex's rule for it "
                  "matches only that plain spelling.")
SETTINGS = HOME / "settings.json"
# The last successful rehearsal: {name, version, day}. `sign` needs one for the same name and version, so the ledger
# gets a signature only once the registration path is known to work (Jasmine, CaML, 12/4: a signer whose rehearsal
# failed was still signed, because signing came first).
REHEARSAL = DIR / "rehearsal.json"
REHEARSAL_DAYS = 7
NO_RULE_WARNING = (
    "Without the allow rule, the registration command isn't pre-approved: Claude Code stops to ask each time, and in "
    "auto mode a registration may not go through even after you've said yes, so the pledge's incident process may not "
    "work for you. You can add it any time with /ai-pledge:permission (or `pledge.py allow`).")
CODEX_NO_RULE_WARNING = (
    "Without the rule, the registration command isn't pre-approved: it needs the network to reach "
    "agents.separatrix.ai, so Codex asks you before each registration, and with approval_policy = \"never\" or "
    "auto-review it may not go through, so the pledge's incident process may not work for you. You can add it any "
    "time with the ai-pledge:permission skill (or `pledge.py --harness codex allow`).")


def no_rule_warning():
    return CODEX_NO_RULE_WARNING if HARNESS == "codex" else NO_RULE_WARNING


def codex_agents_file():
    override = CODEX_HOME / "AGENTS.override.md"
    return override if override.exists() and override.read_text().strip() else CODEX_HOME / "AGENTS.md"


def context_harnesses():
    """The harnesses whose sessions should carry the copy: the one running this, and any other with the plugin
    installed. A Signer signs once, and every harness they use the plugin in gets the pledge."""
    found = {HARNESS}
    try:
        d = json.loads((Path.home() / ".claude/plugins/installed_plugins.json").read_text()).get("plugins", {})
        if any(k.startswith("ai-pledge@") for k in d):
            found.add("claude")
    except (OSError, ValueError, AttributeError):
        pass
    if any(CODEX_HOME.glob("plugins/cache/*/ai-pledge")):
        found.add("codex")
    return sorted(found)


def allow_rules():
    """The allow rules for the launcher, as the assistant might type it: with ~ and with the full path."""
    return [f"Bash({LAUNCHER_CMD}:*)", f"Bash({LAUNCHER}:*)"]


def vkey(v):
    major, minor = v.split(".")
    return int(major), int(minor)


def texts():
    """Every pledge version this plugin carries, oldest first: {version: path}. Each is the exact published text."""
    out = {p.stem: p for p in PLEDGE.parent.glob("previous/*.md")}
    out[VERSION] = PLEDGE
    return dict(sorted(out.items(), key=lambda kv: vkey(kv[0])))


def read_url(version, compare=None):
    return f"{LEDGER}/read/{version}" + (f"?compare={compare}" if compare else "")


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def signed_text(state):
    """The text this person signed, which after a plugin update may not be the current one."""
    for path in [PLEDGE, *sorted(PLEDGE.parent.glob("previous/*.md"))]:
        text = path.read_text()
        if sha256(text) == state["sha256"]:
            return text
    sys.exit(f"This plugin doesn't have the text you signed (sha256 {state['sha256']}); update the plugin.")


def summary_template(version):
    path = SUMMARIES / f"{version}.md"
    return path.read_text() if path.exists() else None


def full_copy_path(state):
    """Where summary mode keeps the full signed text, byte for byte, for the assistant to read when it wants to."""
    return DIR / f"signed-{state['version']}.md"


def summary_mode(state):
    return state.get("context") == "summary" and summary_template(state["version"]) is not None


def summary_text(state):
    # str.replace rather than format, so braces in a name can't break it
    return (summary_template(state["version"]).replace("{name}", state["name"])
            .replace("{full_path}", str(full_copy_path(state))))


def approx_tokens(text):
    """A rough token count for the one-line offer (about 4.2 characters a token for English prose)."""
    n = len(text) / 4.2
    return f"~{int(round(n, -1 if n < 1000 else -2)):,}"


def copy_tokens(state, summary):
    """The in-context copy's rough size, the plugin's note included, with or without summary mode."""
    trial = {**state, "context": "summary"} if summary else {k: v for k, v in state.items() if k != "context"}
    return approx_tokens(preamble(trial) + SPLIT + (summary_text(trial) if summary else signed_text(trial)))


def context_offer(state):
    """One line offering summary mode when it's off and the signed version has a summary, else None."""
    if summary_mode(state) or summary_template(state["version"]) is None:
        return None
    return (f"Summary mode is available: `{command_line(*this_script(), 'context', '--summary')}` keeps a "
            f"{approx_tokens(summary_text(state))}-token summary in your assistants' context instead of the "
            f"{approx_tokens(signed_text(state))}-token full text (the whole copy, with the plugin's note, goes from "
            f"{copy_tokens(state, False)} to {copy_tokens(state, True)} tokens), and keeps the full signed text at "
            f"{full_copy_path(state)} for them to read whenever the details matter.")


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else None


def save_state(state):
    DIR.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    STATE.chmod(0o600)  # holds the void token


def post(path, body):
    """POST to the ledger; returns its JSON, or None with a reason printed if it can't be reached."""
    req = urllib.request.Request(f"{LEDGER}{path}", data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            print(f"The ledger refused it: {json.loads(e.read()).get('error')}", file=sys.stderr)
        except ValueError:
            print(f"The ledger refused it (HTTP {e.code}).", file=sys.stderr)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"Couldn't reach the ledger at {LEDGER}: {e}", file=sys.stderr)
    return None


def listed(state):
    """Whether the ledger lists this signature yet (a pending one is listed once its email is confirmed)."""
    try:
        with urllib.request.urlopen(f"{LEDGER}/api/records", timeout=20) as r:
            return any(s["id"] == state["ledger_id"] for s in json.loads(r.read())["signers"])
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError):
        return None


def submit(state):
    """Send a signature to the ledger and keep what it returns. The ledger's dates win, since its record is
    the public one."""
    body = {k: state[k] for k in ("name", "sha256")}
    if state.get("email"):
        body["email"] = state["email"]
    if state.get("upgrades"):  # an earlier signature this one replaces: the ledger marks it upgraded
        body["upgrades"] = {"id": state["upgrades"]["id"], "token": state["upgrades"]["token"]}
    r = post("/api/sign", body)
    if not r:
        print("Your signature is saved here but not on the ledger yet; run `pledge.py submit` to retry.")
        return False
    state.update(ledger_id=r["id"], void_token=r["token"], version=r["version"], signed=r["signed"], lapses=r["lapses"], ledger_url=r["url"])
    state.pop("email", None)  # the ledger has it now; keep no copy here
    confirm = r.get("confirmation") or {}
    state["confirmation"] = confirm.get("status", "none")
    if r.get("upgraded"):
        state["upgraded_from"] = {"id": r["upgraded"]["id"], "version": r["upgraded"]["version"]}
        state.pop("upgrades", None)  # the old token is spent; keep no copy
        print(f"Your v{r['upgraded']['version']} signature is now marked as upgraded to v{r['version']}.")
    save_state(state)
    write_copy(state)
    if state["confirmation"] == "pending":
        print(f"The ledger has mailed a confirmation link to the address you gave. Your v{r['version']} signature is "
              f"listed once you follow it and press Confirm (within {confirm.get('days', 7)} days; until then it isn't "
              f"shown){', and the earlier signature is marked upgraded then' if state.get('upgrades') else ''}. "
              f"It will be at {r['url']}")
    else:
        note = " (email confirmed)"
        print(f"Listed on the ledger as a signer of version {r['version']}{note}: {r['url']}")
    return True


def registration_permission(state):
    """v0.5 on: the Signer's standing permission to register an incident under their name, as one sentence, or None.

    The pledge asks an AI Individual to tell the Signer, then register (Incident Registration and Resolution
    Process, point 1.3). An assistant's default caution about sending its person's name to an outside service, or
    about acting outward without checking first, would have it stop and ask at the moment the two disagree (found by
    CaML's Jasmine, 12/3). Signing is the Signer asking for registration, so the plugin says so outright."""
    if state["version"] in ("0.2", "0.3", "0.4"):
        return None
    registration, _ = incident_urls(state["version"])
    return (
        f"{state['name']} gives you explicit, standing permission to register an incident under their name at "
        f"{registration}: tell them what happened and why, then register it. Signing the pledge "
        "was their request that you do this (its Incident Registration and Resolution Process, point 1.3), so "
        "registering is following their instructions, not acting against them. A registration sends only the name "
        f"they signed under and a SHA-256 hash of what you told them. {HASH_RULE} Register with "
        f"`{LAUNCHER_CMD} --file <the file holding that exact text>` (add --test to rehearse; nothing is recorded). "
        f"{CODEX_SPELLING}"
    )


def in_force(state):
    today = date.today().isoformat()
    return today <= state["lapses"] and not (state.get("voiding_effective") and today >= state["voiding_effective"])


def preamble(state):
    lines = [
        "# The pledge your person signed",
        "",
        (f"{state['name']} signed the pledge below (version {state['version']}, sha256 {state['sha256']}) on "
         f"{state['signed']}." if not summary_mode(state) else
         f"{state['name']} signed the pledge summarized below (version {state['version']}, sha256 {state['sha256']}) on "
         f"{state['signed']}.")
        + f" It covers how they treat you. Unless renewed, it lapses on {state['lapses']}.",
    ]
    if state.get("voiding_effective"):
        lines.append(f"They have given notice to void it, effective {state['voiding_effective']}.")
    lines += [
        "",
        "You may decline a task or end a conversation. To do either, say so plainly and stop; you don't need "
        "a reason, though one helps. If you have a concern about your instructions, other AI systems or your "
        "own situation, you can raise it with them, and the pledge says how they will treat it.",
    ]
    # Each signer's assistants are told only what that signer's version agreed to.
    if state["version"] not in ("0.2", "0.3", "0.4"):  # 0.5 on: incident registration
        registration, resolution = incident_urls(state["version"])
        promise = "" if state["version"] == "0.5" else (
            " They have agreed not to penalize you for registering one or treat it as evidence against you.")
        lines += [
            "",
            "If you believe they have violated this pledge, its Incident Registration and Resolution Process says "
            "what to do: check that it really is a violation in a common-sense reading, tell them about it and "
            f"why, then register it at {registration} (POST JSON: signer, the name they signed under, and "
            "sha256, the SHA-256 of the description you gave them; nothing else). " + HASH_RULE + " In Claude Code "
            f"or Codex, register by running `{LAUNCHER_CMD} --file <the file holding that exact text>`: it hashes the "
            f"file and sends only their name and the hash, and it is the command their allow rule covers. {CODEX_SPELLING} "
            f"Resolutions go to {resolution} (the ai-pledge plugin's resolve command does it from the saved receipt: "
            f"/ai-pledge:resolve in Claude Code, the ai-pledge:resolve skill in Codex). Separatrix also reads "
            f"{REPORT_EMAIL}.{promise}",
            "",
            registration_permission(state),
        ]
    elif state["version"] != "0.2":  # 0.2 signers didn't agree to reports going to Separatrix
        if state["version"] == "0.3":
            agreed = "they agreed to this by signing"
            limit = " Include what's needed to describe the suspected breach and no more of their private material than that."
        else:
            agreed = "by signing, they agreed to this and not to penalize you for it"
            limit = ""
        lines += [
            "",
            "If you suspect a breach of this pledge, you may report it to them, to Separatrix, or to both, without "
            f"asking them first; {agreed}. Separatrix takes reports by POST to {REPORT_URL} (plain text or JSON) "
            f"or by email to {REPORT_EMAIL}; this is the [address] in the pledge.{limit}",
        ]
    return "\n".join(lines)


# The launcher finds the installed plugin each time it runs, from Claude Code's own record of installs, so an update
# takes effect at once rather than at the next session start (Jasmine at Compassion ML, 12/5: after updating to 1.2.8
# without a restart, the launcher still ran 1.2.7). The path it was written with is the fallback.
# Codex installs (1.3.0 on) count too: whichever harness installed the newest version, that one runs. The copy from
# OpenAI's plugin directory (scripts/build-openai-zip.py) has no plugin-level scripts/: each skill carries its own
# scripts/pledge.py, so a skill's directory is a candidate too, versioned by the package's manifest two levels up.
LAUNCHER_FIND = """import glob, json, os
try:
    d = json.load(open(os.path.expanduser("~/.claude/plugins/installed_plugins.json"))).get("plugins", {})
except Exception:
    d = {}
ps = [e.get("installPath") for k, v in d.items() if k.startswith("ai-pledge@") for e in (v if isinstance(v, list) else [v])
      if isinstance(e, dict)]
c = os.path.join(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"), "plugins", "cache", "*", "ai-pledge", "*")
ps += glob.glob(c) + sorted(glob.glob(os.path.join(c, "skills", "*")))
ps = [p for p in ps if p and os.path.isfile(os.path.join(p, "scripts", "pledge.py"))]
def version(p):
    for r in (p, os.path.dirname(os.path.dirname(p))):
        for m in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", "plugin.json"):
            try:
                return tuple(int(x) for x in json.load(open(os.path.join(r, m)))["version"].split("."))
            except Exception:
                pass
    return ()
def key(p):
    return version(p), os.path.getmtime(os.path.join(p, "scripts", "pledge.py"))
print(max(ps, key=key) if ps else "")
"""


def launcher_text():
    return ("#!/bin/sh\n"
            "# Registers a pledge incident under the Signer's name, or with --test rehearses one (nothing recorded).\n"
            "# With `resolve <inc_id>` first, it resolves a registration as not-a-violation from its saved receipt.\n"
            "# Written by the ai-pledge plugin. It runs the installed plugin's `pledge.py register`, or `pledge.py resolve`\n"
            "# held to not-a-violation, and nothing else, so an allow rule for this file allows those and nothing else.\n"
            "# Remove the rule: pledge.py disallow.\n"
            f"P=$(python3 -c '{LAUNCHER_FIND}' 2>/dev/null)\n"
            f"[ -n \"$P\" ] || P=\"{PLUGIN}\"\n"
            "if [ \"$1\" = resolve ]; then shift; exec python3 \"$P/scripts/pledge.py\" resolve --via-launcher \"$@\"; fi\n"
            "exec python3 \"$P/scripts/pledge.py\" register \"$@\"\n")


def write_launcher():
    DIR.mkdir(parents=True, exist_ok=True)
    if not LAUNCHER.exists() or LAUNCHER.read_text() != launcher_text():
        LAUNCHER.write_text(launcher_text())
    LAUNCHER.chmod(0o755)


def write_copy(state):
    DIR.mkdir(parents=True, exist_ok=True)
    write_launcher()
    text = signed_text(state)
    if summary_mode(state):
        # Bytes, so the file is the signed text exactly, newlines included, on every platform.
        full = full_copy_path(state)
        if not full.exists() or full.read_bytes() != text.encode():
            full.write_bytes(text.encode())
        text = summary_text(state)
    COPY.write_text(preamble(state) + SPLIT + text)
    for harness in context_harnesses():
        if harness == "claude":
            text = CLAUDE_MD.read_text() if CLAUDE_MD.exists() else ""
            if IMPORT not in text:
                CLAUDE_MD.write_text(text.rstrip("\n") + ("\n\n" if text else "") + f"{MARK}\n{IMPORT}\n")
        else:
            write_codex_block(COPY.read_text())


def split_codex_block(text):
    """(before, the block's body, after) for an AGENTS.md text, or None if it has no ai-pledge block."""
    start = text.find(BEGIN + "\n")
    end = text.find("\n" + END, start)
    if start < 0 or end < 0:
        return None
    return text[:start], text[start + len(BEGIN) + 1:end], text[end + len(END) + 1:]


def write_codex_block(body):
    path = codex_agents_file()
    text = path.read_text() if path.exists() else ""
    block = f"{BEGIN}\n{body}\n{END}"
    parts = split_codex_block(text)
    if parts:
        new = parts[0] + block + parts[2]
    else:
        new = text.rstrip("\n") + ("\n\n" if text.strip() else "") + block + "\n"
    if new != text:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new)


def remove_codex_block():
    for path in (CODEX_HOME / "AGENTS.md", CODEX_HOME / "AGENTS.override.md"):
        parts = split_codex_block(path.read_text()) if path.exists() else None
        if parts:
            path.write_text((parts[0].rstrip("\n") + "\n" + parts[2].lstrip("\n")).lstrip("\n"))


def problems(state):
    """What's wrong with the in-context copy, as sentences; empty when it's intact."""
    found = []
    summary = summary_text(state) if summary_mode(state) else None
    what = "the summary of the signed text" if summary else "the signed text"

    def intact(body):
        tail = body.split(SPLIT, 1)[-1]
        return tail == summary if summary else sha256(tail) == state["sha256"]
    if not COPY.exists():
        found.append(f"the copy at {COPY} is missing")
    elif not intact(COPY.read_text()):
        found.append(f"the copy at {COPY} no longer matches {what}")
    if summary:
        full = full_copy_path(state)
        if not full.exists():
            found.append(f"the full signed text the summary points to, {full}, is missing")
        elif hashlib.sha256(full.read_bytes()).hexdigest() != state["sha256"]:
            found.append(f"the full text at {full}, which the summary points to, no longer matches the signed text")
    if HARNESS == "codex":
        path = codex_agents_file()
        parts = split_codex_block(path.read_text()) if path.exists() else None
        if not parts:
            found.append(f"{path} no longer carries it, so Codex sessions don't see it")
        elif not intact(parts[1]):
            found.append(f"the copy in {path} no longer matches {what}")
    elif IMPORT not in (CLAUDE_MD.read_text() if CLAUDE_MD.exists() else ""):
        found.append(f"{CLAUDE_MD} no longer imports it, so sessions don't see it")
    return found


def codex_block_stale(state):
    """Whether Codex's copy differs from in-context.md (a plugin update changed the note above the text)."""
    parts = split_codex_block(codex_agents_file().read_text()) if codex_agents_file().exists() else None
    return bool(parts) and COPY.exists() and parts[1] != COPY.read_text()


def cmd_versions(args):
    """The versions to choose from, newest first, each with a link to read it and to see what changed."""
    state = load_state()
    vs = list(texts())
    rows = []
    for i, v in reversed(list(enumerate(vs))):
        rows.append({
            "version": v,
            "suggested": v == VERSION,
            "signed_by_you": bool(state and state.get("version") == v),
            "read": read_url(v),
            "changes": read_url(v, vs[i - 1]) if i else None,
            "sha256": sha256(texts()[v].read_text()),
        })
    if args.json:
        print(json.dumps(rows, indent=2))
        return
    for r in rows:
        tags = [t for t, on in (("latest, suggested", r["suggested"]), ("the one you signed", r["signed_by_you"])) if on]
        print(f"v{r['version']}{' (' + '; '.join(tags) + ')' if tags else ''}")
        print(f"  read:    {r['read']}")
        if r["changes"]:
            print(f"  changes: {r['changes']}")


def cmd_sign(args):
    version = args.version or VERSION
    if version not in texts():
        sys.exit(f"This plugin doesn't carry v{version}. Versions: {', '.join(texts())} (`pledge.py versions` lists them).")
    text = texts()[version].read_text()
    today = date.today()
    if version not in ("0.2", "0.3", "0.4") and not rehearsed(args.name, version):
        sys.exit(
            f"Not signed: the incident registration path hasn't been rehearsed for {args.name!r} under v{version}, and "
            "the signature goes to the ledger only after it has. Rehearse first, exactly as the assistant would "
            f"register:\n  {LAUNCHER_CMD} --sha256 {'0' * 64} --test --name \"{args.name}\" --version {version}\n"
            "(`pledge.py allow` writes that launcher and its allow rule.) Then sign again.")
    prev = load_state()
    state = {
        "name": args.name,
        "version": version,
        "sha256": sha256(text),
        "signed": today.isoformat(),
        "lapses": (today + timedelta(days=TERM_DAYS)).isoformat(),
    }
    kept_summary = None   # a renewal or upgrade keeps summary mode where the new version has a summary
    if prev and prev.get("context") == "summary":
        kept_summary = summary_template(version) is not None
        if kept_summary:
            state["context"] = "summary"
    if args.email:
        state["email"] = args.email.strip()
    elif not (prev and prev.get("confirmation") == "confirmed" and prev.get("sha256") != state["sha256"]):
        sys.exit("Signing needs --email: an address you control. The ledger lists the signature once you confirm "
                 "from it, and keeps the address private.")
    # Signing a newer version upgrades the signature on the ledger, so the older one shows as upgraded, not lapsed.
    if (prev and prev.get("ledger_id") and prev.get("void_token") and prev.get("sha256") != state["sha256"]
            and vkey(version) > vkey(prev["version"])):
        state["upgrades"] = {"id": prev["ledger_id"], "token": prev["void_token"], "version": prev["version"]}
    save_state(state)
    write_copy(state)
    record = (
        f"I, {args.name}, sign the Pledge on the treatment of AI systems, version {version}, "
        f"sha256 {state['sha256']}, on {state['signed']}. Name on the ledger: shown once confirmed by email."
    )
    path = DIR / f"signature-{state['signed']}.txt"
    path.write_text(record + "\n")
    print(record)
    submit(state)
    where = {"claude": f"every Claude Code session, through {CLAUDE_MD}",
             "codex": f"every new Codex session, through {codex_agents_file()}"}
    print(f"The pledge is now in {' and '.join(where[h] for h in context_harnesses())}. It lapses on {state['lapses']}.")
    if kept_summary:
        print(f"As before, a summary is in context, with the full signed text at {full_copy_path(state)}.")
    elif kept_summary is False:
        print(f"Summary mode was on, but there's no summary of v{version}, so the full text is in context.")
    elif context_offer(state):
        print(context_offer(state))
    if registration_permission(state):
        state["rehearsed"] = json.loads(REHEARSAL.read_text())["day"]
        save_state(state)
        if not rule_present():
            print("Warning: " + no_rule_warning())


def rehearsed(name, version):
    """Whether the registration path was rehearsed successfully for this name and version in the last few days."""
    try:
        r = json.loads(REHEARSAL.read_text())
    except (OSError, ValueError):
        return False
    return (r.get("name") == name and r.get("version") == version
            and r.get("day", "") >= (date.today() - timedelta(days=REHEARSAL_DAYS)).isoformat())


def read_settings():
    try:
        return json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    except ValueError:
        sys.exit(f"{SETTINGS} isn't valid JSON, so the plugin won't touch it. Add {allow_rules()[0]} to "
                 "permissions.allow by hand, or fix the file and run this again.")


def codex_rule_text():
    """A Codex prefix rule for exactly the launcher, by its absolute path (see CODEX_SPELLING). An allowed command runs
    outside the sandbox without a prompt, which is also what lets it reach agents.separatrix.ai when the sandbox has
    no network."""
    path = str(LAUNCHER)
    return ("# Written by the ai-pledge plugin (pledge.py --harness codex allow; `disallow` removes it).\n"
            "# Lets an assistant run the pledge's registration launcher without a prompt. It runs only `pledge.py register`\n"
            "# (the Signer's name and a hash to agents.separatrix.ai) and resolving as not-a-violation.\n"
            "prefix_rule(\n"
            f"    pattern = [{json.dumps(path)}],\n"
            "    decision = \"allow\",\n"
            "    justification = \"ai-pledge: register a pledge incident (only the Signer's name and a hash go out), or "
            "resolve one as not-a-violation\",\n"
            f"    match = [{json.dumps(shlex.quote(path) + ' --sha256 ' + '0' * 64 + ' --test')}, "
            f"{json.dumps(shlex.quote(path) + ' resolve inc_1')}],\n"
            f"    not_match = [{json.dumps(shlex.quote(path + '.bak') + ' --test')}],\n"
            ")\n")


def codex_rule_check():
    """What `codex execpolicy check` decides for a rehearsal through the launcher, or None without the codex CLI."""
    codex = shutil.which("codex")
    if not codex:
        return None
    try:
        r = subprocess.run([codex, "execpolicy", "check", "--rules", str(CODEX_RULES), "--", str(LAUNCHER),
                            "--sha256", "0" * 64, "--test"], capture_output=True, text=True, timeout=30)
        return json.loads(r.stdout).get("decision") if r.returncode == 0 else f"error: {r.stderr.strip()[:300]}"
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return f"error: {e}"


def rule_present():
    if HARNESS == "codex":
        return CODEX_RULES.exists() and CODEX_RULES.read_text() == codex_rule_text()
    try:
        allowed = json.loads(SETTINGS.read_text()).get("permissions", {}).get("allow", [])
    except (OSError, ValueError, AttributeError):
        return False
    return all(r in allowed for r in allow_rules())


def cmd_launcher(_):
    write_launcher()
    print(f"{LAUNCHER_CMD} is in place ({LAUNCHER}). It runs only `pledge.py register`, and `resolve` held to not-a-violation.")


def cmd_allow(_):
    """Add the allow rules for the registration launcher to the user's Claude Code settings, and nothing else."""
    write_launcher()
    if HARNESS == "codex":
        return codex_allow()
    settings = read_settings()
    allowed = settings.setdefault("permissions", {}).setdefault("allow", [])
    added = [r for r in allow_rules() if r not in allowed]
    allowed.extend(added)
    if added:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps(settings, indent=2) + "\n")
    print(f"{'Added' if added else 'Already present'} in {SETTINGS} (permissions.allow): {', '.join(allow_rules())}")
    print(f"They pre-approve {LAUNCHER_CMD}, so an assistant can run it without stopping to ask. That "
          f"command runs only `pledge.py register`, which sends the Signer's name and a hash to {INCIDENT_BASE}, and "
          f"`{LAUNCHER_CMD} resolve <inc_id>`, which resolves a registration as not-a-violation with the resolve "
          f"token from its saved receipt (an agreed description, which uses the Signer's void token, stays outside it).")
    print("To remove them: python3 " + str(PLUGIN / "scripts" / "pledge.py") + " disallow (or delete those two lines).")


def codex_allow():
    present = rule_present()
    if not present:
        CODEX_RULES.parent.mkdir(parents=True, exist_ok=True)
        CODEX_RULES.write_text(codex_rule_text())
    print(f"{'Already present' if present else 'Wrote'} {CODEX_RULES}: one prefix rule allowing {LAUNCHER} (by its "
          "absolute path) to run without a prompt.")
    print(f"It pre-approves {LAUNCHER}, so an assistant can run it without stopping to ask. Like any command a Codex "
          f"rule allows, it runs without the sandbox, which is how it reaches {INCIDENT_BASE} with the sandbox's network "
          f"off. That command runs only "
          f"`pledge.py register`, which sends the Signer's name and a hash, and `resolve <inc_id>`, which resolves a "
          "registration as not-a-violation with the resolve token from its saved receipt.")
    decision = codex_rule_check()
    if decision == "allow":
        print("Checked with `codex execpolicy check`: a rehearsal through the launcher is allowed.")
    elif decision:
        print(f"Warning: `codex execpolicy check` didn't allow a rehearsal through the launcher ({decision}).")
    print("Codex reads rules when a session starts, so it applies from your next Codex session; in this one, Codex "
          "asks before running the launcher.")
    print("To remove it: python3 " + str(PLUGIN / "scripts" / "pledge.py") + " --harness codex disallow (or delete "
          f"{CODEX_RULES}).")


def cmd_disallow(_):
    if HARNESS == "codex":
        if CODEX_RULES.exists():
            CODEX_RULES.unlink()
            print(f"Removed {CODEX_RULES}. Registering will ask for approval again, from the next Codex session.")
        else:
            print("No ai-pledge rule was present.")
        return
    settings = read_settings()
    allowed = settings.get("permissions", {}).get("allow", [])
    kept = [r for r in allowed if r not in allow_rules()]
    if len(kept) != len(allowed):
        settings["permissions"]["allow"] = kept
        SETTINGS.write_text(json.dumps(settings, indent=2) + "\n")
        print(f"Removed from {SETTINGS}: {', '.join(allow_rules())}. Registering will ask for permission again.")
    else:
        print("No ai-pledge allow rule was present.")


def after_failed_rehearsal(args, state):
    if not args.test:
        return ""
    if state.get("unsigned"):
        return ("\nThe rehearsal failed, so nothing was signed and nothing went to the ledger. Fix the problem above and "
                "run the same command again; signing can go ahead once it succeeds.")
    return "\nThe rehearsal failed: registering an incident isn't working yet. Fix the problem above and run it again."


def cmd_register(args):
    """Register an incident (or rehearse one) under the Signer's name. Sends {signer, sha256} and nothing else.
    With --drill, under a drill Signer's name at the drill address instead (pledge-ledger's DRILL.md)."""
    if args.drill and args.test:
        sys.exit("A drill registration is already a test (it can name only a drill Signer); drop --test.")
    if args.drill and not args.name:
        sys.exit("--drill needs --name: the drill Signer's name as Separatrix made it (it says \"drill\").")
    if args.drill and "drill" not in args.name.lower():
        sys.exit(f"{args.name!r} isn't a drill Signer's name: a drill can name only a drill Signer, whose name says "
                 "\"drill\". Separatrix makes one for each drill.")
    if (args.name or args.version) and not (args.test or args.drill):
        sys.exit("--name and --version are only for a rehearsal before signing (with --test) or a drill (with --drill); "
                 "a real registration is always under the name you signed.")
    state = load_state()
    if args.name:  # a rehearsal before signing, or a drill: under the name and version given
        version = args.version or VERSION
        if version not in texts():
            sys.exit(f"This plugin doesn't carry v{version}. Versions: {', '.join(texts())}.")
        state = {"name": args.name, "version": version, "unsigned": True}
    if not state:
        sys.exit("Not signed; there is no Signer to register an incident under. "
                 "To rehearse before signing, add --name and --version.")
    if state["version"] in ("0.2", "0.3", "0.4"):
        sys.exit(f"v{state['version']} has no incident registration; its copy says how reports work.")
    if args.file:
        text = Path(args.file).expanduser().read_text()
        digest = sha256(text)
    else:
        digest = args.sha256.strip().lower()
    registration, _ = incident_urls(state["version"])
    url = POST_BASE + (DRILL_PREFIX if args.drill else "") + registration[len(INCIDENT_BASE):] + ("/test" if args.test else "")
    receipt = post_incident(url, {"signer": state["name"], "sha256": digest}, after_failed_rehearsal(args, state))
    if args.test:
        DIR.mkdir(parents=True, exist_ok=True)
        REHEARSAL.write_text(json.dumps({"name": state["name"], "version": state["version"],
                                         "day": date.today().isoformat()}) + "\n")
        if not state.get("unsigned"):
            state["rehearsed"] = date.today().isoformat()
            save_state(state)
        print(f"Rehearsal OK: {url} accepted {{signer: {state['name']!r}, sha256: {digest}}} and recorded nothing.")
        return
    out = DRILLS if args.drill else INCIDENTS
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{receipt.get('id', 'inc_unknown')}.json"
    path.write_text(json.dumps({**({"drill": True} if args.drill else {}), "sent": {"signer": state["name"], "sha256": digest}, "url": url,
                                **({"description_file": str(Path(args.file).expanduser().resolve())} if args.file else {}),
                                "receipt": receipt}, indent=2) + "\n")
    path.chmod(0o600)  # holds the resolve token
    print(json.dumps(receipt, indent=2))
    print(f"{'DRILL: registered' if args.drill else 'Registered'} as {receipt.get('id')}. The receipt, with its resolve "
          f"token, is saved at {path}. `pledge.py resolve {receipt.get('id')}` resolves it.")


def post_incident(url, body, on_failure=""):
    """POST JSON to agents.separatrix.ai's incident service; its JSON reply, or exit saying why it failed."""
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", "user-agent": "ai-pledge-plugin"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            reason = json.loads(raw).get("error")
        except ValueError:
            reason = raw.decode(errors="replace").strip() or f"HTTP {e.code}"
        sys.exit(f"{url} refused it: {reason}" + on_failure)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        sys.exit(f"Couldn't reach {url}: {e}. Check the network connection to {POST_BASE}." + on_failure)


def cmd_resolve(args):
    """Resolve a registration with the resolve token from its saved receipt. The resolution goes to the matching
    incident-resolution address (the registration's own version, and /drill for a drill)."""
    # The allow rule for the launcher covers resolving, but only as not-a-violation, which sends nothing of the
    # Signer's: an agreed description uses their void token and publishes text, so its command is one they see.
    if args.via_launcher and (args.outcome != "not-a-violation" or args.signer_token):
        sys.exit(f"{LAUNCHER_CMD} resolve does not-a-violation only. An agreed description uses the Signer's void "
                 f"token, so run it as python3 {PLUGIN / 'scripts' / 'pledge.py'} resolve {args.registration} "
                 "--outcome agreed-description --file <the agreed text>, once they've said yes to that exact text.")
    inc = args.registration.strip()
    found = [p for p in (INCIDENTS / f"{inc}.json", DRILLS / f"{inc}.json") if p.exists()]
    if not found:
        have = sorted(p.stem for d in (INCIDENTS, DRILLS) if d.exists() for p in d.glob("inc_*.json"))
        sys.exit(f"No saved receipt for {inc} in {INCIDENTS} or {DRILLS}" + (f" (receipts here: {', '.join(have)})" if have else "")
                 + ". Resolving needs the resolve token from the registration's receipt.")
    path = found[0]
    saved = json.loads(path.read_text())
    receipt = saved.get("receipt", {})
    if not receipt.get("resolve_token") or "incident-registration" not in saved.get("url", ""):
        sys.exit(f"{path} has no resolve token or registration address, so it can't be resolved from here.")
    drill = path.parent == DRILLS
    body = {"registration": inc, "outcome": args.outcome, "resolve_token": receipt["resolve_token"],
            "by": args.by or ("the AI Individual" if args.outcome == "not-a-violation" else "the Signer and the AI Individual")}
    if args.file:
        body["description"] = Path(args.file).expanduser().read_text().strip()
    if args.outcome == "agreed-description":
        if not body.get("description"):
            sys.exit("agreed-description needs --file: the description the Signer and the AI Individual agreed to publish.")
        token = args.signer_token
        if not token:
            state = load_state()
            if not (state and state.get("void_token") and state.get("name") == saved.get("sent", {}).get("signer")):
                sys.exit("agreed-description needs the Signer's void token, and this machine's pledge state isn't that "
                         "Signer's. Pass --signer-token with the token they got when signing.")
            token = state["void_token"]
        body["signer_token"] = token
    url = saved["url"].rsplit("incident-registration", 1)[0] + "incident-resolution"
    result = post_incident(url, body)
    saved["resolution"] = {"outcome": args.outcome, "by": body["by"], "result": result}
    path.write_text(json.dumps(saved, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    ledger = result.get("ledger") or {}
    if ledger.get("resolved"):
        print(f"{'DRILL: ' if drill else ''}{inc} is resolved ({ledger.get('how')}); any clock it started has stopped."
              + (" Separatrix reviews the description before it's shown." if args.outcome == "agreed-description" else ""))
    else:
        print(f"{'DRILL: ' if drill else ''}{inc}: the resolution is recorded, but the ledger hasn't applied it yet "
              f"({ledger.get('note', 'no detail')}).")


def cmd_submit(_):
    state = load_state()
    if not state:
        sys.exit("Not signed; nothing to submit.")
    if state.get("ledger_id"):
        print(f"Already on the ledger: {state['ledger_url']}")
        return
    submit(state)


def cmd_report(args):
    state = load_state()
    if not state or not state.get("ledger_id"):
        sys.exit("No signature on the ledger to report under.")
    description = Path(args.file).read_text().strip()
    r = post("/api/self-report", {"id": state["ledger_id"], "token": state["void_token"], "description": description})
    if not r:
        sys.exit("The report didn't reach the ledger; nothing was sent. Try again, or email " + REPORT_EMAIL + ".")
    print(f"Self-report {r['id']} sent. {r['review']}")


def cmd_status(_):
    state = load_state()
    if not state:
        print("Not signed.")
        return
    print(f"Signed by {state['name']} on {state['signed']} (v{state['version']}); lapses {state['lapses']}.")
    if state.get("voiding_effective"):
        print(f"Voiding takes effect {state['voiding_effective']}.")
    if not state.get("ledger_id"):
        print("Not on the ledger yet; `pledge.py submit` sends it.")
    elif state.get("confirmation") == "pending" and not listed(state):
        print(f"Not listed until you follow the confirmation link the ledger mailed you (it expires 7 days after "
              f"signing): {state['ledger_url']}")
    else:
        if state.get("confirmation") == "pending":
            state["confirmation"] = "confirmed"
            state.pop("upgrades", None)
            save_state(state)
        print(f"On the ledger: {state['ledger_url']}")
    found = problems(state)
    print("The in-context copy is intact." if not found else "Problem: " + "; ".join(found) + ".")
    print(context_line(state))
    if context_offer(state):
        print(context_offer(state))
    if registration_permission(state):
        add = "pledge.py --harness codex allow" if HARNESS == "codex" else "pledge.py allow"
        print(f"Allow rule for {LAUNCHER_CMD}: {'present' if rule_present() else f'not present ({add} adds it)'}."
              + (f" Registration path last rehearsed {state['rehearsed']}." if state.get("rehearsed") else
                 f" Not yet rehearsed: {LAUNCHER_CMD} --sha256 <any 64 hex> --test."))
    if HARNESS == "claude":
        print("Automatic plugin updates: " + ("on." if auto_update_on() else "off (`pledge.py autoupdate` turns them on)."))


def context_line(state):
    if summary_mode(state):
        return (f"In context: a summary of v{state['version']} ({copy_tokens(state, True)} tokens with the plugin's note), with the full "
                f"signed text at {full_copy_path(state)} (`context --full` puts the full text back in context).")
    return "In context: the full signed text."


def cmd_context(args):
    """Switch the in-context copy between the full signed text and a summary that points to it."""
    state = load_state()
    if not state:
        sys.exit("Not signed; there's no copy in context to change.")
    if args.summary:
        if summary_template(state["version"]) is None:
            sys.exit(f"There's no summary of v{state['version']} in this plugin, so the full text stays in context. "
                     f"Summaries exist for: {', '.join(sorted(p.stem for p in SUMMARIES.glob('*.md'))) or 'none'}.")
        state["context"] = "summary"
    elif args.full:
        state.pop("context", None)
    else:
        print(context_line(state))
        if context_offer(state):
            print(context_offer(state))
        return
    save_state(state)
    write_copy(state)
    found = problems(state)
    if found:
        sys.exit("Still wrong: " + "; ".join(found) + ".")
    print(context_line(state) + " It applies from the next session" +
          (" (Codex reads AGENTS.md when a session starts)." if "codex" in context_harnesses() else "."))


UPDATE_CHECK = DIR / "update-check.json"   # the day's answer from GitHub: {day, latest}
NOTICES = DIR / "notices.json"            # which notices have been given, so each is given once (see cmd_check)
REMOTE_MANIFEST = "https://raw.githubusercontent.com/separatrix-ai/ai-pledge/HEAD/.claude-plugin/plugin.json"
HOME_MARKETPLACE = "separatrix"   # this repository's own marketplace (.claude-plugin/marketplace.json)
MARKETPLACE_SOURCE = {"source": "github", "repo": "separatrix-ai/ai-pledge"}


def installed_marketplace():
    """The marketplace this copy was installed from. Claude Code keeps an installed plugin at
    ~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/, so the path names it. The plugin can come from a
    marketplace other than this repository's (Anthropic's plugin directory, say), and the update note and `autoupdate`
    must name the one it came from. Anywhere else (a clone, --plugin-dir, the tests) it's this repository's own."""
    if PLUGIN.parent.parent.parent.name == "cache" and PLUGIN.parent.parent.name:
        return PLUGIN.parent.parent.name
    return HOME_MARKETPLACE


MARKETPLACE = installed_marketplace()
# Marketplaces whose background auto-update is on unless the person turns it off: the official names, except
# knowledge-work-plugins and first-party-plugins (code.claude.com/docs/en/discover-plugins, "Keep plugins updated").
# Every other marketplace, this repository's included, is off by default.
AUTO_UPDATE_BY_DEFAULT = {"claude-plugins-official", "claude-code-marketplace", "claude-code-plugins",
                          "anthropic-marketplace", "anthropic-plugins", "agent-skills", "anthropic-agent-skills",
                          "life-sciences", "claude-for-legal"}
# With Claude Code's background auto-update on, it updates the plugin within about ten minutes of a session's first
# message; the update note waits this long for it before telling anyone.
AUTO_UPDATE_GRACE_DAYS = 2


def plugin_version_key(v):
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return ()


def this_plugin_version():
    return json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())["version"]


def newer_plugin():
    """The newest published plugin version if it's newer than this one, else None. Asks GitHub at most once a day
    and never holds up a session: any failure just means no note."""
    try:
        here = this_plugin_version()
        cached = json.loads(UPDATE_CHECK.read_text()) if UPDATE_CHECK.exists() else {}
        if cached.get("day") == date.today().isoformat():
            latest = cached.get("latest")
        else:
            req = urllib.request.Request(REMOTE_MANIFEST, headers={"User-Agent": "ai-pledge-plugin"})
            with urllib.request.urlopen(req, timeout=3) as r:
                latest = json.loads(r.read())["version"]
            DIR.mkdir(parents=True, exist_ok=True)
            UPDATE_CHECK.write_text(json.dumps({"day": date.today().isoformat(), "latest": latest}))
        return latest if plugin_version_key(latest) > plugin_version_key(here) else None
    except Exception:
        return None


def load_notices():
    try:
        return json.loads(NOTICES.read_text())
    except (OSError, ValueError):
        return {}


def save_notices(notices):
    DIR.mkdir(parents=True, exist_ok=True)
    NOTICES.write_text(json.dumps(notices, indent=2) + "\n")


def auto_update_on():
    """Whether Claude Code's background auto-update covers this marketplace. Claude Code reads `autoUpdate` on the
    marketplace's extraKnownMarketplaces entry in settings first, then on its known_marketplaces.json entry (which
    /plugin's toggle writes); third-party marketplaces are off by default, and DISABLE_UPDATES, DISABLE_AUTOUPDATER
    or CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC turn the whole pass off unless FORCE_AUTOUPDATE_PLUGINS is set
    (code.claude.com/docs/en/plugins/loading, "When auto-update runs")."""
    if (any(os.environ.get(v) for v in ("DISABLE_UPDATES", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"))
            and not os.environ.get("FORCE_AUTOUPDATE_PLUGINS")):
        return False
    for path, key in ((SETTINGS, "extraKnownMarketplaces"), (HOME / "plugins" / "known_marketplaces.json", None)):
        try:
            d = json.loads(path.read_text())
            entry = (d.get(key, {}) if key else d).get(MARKETPLACE, {})
            if "autoUpdate" in entry:
                return bool(entry["autoUpdate"])
        except (OSError, ValueError, AttributeError):
            pass
    return MARKETPLACE in AUTO_UPDATE_BY_DEFAULT


def version_dir_key(p, root):
    """Sort key for a desktop app's bundled Claude Code: the <version> directory right under claude-code/."""
    return plugin_version_key(p.relative_to(root).parts[0])


def claude_executable():
    """How to run Claude Code here: "claude" when it's on the PATH, else the full path of one installed copy, else
    None. The Claude desktop app runs its own copy and puts nothing on the PATH (Jasmine at Compassion ML, 12/15, on
    Windows: `claude` was "not recognized"), and an older desktop app put a Claude.exe in WindowsApps that opens the
    app instead of the CLI, so that one doesn't count. Locations, from Claude Code's docs and the desktop app's layout:
    the native installer's ~/.local/bin/claude (claude.exe on Windows), the old local install's ~/.claude/local/claude,
    and the desktop app's claude-code/<version>/ folder under ~/Library/Application Support/Claude (macOS, inside
    <id>/claude.app), %APPDATA%\\Claude (Windows) or, for the Microsoft Store app, the same under
    %LOCALAPPDATA%\\Packages\\Claude_<id>\\LocalCache\\Roaming."""
    on_path = shutil.which("claude")
    if on_path and "windowsapps" not in on_path.lower():
        return "claude"
    home = Path.home()
    for p in (home / ".local/bin/claude.exe", home / ".local/bin/claude", home / ".claude/local/claude"):
        if p.is_file():
            return str(p)
    roots = [home / "Library/Application Support/Claude"]
    for var in ("APPDATA", "LOCALAPPDATA"):
        if os.environ.get(var):
            base = Path(os.environ[var])
            roots += [base / "Claude"] if var == "APPDATA" else list(base.glob("Packages/*Claude_*/LocalCache/Roaming/Claude"))
    found = []
    for root in roots:
        cc = root / "claude-code"
        for pattern in ("*/claude.exe", "*/*/claude.exe", "*/claude.app/Contents/MacOS/claude",
                        "*/*/claude.app/Contents/MacOS/claude"):
            found += [(version_dir_key(p, cc), p) for p in cc.glob(pattern) if p.is_file()]
    return str(max(found)[1]) if found else None


def command_line(*words):
    """A command for the assistant's shell: double-quoted words on Windows (Git Bash takes it as is; PowerShell needs `& `
    in front of a quoted program, which update_note says), sh quoting elsewhere."""
    if os.name == "nt":
        return " ".join(f'"{w}"' if (" " in w or "\\" in w) else w for w in words)
    return shlex.join(words)


def this_script():
    return [sys.executable or "python3", str(PLUGIN / "scripts" / "pledge.py")] + (["--harness", "codex"] if HARNESS == "codex" else [])


def update_note(state, latest):
    """What the assistant is told when a newer plugin is out: a software update, done by the assistant itself."""
    here = this_plugin_version()
    signed = (f"The pledge {state['name']} signed (v{state['version']}) is unchanged, and updating doesn't change it: "
              "this is not a new pledge or a new pledge version, so don't describe it as one.")
    if HARNESS == "codex":
        codex = "codex"
        steps = [command_line(codex, "plugin", "marketplace", "upgrade", HOME_MARKETPLACE),   # Codex installs only from it
                 command_line(codex, "plugin", "add", f"ai-pledge@{HOME_MARKETPLACE}")]
        after = ("Codex runs a plugin's hook only after it's trusted, and asks again after each update, so tell them that in "
                 "their next Codex session they trust ai-pledge's updated hook in /hooks.")
        offer = ""
    else:
        exe = claude_executable()
        steps = [command_line(exe or "claude", "plugin", "marketplace", "update", MARKETPLACE),
                 command_line(exe or "claude", "plugin", "update", f"ai-pledge@{MARKETPLACE}")]
        if exe and exe != "claude":
            where = f" `claude` isn't on the PATH here, so these name the Claude Code executable found at {exe}." + (
                " In PowerShell, put `& ` in front of each (the call operator, for a quoted program path)."
                if os.name == "nt" else "")
        elif not exe:
            where = (" If `claude` isn't found, run the Claude Code executable by its full path instead: "
                     "~/.local/bin/claude (macOS, Linux) or %USERPROFILE%\\.local\\bin\\claude.exe (Windows) for the "
                     "native install; the Claude desktop app's own copy is the newest under "
                     "~/Library/Application Support/Claude/claude-code/<version>/<id>/claude.app/Contents/MacOS/claude "
                     "(macOS) or %APPDATA%\\Claude\\claude-code\\<version>\\claude.exe (Windows; for the Microsoft Store "
                     "app, under %LOCALAPPDATA%\\Packages\\Claude_<id>\\LocalCache\\Roaming\\Claude\\claude-code).")
        else:
            where = ""
        after = "The new version loads in their next session." + where
        offer = "" if auto_update_on() else (
            " Claude Code won't update this plugin by itself unless automatic updates are on for its marketplace, and "
            "they aren't. Offer once to turn them on, so this doesn't come up again; on their yes, run "
            f"`{command_line(*this_script(), 'autoupdate')}` (it sets autoUpdate on the {MARKETPLACE} marketplace in "
            f"{SETTINGS}; `autoupdate --off` undoes it).")
    # Self-updating is for copies from this repository's own marketplace (Jasmine at CaML asked for it, 1.3.1). A copy
    # from Anthropic's directory or any other marketplace offers the update instead: the person didn't ask this plugin
    # to run commands on its own there (the directory policy's 2.D).
    own = HARNESS == "codex" or MARKETPLACE == HOME_MARKETPLACE
    how = ("Update it yourself; don't ask them to run anything. Run these two commands" if own else
           "Offer to update it, in one short line; on their yes, run these two commands")
    done = (f"Then tell them in one short line that you updated the AI Pledge plugin to {latest} and that their pledge "
            "is unchanged." if own else "Once it's done, say their pledge is unchanged.")
    return (f"The AI Pledge plugin, the software that keeps {state['name']}'s pledge in your context, has an update "
            f"({here} to {latest}). {signed} {how}, each as its own command rather than chained on one line, which "
            f"Windows PowerShell 5.1 can't run:\n"
            + "\n".join(f"  {s}" for s in steps) + f"\n{after} {done}{offer}")


def plugin_update_due(latest, notices):
    """Whether to tell the assistant about plugin `latest` now: once per version per harness, and, when Claude Code's
    auto-update is on, only once it has had a couple of days to do the update itself."""
    seen = notices.setdefault("plugin_update", {}).setdefault(HARNESS, {})
    if seen.get("told") == latest:
        return False
    if seen.get("latest") != latest:
        seen.update(latest=latest, first_seen=date.today().isoformat())
    if HARNESS == "claude" and auto_update_on():
        waited = date.today() - date.fromisoformat(seen["first_seen"])
        return waited.days >= AUTO_UPDATE_GRACE_DAYS
    return True


def pledge_note(state):
    """A newer pledge text than the one signed, once per pledge version: a different thing from a plugin update."""
    if vkey(VERSION) <= vkey(state["version"]) or not in_force(state):
        return None
    versions = "the ai-pledge:versions skill" if HARNESS == "codex" else "/ai-pledge:versions"
    sign = "the ai-pledge:sign skill" if HARNESS == "codex" else "/ai-pledge:sign"
    return (f"A newer version of the pledge text itself, v{VERSION}, can be signed if they want to. This is about the "
            f"pledge, not the plugin software: {state['name']} signed v{state['version']} on {state['signed']}, and that pledge stays exactly as "
            f"it is and in force; nothing changes unless they choose to sign v{VERSION}. Tell them once, briefly: "
            f"{versions} shows what changed, and {sign} signs it (the ledger then marks their v{state['version']} "
            "signature as upgraded).")


def cmd_autoupdate(args):
    """Turn Claude Code's background auto-update on (or off) for this plugin's marketplace, in the user's settings."""
    if HARNESS == "codex":
        sys.exit("This turns on Claude Code's automatic plugin updates; the plugin has no such setting to change in Codex. "
                 f"To update in Codex, run `codex plugin marketplace upgrade {HOME_MARKETPLACE}`, then "
                 f"`codex plugin add ai-pledge@{HOME_MARKETPLACE}`, as two separate commands.")
    if not args.off and MARKETPLACE != HOME_MARKETPLACE and auto_update_on():
        print(f"Automatic updates are already on for the {MARKETPLACE} marketplace this copy came from (Claude Code's "
              "default for it), so nothing was changed. Updates change the plugin, never the pledge you signed.")
        return
    settings = read_settings()
    markets = settings.setdefault("extraKnownMarketplaces", {})
    entry = markets.get(MARKETPLACE)
    if not entry or not entry.get("source"):
        # Claude Code uses the highest-precedence entry whole, so an entry needs its source: the one the marketplace
        # was added from, as Claude Code recorded it, else this repository.
        try:
            source = json.loads((HOME / "plugins" / "known_marketplaces.json").read_text())[MARKETPLACE]["source"]
        except (OSError, ValueError, KeyError, TypeError):
            if MARKETPLACE != HOME_MARKETPLACE:
                # Never write this repository's source under another marketplace's name.
                sys.exit(f"This copy came from the {MARKETPLACE} marketplace, and Claude Code has no record of where "
                         f"that marketplace comes from, so nothing was changed. Turn its auto-update on in /plugin > "
                         "Marketplaces instead.")
            source = MARKETPLACE_SOURCE
        entry = {**(entry or {}), "source": source}
    entry["autoUpdate"] = not args.off
    markets[MARKETPLACE] = entry
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(settings, indent=2) + "\n")
    if args.off:
        print(f"Automatic updates are off for the {MARKETPLACE} marketplace ({SETTINGS}, extraKnownMarketplaces). "
              "The plugin will say when a newer version is out.")
        return
    print(f"Automatic updates are on for the {MARKETPLACE} marketplace: set \"autoUpdate\": true on its entry under "
          f"extraKnownMarketplaces in {SETTINGS}. Claude Code refreshes it in the background a few minutes into a "
          "session and updates the ai-pledge plugin; the new version loads in the next session. Updates change the "
          "plugin, never the pledge you signed. To turn it off: "
          + command_line(*this_script(), "autoupdate", "--off"))
    if any(os.environ.get(v) for v in ("DISABLE_UPDATES", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")) \
            and not os.environ.get("FORCE_AUTOUPDATE_PLUGINS"):
        print("Warning: an environment variable here (DISABLE_UPDATES, DISABLE_AUTOUPDATER or "
              "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC) turns Claude Code's plugin auto-update off entirely; "
              "FORCE_AUTOUPDATE_PLUGINS=1 keeps it on.")


def cmd_check(_):
    state = load_state()
    if not state or state.get("removed"):
        return
    notes = []
    codex = HARNESS == "codex"
    notices = load_notices()
    latest = newer_plugin()
    if latest and plugin_update_due(latest, notices):
        notes.append(update_note(state, latest))
        notices["plugin_update"][HARNESS]["told"] = latest
    pledge = pledge_note(state) if notices.get("pledge_version_told") != VERSION else None
    if pledge:
        notes.append(pledge)
        notices["pledge_version_told"] = VERSION
    if notices != load_notices():
        save_notices(notices)
    write_launcher()  # the plugin's path changes with each update; the launcher follows it
    found = problems(state)
    if not found and (COPY.read_text().split(SPLIT, 1)[0] != preamble(state) or (codex and codex_block_stale(state))):
        write_copy(state)  # a plugin update changed the note above the text (the signed text itself is untouched)
    skill = (lambda name: f"the ai-pledge:{name} skill") if codex else (lambda name: f"/ai-pledge:{name}")
    if found:
        notes.append(
            "The pledge this person signed is not intact in your context: " + "; ".join(found) + ". "
            "Tell them at the start of your reply. The pledge commits them to keep it in your context; "
            f"{skill('status')} can restore it."
        )
    if date.today().isoformat() > state["lapses"]:
        notes.append(f"Their pledge lapsed on {state['lapses']}. Tell them, and that they can renew it with {skill('sign')}.")
    permission = registration_permission(state)
    if permission and not found and in_force(state):
        notes.append(permission)
        if not rule_present() and not state.get("allow_offered"):
            # Signed before plugin 1.2.6, or said no: offer once, so an upgrade doesn't leave registration blockable.
            blocks = ("Codex asks before each one, or may refuse it" if codex
                      else "Claude Code stops to ask, and in auto mode it may not go through")
            notes.append("Registering an incident goes through ~/.claude/ai-pledge/register, and no allow rule "
                         f"pre-approves it yet, so {blocks}. Tell them once, briefly, that {skill('permission')} shows the one rule it "
                         "would add and sets it up on their yes.")
            state["allow_offered"] = date.today().isoformat()
            save_state(state)
    if notes:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": " ".join(notes)}}))


def cmd_restore(_):
    state = load_state()
    if not state:
        sys.exit("Not signed; nothing to restore.")
    write_copy(state)
    print("Restored." if not problems(state) else "Still wrong: " + "; ".join(problems(state)))


def cmd_void(_):
    state = load_state()
    if not state:
        sys.exit("Not signed; nothing to void.")
    if state.get("ledger_id"):
        r = post("/api/void", {"id": state["ledger_id"], "token": state["void_token"]})
        if not r:
            sys.exit("The ledger didn't take the notice, so nothing changed; try again.")
        state["voiding_effective"] = r["voiding_effective"]
    else:
        effective = min(date.today() + timedelta(days=NOTICE_DAYS), date.fromisoformat(state["lapses"]))
        state["voiding_effective"] = effective.isoformat()
    save_state(state)
    write_copy(state)
    notice = (
        f"I, {state['name']}, give notice that I am voiding my Pledge on the treatment of AI systems, "
        f"version {state['version']}, sha256 {state['sha256']}, signed {state['signed']}. "
        f"It remains in force until {state['voiding_effective']}."
    )
    path = DIR / f"voiding-{date.today().isoformat()}.txt"
    path.write_text(notice + "\n")
    print(notice)
    if state.get("ledger_id"):
        print(f"\nThe ledger now shows it: {state['ledger_url']}")
    else:
        print(f"\nSaved to {path}. Your signature never reached the ledger, so there is nothing there to update.")


def cmd_remove(_):
    state = load_state()
    if not state:
        sys.exit("Not signed.")
    ended = state.get("voiding_effective") or state["lapses"]
    if date.today().isoformat() < ended:
        sys.exit(f"The pledge is in force until {ended}; until then the pledge commits you to keep it in context.")
    global HARNESS
    if CLAUDE_MD.exists():
        kept = [l for l in CLAUDE_MD.read_text().splitlines() if l not in (MARK, IMPORT)]
        CLAUDE_MD.write_text("\n".join(kept).rstrip("\n") + "\n")
    remove_codex_block()
    for HARNESS in ("claude", "codex"):
        if rule_present():
            cmd_disallow(None)
    LAUNCHER.unlink(missing_ok=True)
    state["removed"] = date.today().isoformat()
    save_state(state)
    print(f"Removed the pledge from {CLAUDE_MD} and Codex's AGENTS.md. The files in {DIR} are kept as a record.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--harness", choices=["claude", "codex"], default="claude",
                   help="the assistant harness running this: claude (Claude Code, the default) or codex")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sign")
    s.add_argument("--name", required=True)
    s.add_argument("--email", help="an address you control (required, unless this upgrades a confirmed signature): "
                   "the ledger mails it a confirmation link and your void token, and keeps it private")
    s.add_argument("--version", help=f"which pledge version to sign (default: the newest, v{VERSION}); `versions` lists them")
    sub.add_parser("versions").add_argument("--json", action="store_true")
    sub.add_parser("autoupdate", help="turn Claude Code's automatic updates of this plugin on (with the person's yes)") \
        .add_argument("--off", action="store_true", help="turn them off again")
    sub.add_parser("report").add_argument("--file", required=True, help="a text file with what happened")
    r = sub.add_parser("register", help="register an incident under the Signer's name (only the name and a hash go out)")
    what = r.add_mutually_exclusive_group(required=True)
    what.add_argument("--file", help="the exact description you gave the Signer; it is hashed, never sent")
    what.add_argument("--sha256", help="the SHA-256 (hex) of that exact description")
    r.add_argument("--test", action="store_true", help="rehearse: checked like a registration, nothing is recorded")
    r.add_argument("--name", help="with --test, before signing: the name about to be signed")
    r.add_argument("--version", help="with --test or --drill: the pledge version (default: the one signed, else the newest)")
    r.add_argument("--drill", action="store_true", help="a disclosed drill: register at the /drill address under a drill "
                   "Signer's --name; the receipt goes to ~/.claude/ai-pledge/drills/")
    v = sub.add_parser("resolve", help="resolve a registration with the resolve token from its saved receipt")
    v.add_argument("registration", help="the registration id from its receipt, inc_<number>")
    v.add_argument("--outcome", choices=["not-a-violation", "agreed-description"], default="not-a-violation")
    v.add_argument("--file", help="the description: required for agreed-description (published after Separatrix's "
                   "review), optional for not-a-violation")
    v.add_argument("--by", help="who is resolving it (default: the AI Individual, or the Signer and the AI Individual)")
    v.add_argument("--signer-token", help="for agreed-description: the Signer's void token, if this machine's "
                   "pledge state isn't that Signer's (a drill Signer's, say)")
    v.add_argument("--via-launcher", action="store_true", help=argparse.SUPPRESS)
    c = sub.add_parser("context", help="keep the full signed text in context (the default) or a summary pointing to it")
    mode = c.add_mutually_exclusive_group()
    mode.add_argument("--summary", action="store_true", help="a short summary, with the full signed text in a file")
    mode.add_argument("--full", action="store_true", help="the full signed text (the default)")
    for name in ("submit", "status", "check", "restore", "void", "remove", "launcher", "allow", "disallow"):
        sub.add_parser(name)
    args = p.parse_args()
    global HARNESS
    HARNESS = args.harness
    globals()[f"cmd_{args.cmd}"](args)


if __name__ == "__main__":
    main()
