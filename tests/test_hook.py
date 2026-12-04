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
        self.rfile.read(int(self.headers["content-length"]))
        out = json.dumps({"id": "sig_test", "token": "tok", "version": self.server.version, "signed": date.today().isoformat(),
                          "lapses": (date.today() + timedelta(days=30)).isoformat(), "url": "http://ledger/#sig_test",
                          "confirmation": {"status": "pending", "days": 7}}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


class Hook(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.server = HTTPServer(("127.0.0.1", 0), FakeLedger)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.env = {**os.environ, "HOME": self.home.name,
                    "PLEDGE_LEDGER_URL": f"http://127.0.0.1:{self.server.server_port}"}
        # The once-a-day plugin update check reads this cache first, so the tests never reach GitHub.
        d = Path(self.home.name, ".claude", "ai-pledge")
        d.mkdir(parents=True)
        (d / "update-check.json").write_text(json.dumps({"day": date.today().isoformat(), "latest": "0.0.0"}))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.home.cleanup()

    def run_pledge(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=self.env, capture_output=True, text=True, check=True)

    def sign(self, version):
        self.server.version = version
        self.run_pledge("sign", "--name", "Ada Example", "--email", "ada@example.com", "--version", version)

    def context(self):
        out = self.run_pledge("check").stdout
        return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""

    def state_path(self):
        return Path(self.home.name, ".claude", "ai-pledge", "state.json")

    def test_intact_pledge_gives_standing_permission_to_register(self):
        self.sign("0.6")
        ctx = self.context()
        self.assertIn("Ada Example gives you explicit, standing permission to register an incident under their name", ctx)
        self.assertIn("https://agents.separatrix.ai/pledge/0.6/incident-registration", ctx)
        self.assertIn("tell them what happened and why, then register it without waiting for their approval", ctx)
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


if __name__ == "__main__":
    unittest.main()
