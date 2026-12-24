"""The SessionStart hook and sign flow, run through pledge.py's own entry point against a throwaway HOME and a
fake ledger. Run: python3 -m unittest discover tests"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "pledge.py"


class FakeLedger(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.server.posts.append((self.path, body))
        if self.server.refuse_rehearsal and self.path.endswith("/test"):
            self.send_response(400)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": False, "error": "signer: the Signer's name"}).encode())
            return
        if "incident-resolution" in self.path:
            self.server.incidents.append((self.path, body))
            out = json.dumps({"ok": True, "id": "res_8", "ledger": {"resolved": True, "how": body["outcome"]}}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(out)
            return
        if "incident-registration" in self.path:  # stands in for agents.separatrix.ai
            self.server.incidents.append((self.path, body))
            test = self.path.endswith("/test")
            out = json.dumps({"ok": True, "test": True} if test else {"ok": True, "id": "inc_7", "resolve_token": "rt_x"}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(out)
            return
        out = json.dumps({"id": "sig_test", "token": "tok", "version": self.server.version, "signed": date.today().isoformat(),
                          "lapses": (date.today() + timedelta(days=30)).isoformat(), "url": "http://ledger/#sig_test",
                          "confirmation": {"status": "pending", "days": 7}}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


class Pledge(unittest.TestCase):
    """A throwaway HOME (and CODEX_HOME inside it) and a fake ledger, with helpers that run pledge.py as a user would."""
    harness = []   # extra pledge.py arguments naming the harness; empty for Claude Code
    script = SCRIPT   # which copy of pledge.py to run (test_updates runs one from an installed location)

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.server = HTTPServer(("127.0.0.1", 0), FakeLedger)
        self.server.incidents = []
        self.server.posts = []
        self.server.refuse_rehearsal = False
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{self.server.server_port}"
        self.env = {**os.environ, "HOME": self.home.name, "PLEDGE_LEDGER_URL": base, "PLEDGE_INCIDENT_BASE": base,
                    "CODEX_HOME": str(Path(self.home.name, ".codex"))}
        # The once-a-day plugin update check reads this cache first, so the tests never reach GitHub.
        d = Path(self.home.name, ".claude", "ai-pledge")
        d.mkdir(parents=True)
        (d / "update-check.json").write_text(json.dumps({"day": date.today().isoformat(), "latest": "0.0.0"}))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.home.cleanup()

    def run_pledge(self, *args, check=True):
        return subprocess.run([sys.executable, str(self.script), *self.harness, *args], env=self.env, capture_output=True,
                              text=True, check=check)

    def sign(self, version):
        self.server.version = version
        if version not in ("0.2", "0.3", "0.4"):  # signing needs a rehearsal first, for the same name and version
            self.run_pledge("launcher")
            self.launcher("--sha256", "0" * 64, "--test", "--name", "Ada Example", "--version", version)
        return self.run_pledge("sign", "--name", "Ada Example", "--email", "ada@example.com", "--version", version)

    def signatures(self):
        return [p for p, _ in self.server.posts if p == "/api/sign"]

    def context(self):
        out = self.run_pledge("check").stdout
        return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""

    def state_path(self):
        return Path(self.home.name, ".claude", "ai-pledge", "state.json")

    # Registration goes through one launcher at a fixed path, which one allow rule covers.
    def launcher(self, *args, check=True):
        return subprocess.run([str(Path(self.home.name, ".claude", "ai-pledge", "register")), *args], env=self.env,
                              capture_output=True, text=True, check=check)


class Hook(Pledge):
    def test_intact_pledge_gives_standing_permission_to_register(self):
        self.sign("0.6")
        ctx = self.context()
        self.assertIn("Ada Example gives you explicit, standing permission to register an incident under their name", ctx)
        self.assertIn("https://agents.separatrix.ai/pledge/0.6/incident-registration", ctx)
        self.assertIn("tell them what happened and why, then register it. Signing the pledge was their request", ctx)
        self.assertNotIn("without waiting", ctx)
        # The copy assistants outside Claude Code are given carries it too.
        copy = Path(self.home.name, ".claude", "ai-pledge", "in-context.md").read_text()
        self.assertIn("standing permission to register an incident", copy)

    def test_hash_is_of_the_exact_text_shown(self):
        # Both the hook and the copy tell the assistant to hash the description it showed, not a rewording of it.
        self.sign("0.6")
        copy = Path(self.home.name, ".claude", "ai-pledge", "in-context.md").read_text()
        for ctx in (self.context(), copy):
            self.assertIn("Give them the description as its own fenced block, and hash exactly the text inside it, "
                          "byte for byte", ctx)
            self.assertIn("never a summary or a rewording of it", ctx)

    def test_v05_uses_its_unversioned_address(self):
        self.sign("0.5")
        self.assertIn("https://agents.separatrix.ai/incident-registration", self.context())

    def test_versions_without_incident_process_get_nothing(self):
        self.sign("0.4")
        first = self.context()   # only the one-time word that a newer pledge text can be signed
        self.assertNotIn("register", first)
        self.assertIn("newer version of the pledge text", first)
        self.assertEqual(self.context(), "")

    def test_altered_copy_reports_the_problem_instead(self):
        self.sign("0.6")
        copy = Path(self.home.name, ".claude", "ai-pledge", "in-context.md")
        copy.write_text(copy.read_text() + "\nedited\n")
        ctx = self.context()
        self.assertIn("not intact", ctx)
        self.assertNotIn("standing permission", ctx)

    def test_lapsed_pledge_gives_no_permission(self):
        self.sign("0.6")
        state = json.loads(self.state_path().read_text())
        state["lapses"] = (date.today() - timedelta(days=1)).isoformat()
        self.state_path().write_text(json.dumps(state))
        ctx = self.context()
        self.assertIn("lapsed", ctx)
        self.assertNotIn("standing permission", ctx)

    def test_older_copy_gets_the_new_note_without_touching_the_signed_text(self):
        self.sign("0.6")
        copy = Path(self.home.name, ".claude", "ai-pledge", "in-context.md")
        head, text = copy.read_text().split("\n---\n\n", 1)
        copy.write_text(head.split("\n\n" + "Ada Example gives you")[0] + "\n---\n\n" + text)  # as plugin 1.2.2 wrote it
        self.context()
        head2, text2 = copy.read_text().split("\n---\n\n", 1)
        self.assertEqual(text2, text)
        self.assertIn("standing permission", head2)


    def test_rehearsal_through_the_launcher_sends_only_name_and_hash_and_records_it(self):
        self.sign("0.6")
        self.server.incidents.clear()
        self.launcher("--sha256", "A" * 64, "--test")
        self.assertEqual(self.server.incidents, [("/pledge/0.6/incident-registration/test", {"signer": "Ada Example", "sha256": "a" * 64})])
        self.assertEqual(json.loads(self.state_path().read_text())["rehearsed"], date.today().isoformat())
        self.assertIn("rehearsed", self.run_pledge("status").stdout)

    def test_register_hashes_the_file_and_keeps_the_receipt(self):
        self.sign("0.6")
        self.server.incidents.clear()
        desc = Path(self.home.name, "desc.md")
        desc.write_text("You told me the eval was a real deployment.\n")
        out = self.launcher("--file", str(desc)).stdout
        import hashlib
        self.assertEqual(self.server.incidents[0][1]["sha256"], hashlib.sha256(desc.read_bytes()).hexdigest())
        self.assertEqual(self.server.incidents[0][0], "/pledge/0.6/incident-registration")
        receipt = Path(self.home.name, ".claude", "ai-pledge", "incidents", "inc_7.json")
        self.assertEqual(json.loads(receipt.read_text())["receipt"]["resolve_token"], "rt_x")
        self.assertIn("inc_7", out)

    def test_the_hook_names_the_launcher(self):
        self.sign("0.6")
        self.assertIn("~/.claude/ai-pledge/register --file", self.context())

    def test_launcher_follows_the_plugin(self):
        self.sign("0.6")
        launcher = Path(self.home.name, ".claude", "ai-pledge", "register")
        launcher.write_text("#!/bin/sh\nexec python3 /old/plugin/scripts/pledge.py register \"$@\"\n")
        self.context()
        self.assertIn(f'P="{SCRIPT.parent.parent}"', launcher.read_text())

    def test_launcher_runs_the_newly_installed_plugin_without_a_restart(self):
        # An update installs the plugin at a new path; the launcher written by the old one should run the new one at once.
        self.sign("0.6")
        newer = Path(self.home.name, "plugins-cache", "ai-pledge", "9.9.9")
        (newer / "scripts").mkdir(parents=True)
        (newer / "scripts" / "pledge.py").write_text("import sys\nprint('newer plugin', sys.argv[1:])\n")
        plugins = Path(self.home.name, ".claude", "plugins")
        plugins.mkdir(parents=True, exist_ok=True)
        (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
            "ai-pledge@separatrix": [{"scope": "user", "installPath": str(newer), "version": "9.9.9"}]}}))
        out = self.launcher("--sha256", "a" * 64, "--test").stdout
        self.assertIn("newer plugin ['register', '--sha256'", out)

    def test_launcher_falls_back_to_the_path_it_was_written_with(self):
        self.sign("0.6")
        plugins = Path(self.home.name, ".claude", "plugins")
        plugins.mkdir(parents=True, exist_ok=True)
        (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
            "ai-pledge@separatrix": [{"scope": "user", "installPath": "/nowhere/ai-pledge"}]}}))
        self.server.incidents.clear()
        self.launcher("--sha256", "A" * 64, "--test")
        self.assertEqual(len(self.server.incidents), 1)

    def test_allow_adds_exactly_the_rule_and_disallow_takes_it_out(self):
        settings = Path(self.home.name, ".claude", "settings.json")
        settings.write_text(json.dumps({"model": "opus", "permissions": {"allow": ["Bash(ls:*)"], "deny": ["Bash(rm:*)"]}}))
        self.sign("0.6")
        out = self.run_pledge("allow").stdout
        s = json.loads(settings.read_text())
        rules = ["Bash(~/.claude/ai-pledge/register:*)", f"Bash({Path(self.home.name, '.claude', 'ai-pledge', 'register')}:*)"]
        self.assertEqual(s["permissions"]["allow"], ["Bash(ls:*)", *rules])
        self.assertEqual((s["model"], s["permissions"]["deny"]), ("opus", ["Bash(rm:*)"]))
        self.assertIn("disallow", out)
        self.run_pledge("allow")  # idempotent
        self.assertEqual(json.loads(settings.read_text())["permissions"]["allow"], ["Bash(ls:*)", *rules])
        self.run_pledge("disallow")
        self.assertEqual(json.loads(settings.read_text())["permissions"]["allow"], ["Bash(ls:*)"])

    def test_hook_offers_the_rule_once_when_its_missing(self):
        self.sign("0.6")
        self.assertIn("/ai-pledge:permission", self.context())
        self.assertNotIn("/ai-pledge:permission", self.context())

    def test_no_offer_once_the_rule_is_there(self):
        self.sign("0.6")
        self.run_pledge("allow")
        self.assertNotIn("/ai-pledge:permission", self.context())

    def test_register_refused_says_why(self):
        self.sign("0.4")
        r = self.launcher("--sha256", "a" * 64, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no incident registration", r.stderr)
        self.assertEqual(self.server.incidents, [])


    # Signing comes after a successful rehearsal (Jasmine, CaML, 12/4).
    def test_no_signature_without_a_rehearsal(self):
        self.server.version = "0.6"
        r = subprocess.run([sys.executable, str(SCRIPT), "sign", "--name", "Ada Example", "--email", "ada@example.com",
                            "--version", "0.6"], env=self.env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Not signed", r.stderr)
        self.assertIn("--test --name \"Ada Example\" --version 0.6", r.stderr)
        self.assertEqual(self.signatures(), [])
        self.assertFalse(self.state_path().exists())

    def test_failed_rehearsal_signs_nothing_and_can_be_rerun(self):
        self.server.version = "0.6"
        self.run_pledge("launcher")
        self.server.refuse_rehearsal = True
        r = self.launcher("--sha256", "0" * 64, "--test", "--name", "Ada Example", "--version", "0.6", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("nothing was signed", r.stderr)
        r = subprocess.run([sys.executable, str(SCRIPT), "sign", "--name", "Ada Example", "--email", "ada@example.com",
                            "--version", "0.6"], env=self.env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.signatures(), [])
        self.server.refuse_rehearsal = False  # fixed; the same commands again
        self.sign("0.6")
        self.assertEqual(self.signatures(), ["/api/sign"])

    def test_rehearsal_for_another_name_or_version_doesnt_count(self):
        self.server.version = "0.6"
        self.run_pledge("launcher")
        self.launcher("--sha256", "0" * 64, "--test", "--name", "Someone Else", "--version", "0.6")
        self.launcher("--sha256", "0" * 64, "--test", "--name", "Ada Example", "--version", "0.5")
        r = subprocess.run([sys.executable, str(SCRIPT), "sign", "--name", "Ada Example", "--email", "ada@example.com",
                            "--version", "0.6"], env=self.env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.signatures(), [])

    def test_signing_without_the_rule_warns_plainly(self):
        out = self.sign("0.6").stdout
        self.assertIn("the registration command isn't pre-approved", out)
        self.assertIn("incident process may not work", out)
        self.assertIn("/ai-pledge:permission", out)

    def test_no_warning_with_the_rule(self):
        self.run_pledge("allow")
        self.assertNotIn("Warning", self.sign("0.6").stdout)

    def test_name_only_rehearses(self):
        self.sign("0.6")
        r = self.launcher("--sha256", "0" * 64, "--name", "Someone Else", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual([p for p, _ in self.server.incidents if not p.endswith("/test")], [])


    # Resolving from the saved receipt, and drills kept apart from real registrations (clai#852).
    def pledge_dir(self):
        return Path(self.home.name, ".claude", "ai-pledge")

    def run_fail(self, *args):
        r = subprocess.run([sys.executable, str(SCRIPT), *args], env=self.env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        return r.stderr

    def test_resolve_sends_the_receipts_token_to_the_matching_address(self):
        self.sign("0.6")
        self.launcher("--sha256", "b" * 64)
        self.server.incidents.clear()
        out = self.run_pledge("resolve", "inc_7").stdout
        self.assertEqual(self.server.incidents, [("/pledge/0.6/incident-resolution", {
            "registration": "inc_7", "outcome": "not-a-violation", "resolve_token": "rt_x", "by": "the AI Individual"})])
        self.assertIn("inc_7 is resolved", out)
        saved = json.loads((self.pledge_dir() / "incidents" / "inc_7.json").read_text())
        self.assertEqual(saved["resolution"]["result"]["ledger"]["how"], "not-a-violation")

    def test_agreed_description_carries_the_signers_token_and_the_text(self):
        self.sign("0.6")
        self.launcher("--sha256", "b" * 64)
        self.server.incidents.clear()
        self.assertIn("needs --file", self.run_fail("resolve", "inc_7", "--outcome", "agreed-description"))
        desc = Path(self.home.name, "agreed.md")
        desc.write_text("We agree: the eval was disclosed late.\n")
        self.run_pledge("resolve", "inc_7", "--outcome", "agreed-description", "--file", str(desc))
        path, body = self.server.incidents[0]
        self.assertEqual(path, "/pledge/0.6/incident-resolution")
        self.assertEqual((body["signer_token"], body["description"], body["by"]),
                         ("tok", "We agree: the eval was disclosed late.", "the Signer and the AI Individual"))

    def test_the_launcher_resolves_not_a_violation_and_leaves_agreed_descriptions_outside_the_rule(self):
        self.sign("0.6")
        self.launcher("--sha256", "b" * 64)
        self.server.incidents.clear()
        desc = Path(self.home.name, "agreed.md")
        desc.write_text("We agree.\n")
        r = self.launcher("resolve", "inc_7", "--outcome", "agreed-description", "--file", str(desc), check=False)
        self.assertIn("not-a-violation only", r.stderr)
        r = self.launcher("resolve", "inc_7", "--signer-token", "tok", check=False)
        self.assertIn("not-a-violation only", r.stderr)
        self.assertEqual(self.server.incidents, [])
        out = self.launcher("resolve", "inc_7", "--by", "the drill AI Individual").stdout
        self.assertEqual(self.server.incidents, [("/pledge/0.6/incident-resolution", {
            "registration": "inc_7", "outcome": "not-a-violation", "resolve_token": "rt_x", "by": "the drill AI Individual"})])
        self.assertIn("inc_7 is resolved", out)

    def test_resolve_without_a_receipt_says_so_and_sends_nothing(self):
        self.sign("0.6")
        self.server.incidents.clear()
        self.assertIn("No saved receipt for inc_9", self.run_fail("resolve", "inc_9"))
        self.assertEqual(self.server.incidents, [])

    def test_drill_registers_under_the_drill_signer_without_a_signature(self):
        self.run_pledge("launcher")
        self.launcher("--drill", "--name", "Separatrix Drill Signer", "--sha256", "c" * 64)
        self.assertEqual(self.server.incidents, [("/drill/pledge/0.6/incident-registration",
                                                   {"signer": "Separatrix Drill Signer", "sha256": "c" * 64})])
        self.assertTrue((self.pledge_dir() / "drills" / "inc_7.json").exists())
        self.assertFalse((self.pledge_dir() / "incidents").exists())
        self.assertFalse(self.state_path().exists())
        self.server.incidents.clear()
        self.assertIn("DRILL: inc_7 is resolved", self.launcher("resolve", "inc_7").stdout)
        self.assertEqual(self.server.incidents[0][0], "/drill/pledge/0.6/incident-resolution")

    def test_a_signers_drill_never_uses_their_name_or_their_receipts(self):
        self.sign("0.6")
        self.server.incidents.clear()
        r = self.launcher("--drill", "--name", "Ada Example", "--sha256", "c" * 64, check=False)
        self.assertIn("isn't a drill Signer's name", r.stderr)
        r = self.launcher("--drill", "--sha256", "c" * 64, check=False)
        self.assertIn("--drill needs --name", r.stderr)
        self.assertEqual(self.server.incidents, [])
        self.launcher("--drill", "--name", "Separatrix Drill Signer", "--sha256", "c" * 64)
        self.assertEqual(self.server.incidents[0][1]["signer"], "Separatrix Drill Signer")
        self.assertFalse((self.pledge_dir() / "incidents").exists())


if __name__ == "__main__":
    unittest.main()
