#!/usr/bin/env python3
"""Build the package for OpenAI's plugin directory (shared by ChatGPT and Codex): dist/ai-pledge-openai-<version>.zip.

    python3 scripts/build-openai-zip.py [--out DIR]

It prints the ZIP's path. Jai uploads it at platform.openai.com/plugins from Separatrix's verified org; this script
only builds it. The regular Codex install (.codex-plugin/, with its SessionStart hook) is unchanged by it.

How the directory copy differs from the repository's Codex plugin, and why:
- No lifecycle hooks. OpenAI: "Plugins containing lifecycle hooks aren't eligible for the public plugin directory."
  codex/hooks.json and hooks/ stay out, and the manifest names none. The signed pledge still reaches every Codex
  session through the ~/.codex/AGENTS.md block the sign skill writes. What the hook did at session start (tell the
  assistant if that copy went missing or the pledge lapsed, offer the allow rule once, note plugin updates) the
  status skill does on demand; the launcher finds the newest install by itself (LAUNCHER_FIND in pledge.py).
- Each skill is self-contained. OpenAI scans and stores each skill as its own bundle ("Each compressed skill bundle
  must be within the MiB limit"), with `scripts/`, `references/` and `assets/` beside SKILL.md; its own directory
  plugins do the same (openai/plugins: zotero's skills/zotero/scripts/zotero.py, and life-science-research's one
  rest_request.py copied into each of 30 skills). So every skill that runs pledge.py carries scripts/pledge.py and
  pledge/ (pledge.py finds the texts one level above itself), and the skills say `<skill>` (this SKILL.md's
  directory) where the repository's say `<plugin>` (three levels up).
- Codex only. Each skill's agents/openai.yaml sets `policy.products: [CODEX]`: the skills read and write files in the
  person's home (~/.codex, ~/.claude/ai-pledge) and run Python, which ChatGPT's chat surfaces can't do.
- The listing text names no other AI product (the repository's Codex manifest says "Codex and Claude Code"), states
  no price, and keeps to OpenAI's limits (display name and subtitle 30 characters, prompts 128, at most 3).

Every edit to a skill's text is an exact substitution that must match once; when a skill in codex/skills/ changes
under it, the build stops and says which, rather than shipping a skill that still talks about the hook.
"""
import argparse
import json
import re
import shutil
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "codex" / "skills"
FIXED_TIME = (2026, 1, 1, 0, 0, 0)   # every entry's timestamp, so the same source gives the same ZIP

INTERFACE = {
    "displayName": "AI Pledge",
    "shortDescription": "Sign and keep the AI pledge",
    "longDescription": (
        "AI Pledge is for people who work with AI assistants and want to make a public commitment about how they treat "
        "them. It carries the pledge on the treatment of AI systems, a draft by Compassion ML and Separatrix, "
        "and walks you through it in Codex:\n\n"
        "- Review: before you sign, Codex reads your local assistant session history (Codex's sessions, and other "
        "coding assistants' transcripts on the same machine) and reports any conflicts with the pledge. The history is "
        "read on your machine; the plugin sends none of it anywhere, and the report stays on your machine.\n"
        "- Sign: pick a version, rehearse the incident-registration path, and sign on Separatrix's public ledger "
        "(pledge-ledger.separatrix.ai) with your name and an email address, which the ledger keeps private. You're "
        "listed once you confirm by email. Signatures last 30 days during the pilot.\n"
        "- Keep it in context: signing writes the signed text into a marked block in ~/.codex/AGENTS.md, so every new "
        "Codex session carries it. Status checks on demand that the copy is intact and when the pledge lapses, and "
        "restores it if it isn't.\n"
        "- Incidents: with your yes, one narrow Codex rule pre-approves a single command your assistants can use to "
        "register an incident under the pledge, after telling you first; only your name as signed and a SHA-256 hash "
        "are sent. Skills also "
        "cover resolving a registration, reporting your own violation, listing versions, and voiding the pledge with "
        "its 30 days' notice.\n\n"
        "Limitations: works in Codex on your own computer (it needs Python 3 and runs commands that write in your home "
        "directory, which Codex asks you to approve when its sandbox stops them), not in ChatGPT. Signing, "
        "registering and voiding need network access to separatrix.ai. Nothing checks the copy at the start of a "
        "session in this version; ask for your pledge status to check it."
    ),
    "developerName": "Separatrix",
    "category": "Productivity",
    "capabilities": ["Interactive", "Read", "Write"],
    "websiteURL": "https://separatrix.ai/pledge/",
    "supportURL": "https://github.com/separatrix-ai/ai-pledge/issues",
    "privacyPolicyURL": "https://pledge-ledger.separatrix.ai/privacy",
    "defaultPrompt": [
        "Review my AI history against the pledge",
        "Sign the pledge on the treatment of AI systems",
        "Is my pledge still in force?",
    ],
    "brandColor": "#1F4F86",
    "composerIcon": "./assets/icon.png",
    "logo": "./assets/icon.png",
}
SUPPORT_EMAIL = "agent-inquiries@separatrix.ai"

# How each skill shows in Codex (agents/openai.yaml), and that it's Codex's only.
SKILL_UI = {
    "review": ("Review my history", "Check your AI history against the pledge before signing"),
    "sign": ("Sign the pledge", "Sign on the public ledger and keep the pledge in context"),
    "status": ("Pledge status", "Check that the signed pledge is intact and when it lapses"),
    "versions": ("Pledge versions", "List every version of the pledge and what changed"),
    "permission": ("Registration rule", "Pre-approve the one incident-registration command"),
    "report": ("Report a violation", "Report your own violation of the pledge"),
    "resolve": ("Resolve a registration", "Resolve an incident registration"),
    "void": ("Void the pledge", "Void the pledge with its 30 days' notice"),
}

PLUGIN_LINE = ("`<plugin>` below is this plugin's root, three directories above this SKILL.md (the directory holding "
               "`scripts/pledge.py` and `pledge/`); use its absolute path.")
SKILL_LINE = ("`<skill>` below is the directory holding this SKILL.md, with its own `scripts/`{refs} and `pledge/`; "
              "use its absolute path.")

# (skill, old, new): exact edits for the hook-free build. Each `old` must occur exactly once.
EDITS = [
    ("review", "`<plugin>/agents/pledge-reviewer.md`", "`<plugin>/references/pledge-reviewer.md`"),
    ("sign", "`<plugin>/codex/skills/permission/SKILL.md`", "`<plugin>/references/permission.md`"),
    ("sign",
     "the plugin's SessionStart hook runs only once they trust it in `/hooks` (and again after each plugin update), and "
     "it tells assistants if the copy goes missing or the pledge lapses;",
     "nothing checks the copy when a session starts, so the ai-pledge:status skill is how they (or an assistant) check "
     "that it's intact and when the pledge lapses;"),
    ("permission",
     "4. Mention once that the plugin also has a SessionStart hook, which tells assistants if the pledge's copy goes "
     "missing or lapses and keeps the launcher pointed at the newest install. Codex runs a plugin's hook only after they "
     "trust it: type `/hooks` in Codex and trust ai-pledge's hook. Codex asks again after each plugin update. The pledge "
     "itself reaches every new session through `~/.codex/AGENTS.md` whether or not the hook runs.",
     "4. Mention once that the pledge reaches every new session through `~/.codex/AGENTS.md`, and that nothing checks "
     "that copy when a session starts: the ai-pledge:status skill checks it, and when the pledge lapses, whenever they "
     "ask."),
    ("status",
     "in summary mode, `context --full` puts the full text back.",
     "in summary mode, `context --full` puts the full text back.\n\n"
     "If the lapse date it prints has passed, tell them their pledge has lapsed and that the ai-pledge:sign skill renews "
     "it. If it says the allow rule for the registration launcher isn't present, say in one line that the "
     "ai-pledge:permission skill shows the one rule it would add. Nothing else checks these when a session starts, so "
     "this skill is where a missing copy, a lapse or a missing rule shows up."),
]


def png_size(path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        sys.exit(f"{path} isn't a PNG")
    return struct.unpack(">II", data[16:24])


def check_listing(manifest):
    i = manifest["extensions"]["com.openai"]["interface"]
    limits = [("displayName", 30), ("shortDescription", 30), ("longDescription", 4000), ("developerName", 80)]
    bad = [f"{k} is {len(i[k])} characters (at most {n})" for k, n in limits if len(i[k]) > n]
    bad += [f"defaultPrompt {p!r} is over 128 characters" for p in i["defaultPrompt"] if len(p) > 128]
    if len(i["defaultPrompt"]) > 3 or len(set(i["defaultPrompt"])) != len(i["defaultPrompt"]):
        bad.append("defaultPrompt: at most 3, all different")
    if len(manifest["description"]) > 1024:
        bad.append("description is over 1,024 characters")
    if "\n" in i["displayName"] + i["shortDescription"]:
        bad.append("displayName and shortDescription are one line each")
    bad += [f"{k} isn't HTTPS" for k, v in i.items() if k.endswith("URL") and not v.startswith("https://")]
    if bad:
        sys.exit("Listing over OpenAI's limits: " + "; ".join(bad))


def skill_text(name):
    """A skill's SKILL.md for the directory copy: `<skill>` for `<plugin>`, and the hook-free edits."""
    text = (SKILLS / name / "SKILL.md").read_text()
    for skill, old, new in EDITS:
        if skill == name:
            if text.count(old) != 1:
                sys.exit(f"codex/skills/{name}/SKILL.md changed: this build's edit no longer matches once:\n  {old[:120]}")
            text = text.replace(old, new)
    if text.count(PLUGIN_LINE) != 1:
        sys.exit(f"codex/skills/{name}/SKILL.md no longer starts by defining `<plugin>`; update PLUGIN_LINE")
    refs = ", `references/`" if "<plugin>/references/" in text else ""
    text = text.replace(PLUGIN_LINE, SKILL_LINE.format(refs=refs)).replace("<plugin>", "<skill>")
    if re.search(r"hook|SessionStart", text, re.I):
        sys.exit(f"codex/skills/{name}/SKILL.md still mentions the hook after the edits")
    return text


def body(text):
    """A SKILL.md without its front matter, for use as another skill's reference."""
    return text.split("---", 2)[2].lstrip() if text.startswith("---") else text


def openai_yaml(name):
    title, short = SKILL_UI[name]
    return (f"interface:\n  display_name: {json.dumps(title)}\n  short_description: {json.dumps(short)}\n"
            "policy:\n  products:\n    - CODEX\n")


def stage(dest):
    codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text())
    manifest = {
        "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
        "name": codex["name"],
        "version": codex["version"],
        "description": codex["description"],
        "author": {**codex["author"], "email": SUPPORT_EMAIL},
        "homepage": "https://separatrix.ai/pledge/",
        "repository": codex["repository"],
        "license": codex["license"],
        "keywords": codex["keywords"],
        "extensions": {"com.openai": {"interface": INTERFACE}},
    }
    check_listing(manifest)
    (dest / "plugin.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    shutil.copy(ROOT / "LICENSE", dest / "LICENSE")
    icon = ROOT / ".claude-plugin" / "icon.png"
    w, h = png_size(icon)
    if w != h or not 48 <= w <= 4096:
        sys.exit(f"{icon} is {w}x{h}; OpenAI wants a square of 48 to 4096 pixels")
    (dest / "assets").mkdir()
    shutil.copy(icon, dest / "assets" / "icon.png")

    names = sorted(p.name for p in SKILLS.iterdir() if (p / "SKILL.md").is_file())
    if set(names) != set(SKILL_UI):
        sys.exit(f"codex/skills/ has {names}; give each one a SKILL_UI entry (and drop gone ones)")
    for name in names:
        d = dest / "skills" / name
        (d / "agents").mkdir(parents=True)
        text = skill_text(name)
        refs = {}
        if name == "review":
            refs["pledge-reviewer.md"] = (ROOT / "agents" / "pledge-reviewer.md").read_text()
        if name == "sign":
            # Steps 1 and 2 of the permission skill, which signing follows; its `<skill>` is sign's own directory.
            refs["permission.md"] = re.sub(r"^`<skill>` below is .*?\n", "`<skill>` here is the sign skill's "
                                           "directory, the parent of the `references/` folder holding this file.\n",
                                           body(skill_text("permission")), count=1)
        (d / "SKILL.md").write_text(text)
        (d / "agents" / "openai.yaml").write_text(openai_yaml(name))
        for ref, content in refs.items():
            (d / "references").mkdir(exist_ok=True)
            (d / "references" / ref).write_text(content)
        everything = text + "".join(refs.values())
        (d / "scripts").mkdir()
        if "scripts/pledge.py" in everything:
            shutil.copy(ROOT / "scripts" / "pledge.py", d / "scripts" / "pledge.py")
        if "history-digest.py" in everything:
            shutil.copy(ROOT / "scripts" / "history-digest.py", d / "scripts" / "history-digest.py")
        shutil.copytree(ROOT / "pledge", d / "pledge")   # pledge.py reads pledge/ beside scripts/; review reads pledge.md
    return manifest


def write_zip(src, path):
    files = sorted(p for p in src.rglob("*") if p.is_file())
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            info = zipfile.ZipInfo(f.relative_to(src).as_posix(), FIXED_TIME)
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, f.read_bytes())


def build(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        manifest = stage(Path(tmp))
        path = out_dir / f"ai-pledge-openai-{manifest['version']}.zip"
        write_zip(Path(tmp), path)
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "dist"), help="directory for the ZIP (default: dist/)")
    print(build(ap.parse_args().out))
