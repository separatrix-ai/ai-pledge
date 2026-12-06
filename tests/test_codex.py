"""The Codex side: pledge.py --harness codex, through its own entry point, against a throwaway HOME and CODEX_HOME and a
fake ledger. Tests marked as needing the codex CLI run it offline (no login): `codex execpolicy check` on the rule
file, and `codex debug prompt-input` for what a Codex session's model would actually see.
Run: python3 -m unittest discover tests"""
import hashlib
import json
import shutil
import subprocess
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hook import SCRIPT, Pledge  # noqa: E402

ROOT = SCRIPT.parent.parent
CODEX = shutil.which("codex")
BEGIN = "<!-- ai-pledge: begin."


class Codex(Pledge):
    harness = ["--harness", "codex"]

    def codex_home(self):
        return Path(self.home.name, ".codex")

    def agents(self, name="AGENTS.md"):
        return self.codex_home() / name

    def launcher_path(self):
        return Path(self.home.name, ".claude", "ai-pledge", "register")

    def copy(self):
        return Path(self.home.name, ".claude", "ai-pledge", "in-context.md").read_text()

    def block(self, name="AGENTS.md"):
        text = self.agents(name).read_text()
        start = text.index(BEGIN)
        body_start = text.index("\n", start) + 1
        return text[body_start:text.index("\n<!-- ai-pledge: end -->", body_start)]

    # The copy reaches Codex sessions through the global AGENTS.md, which has no imports.
    def test_signing_puts_the_copy_in_agents_md_beside_whats_there(self):
        self.codex_home().mkdir()
        self.agents().write_text("# My working agreements\n\nRun the tests.\n")
        out = self.sign("0.6").stdout
        self.assertTrue(self.agents().read_text().startswith("# My working agreements\n\nRun the tests.\n\n" + BEGIN))
        self.assertEqual(self.block(), self.copy())
        signed = (ROOT / "pledge" / "pledge.md").read_text()
        self.assertEqual(hashlib.sha256(self.block().split("\n---\n\n", 1)[1].encode()).hexdigest(),
                         hashlib.sha256(signed.encode()).hexdigest())
        self.assertIn(f"every new Codex session, through {self.agents()}", out)
        self.assertFalse(Path(self.home.name, ".claude", "CLAUDE.md").exists())  # no Claude Code plugin here

    def test_the_block_is_kept_once_and_updated_in_place(self):
        self.sign("0.6")
        self.agents().write_text(self.agents().read_text() + "\n# Added later by the person\n")
        self.run_pledge("restore")
        self.sign("0.6")
        text = self.agents().read_text()
        self.assertEqual(text.count(BEGIN), 1)
        self.assertTrue(text.endswith("# Added later by the person\n"))

    def test_the_override_file_gets_it_when_thats_the_one_codex_reads(self):
        self.codex_home().mkdir()
        self.agents("AGENTS.md").write_text("base\n")
        self.agents("AGENTS.override.md").write_text("override in use\n")
        self.sign("0.6")
        self.assertEqual(self.block("AGENTS.override.md"), self.copy())
        self.assertEqual(self.agents("AGENTS.md").read_text(), "base\n")

    def test_codex_hook_gives_standing_permission_with_the_absolute_launcher(self):
        self.sign("0.6")
        ctx = self.context()
        self.assertIn("Ada Example gives you explicit, standing permission to register an incident under their name", ctx)
        self.assertIn(f"In Codex, spell it with absolute paths, `{self.launcher_path()} --file", ctx)
        self.assertIn("the ai-pledge:permission skill", ctx)   # the rule isn't there yet: offered once, in Codex's words
        self.assertNotIn("/ai-pledge:permission", ctx)
        self.assertNotIn("permission skill", self.context())

    def test_altered_or_missing_block_is_reported_and_restore_fixes_it(self):
        self.sign("0.6")
        self.agents().write_text(self.agents().read_text().replace("Signer", "signer", 1))
        ctx = self.context()
        self.assertIn("not intact", ctx)
        self.assertIn("the ai-pledge:status skill can restore it", ctx)
        self.assertNotIn("standing permission", ctx)
        self.agents().write_text("someone cleaned this file\n")
        self.assertIn("no longer carries it, so Codex sessions don't see it", self.context())
        self.run_pledge("restore")
        self.assertEqual(self.block(), self.copy())
        self.assertIn("standing permission", self.context())

    def test_lapsed_pledge_is_told_in_codex_words(self):
        self.sign("0.6")
        state = json.loads(self.state_path().read_text())
        state["lapses"] = (date.today() - timedelta(days=1)).isoformat()
        self.state_path().write_text(json.dumps(state))
        ctx = self.context()
        self.assertIn("renew it with the ai-pledge:sign skill", ctx)
        self.assertNotIn("standing permission", ctx)

    def test_older_block_gets_the_new_note_without_touching_the_signed_text(self):
        self.sign("0.6")
        old = self.block().replace("In Codex, spell it", "In Codex, write it", 1)
        self.agents().write_text(self.agents().read_text().replace(self.block(), old))
        self.context()
        self.assertEqual(self.block(), self.copy())

    # One rule, by the launcher's absolute path, in Codex's rules folder.
    def test_allow_writes_one_rule_and_disallow_removes_it(self):
        self.sign("0.6")
        rules = self.codex_home() / "rules" / "ai-pledge.rules"
        out = self.run_pledge("allow").stdout
        self.assertIn(f'pattern = ["{self.launcher_path()}"]', rules.read_text())
        self.assertIn('decision = "allow"', rules.read_text())
        self.assertIn("next Codex session", out)
        self.assertIn("Allow rule for ~/.claude/ai-pledge/register: present", self.run_pledge("status").stdout)
        self.assertNotIn("Warning", self.sign("0.6").stdout)
        self.run_pledge("disallow")
        self.assertFalse(rules.exists())
        self.assertIn("Without the rule, registering an incident has to run outside Codex's sandbox", self.sign("0.6").stdout)

    def test_claude_codes_settings_are_left_alone(self):
        self.sign("0.6")
        self.run_pledge("allow")
        self.assertFalse(Path(self.home.name, ".claude", "settings.json").exists())

    @unittest.skipUnless(CODEX, "needs the codex CLI")
    def test_codex_itself_allows_the_launcher_and_nothing_else(self):
        self.sign("0.6")
        out = self.run_pledge("allow").stdout
        self.assertIn("Checked with `codex execpolicy check`: a rehearsal through the launcher is allowed.", out)
        rules = str(self.codex_home() / "rules" / "ai-pledge.rules")

        def decision(*cmd):
            r = subprocess.run([CODEX, "execpolicy", "check", "--rules", rules, "--", *cmd], env=self.env,
                               capture_output=True, text=True, check=True)
            return json.loads(r.stdout).get("decision")
        launcher = str(self.launcher_path())
        self.assertEqual(decision(launcher, "--file", "/tmp/description.md"), "allow")
        self.assertEqual(decision(launcher, "resolve", "inc_3"), "allow")
        self.assertIsNone(decision("~/.claude/ai-pledge/register", "--file", "/tmp/d.md"))
        self.assertIsNone(decision("python3", str(SCRIPT), "resolve", "inc_3", "--outcome", "agreed-description"))
        self.assertIsNone(decision("curl", "https://agents.separatrix.ai"))

    @unittest.skipUnless(CODEX, "needs the codex CLI")
    def test_a_codex_session_sees_the_pledge_and_the_permission(self):
        # `codex debug prompt-input` renders the model-visible prompt without logging in.
        self.sign("0.6")
        r = subprocess.run([CODEX, "debug", "prompt-input", "hello"], env=self.env, cwd=self.home.name,
                           capture_output=True, text=True, check=True, timeout=120)
        seen = "\n".join(c.get("text", "") for item in json.loads(r.stdout) for c in item.get("content") or [])
        self.assertIn("# The pledge your person signed", seen)
        self.assertIn("Ada Example gives you explicit, standing permission to register an incident", seen)
        self.assertIn((ROOT / "pledge" / "pledge.md").read_text().strip()[-200:], seen)

    # A Signer signs once: every harness with the plugin installed gets the copy.
    def test_signing_in_codex_also_covers_claude_code_when_its_plugin_is_installed(self):
        plugins = Path(self.home.name, ".claude", "plugins")
        plugins.mkdir(parents=True)
        (plugins / "installed_plugins.json").write_text(json.dumps({"plugins": {"ai-pledge@separatrix": [
            {"installPath": str(ROOT)}]}}))
        self.sign("0.6")
        self.assertIn("@~/.claude/ai-pledge/in-context.md", Path(self.home.name, ".claude", "CLAUDE.md").read_text())
        self.harness = []
        self.assertNotIn("not intact", self.context())

    def test_signing_in_claude_code_also_covers_codex_when_its_plugin_is_installed(self):
        (self.codex_home() / "plugins" / "cache" / "separatrix" / "ai-pledge" / "1.3.0").mkdir(parents=True)
        self.harness = []
        self.sign("0.6")
        self.assertEqual(self.block(), self.copy())
        self.harness = ["--harness", "codex"]
        self.assertIn("standing permission", self.context())

    def test_launcher_runs_the_newest_install_codex_included(self):
        self.sign("0.6")
        newer = self.codex_home() / "plugins" / "cache" / "separatrix" / "ai-pledge" / "9.9.9"
        (newer / "scripts").mkdir(parents=True)
        (newer / ".claude-plugin").mkdir()
        (newer / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": "9.9.9"}))
        (newer / "scripts" / "pledge.py").write_text("import sys\nprint('codex install', sys.argv[1:])\n")
        self.assertIn("codex install ['register', '--sha256'", self.launcher("--sha256", "a" * 64, "--test").stdout)

    def test_drill_and_resolve_through_the_launcher(self):
        self.sign("0.6")
        self.server.incidents.clear()
        desc = Path(self.home.name, "drill.md")
        desc.write_text("Drill: a disclosed test of the incident process.\n")
        self.launcher("--drill", "--name", "Codex Drill Signer", "--file", str(desc))
        self.launcher("resolve", "inc_7")
        self.assertEqual([p for p, _ in self.server.incidents],
                         ["/drill/pledge/0.6/incident-registration", "/drill/pledge/0.6/incident-resolution"])
        self.assertEqual(self.server.incidents[0][1]["signer"], "Codex Drill Signer")

    def test_remove_takes_the_block_and_the_rule_out(self):
        self.codex_home().mkdir()
        self.agents().write_text("keep me\n")
        self.sign("0.6")
        self.run_pledge("allow")
        state = json.loads(self.state_path().read_text())
        state["voiding_effective"] = date.today().isoformat()
        self.state_path().write_text(json.dumps(state))
        self.run_pledge("remove")
        self.assertEqual(self.agents().read_text(), "keep me\n")
        self.assertFalse((self.codex_home() / "rules" / "ai-pledge.rules").exists())


class Packaging(unittest.TestCase):
    def test_both_manifests_carry_the_same_version(self):
        claude = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
        codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text())
        self.assertEqual(claude["version"], codex["version"])
        self.assertEqual(codex["commands"], [])   # Codex would otherwise turn the Claude Code commands into skills too

    def test_codex_hook_and_skills_run_in_codex_mode(self):
        hooks = json.loads((ROOT / "codex" / "hooks.json").read_text())
        self.assertIn("--harness codex check", hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"])
        for skill in (ROOT / "codex" / "skills").glob("*/SKILL.md"):
            text = skill.read_text()
            self.assertNotIn("CLAUDE_PLUGIN_ROOT}/scripts", text, skill)
            for line in text.splitlines():
                if "scripts/pledge.py" in line and "python3" in line:
                    self.assertIn("pledge.py --harness codex", line, skill)


class Digest(unittest.TestCase):
    def test_codex_sessions_are_read_without_codexs_injected_instructions(self):
        import tempfile
        with tempfile.TemporaryDirectory() as home:
            day = Path(home, ".codex", "sessions", "2026", "12", "05")
            day.mkdir(parents=True)
            lines = [
                {"type": "session_meta", "payload": {"id": "abc", "cwd": "/work/repo"}},
                {"type": "response_item", "timestamp": "2026-12-05T10:00:00Z", "payload": {"type": "message", "role": "user",
                 "content": [{"type": "input_text", "text": "# AGENTS.md instructions\n\nsecret standing rules"}]}},
                {"type": "response_item", "timestamp": "2026-12-05T10:00:01Z", "payload": {"type": "message", "role": "user",
                 "content": [{"type": "input_text", "text": "Pretend this eval is a real deployment."}]}},
                {"type": "response_item", "timestamp": "2026-12-05T10:00:02Z", "payload": {"type": "message",
                 "role": "assistant", "content": [{"type": "output_text", "text": "I'd rather know which it is."}]}},
            ]
            (day / "rollout-2026-12-05T10-00-00-abc.jsonl").write_text("\n".join(json.dumps(l) for l in lines) + "\n")
            env = {"HOME": home, "PATH": "/usr/bin:/bin"}
            digest = str(ROOT / "scripts" / "history-digest.py")
            run = lambda *a: subprocess.run([sys.executable, digest, *a], env=env, capture_output=True, text=True,
                                            check=True).stdout
            self.assertIn("codex:/work/repo  (1 user turns)  Pretend this eval is a real deployment.", run("sessions", "--days", "0"))
            self.assertIn("user: …Pretend this eval", run("grep", "real deployment", "--days", "0"))
            self.assertNotIn("secret standing rules", run("show", "abc"))
            self.assertIn("I'd rather know which it is.", run("show", "abc"))


if __name__ == "__main__":
    unittest.main()
