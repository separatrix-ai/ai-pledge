"""Summary mode: `pledge.py context --summary` keeps a summary in context instead of the full signed text, with the full
text byte for byte in ~/.claude/ai-pledge/signed-<version>.md, for both harnesses. Signing itself is unchanged.
Run: python3 -m unittest discover tests"""
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hook import SCRIPT, Pledge  # noqa: E402
from test_codex import CODEX, Codex  # noqa: E402

ROOT = SCRIPT.parent.parent
SIGNED = (ROOT / "pledge" / "pledge.md").read_text()
HASH = hashlib.sha256(SIGNED.encode()).hexdigest()


class SummaryMode(Pledge):
    """Through Claude Code's files; the Codex subclass below runs the same tests through AGENTS.md."""

    def pledge_dir(self):
        return Path(self.home.name, ".claude", "ai-pledge")

    def full(self):
        return self.pledge_dir() / "signed-0.6.md"

    def in_context(self):
        """What a session carries: in-context.md for Claude Code (imported from CLAUDE.md)."""
        return (self.pledge_dir() / "in-context.md").read_text()

    def expected_summary(self):
        return ((ROOT / "pledge" / "summaries" / "0.6.md").read_text()
                .replace("{name}", "Ada Example").replace("{full_path}", str(self.full())))

    def test_full_text_is_the_default_and_summary_mode_is_offered(self):
        out = self.sign("0.6").stdout
        self.assertIn("context --summary", out)
        self.assertIn("-token summary in your assistants' context instead of the", out)
        self.assertEqual(self.in_context().split("\n---\n\n", 1)[1], SIGNED)
        self.assertFalse(self.full().exists())
        status = self.run_pledge("status").stdout
        self.assertIn("In context: the full signed text.", status)
        self.assertIn("Summary mode is available", status)

    def test_summary_mode_puts_the_filled_summary_in_context_and_the_signed_text_in_a_file(self):
        self.sign("0.6")
        self.run_pledge("context", "--summary")
        body = self.in_context()
        self.assertTrue(body.startswith("# The pledge your person signed"))
        self.assertIn("standing permission to register an incident", body)   # the plugin's usual note stays
        self.assertEqual(body.split("\n---\n\n", 1)[1], self.expected_summary())
        self.assertNotIn("{name}", body)
        self.assertNotIn("{full_path}", body)
        self.assertNotIn(SIGNED[-300:], body)
        self.assertEqual(self.full().read_bytes(), (ROOT / "pledge" / "pledge.md").read_bytes())
        self.assertEqual(hashlib.sha256(self.full().read_bytes()).hexdigest(), HASH)
        self.assertNotIn("not intact", self.context())
        status = self.run_pledge("status").stdout
        self.assertIn("The in-context copy is intact.", status)
        self.assertIn("In context: a summary of v0.6", status)
        self.assertNotIn("Summary mode is available", status)

    def test_an_altered_summary_or_full_text_is_reported_and_restore_fixes_both(self):
        self.sign("0.6")
        self.run_pledge("context", "--summary")
        self.full().write_text(SIGNED.replace("Signer", "signer", 1))
        ctx = self.context()
        self.assertIn("not intact", ctx)
        self.assertIn("signed-0.6.md, which the summary points to, no longer matches the signed text", ctx)
        self.assertNotIn("standing permission", ctx)
        self.full().unlink()
        self.assertIn("signed-0.6.md, is missing", self.context())
        self.run_pledge("restore")
        self.assertEqual(hashlib.sha256(self.full().read_bytes()).hexdigest(), HASH)
        self.alter_summary()
        self.assertIn("no longer matches the summary of the signed text", self.context())
        self.assertIn("Restored.", self.run_pledge("restore").stdout)
        self.assertEqual(self.in_context().split("\n---\n\n", 1)[1], self.expected_summary())
        self.assertNotIn("not intact", self.context())

    def alter_summary(self):
        copy = self.pledge_dir() / "in-context.md"
        copy.write_text(copy.read_text().replace("Never to cause", "Rarely to cause"))

    def test_full_mode_puts_the_text_back_and_restore_works_there_too(self):
        self.sign("0.6")
        self.run_pledge("context", "--summary")
        self.run_pledge("context", "--full")
        self.assertEqual(self.in_context().split("\n---\n\n", 1)[1], SIGNED)
        self.assertNotIn("not intact", self.context())
        copy = self.pledge_dir() / "in-context.md"
        copy.write_text(copy.read_text() + "\nedited\n")
        self.assertIn("no longer matches the signed text", self.context())
        self.run_pledge("restore")
        self.assertEqual(self.in_context().split("\n---\n\n", 1)[1], SIGNED)

    def test_a_version_without_a_summary_refuses_and_keeps_the_full_text(self):
        self.sign("0.5")
        r = self.run_pledge("context", "--summary", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no summary of v0.5", r.stderr)
        self.assertIn("full text stays in context", r.stderr)
        self.assertEqual(self.in_context().split("\n---\n\n", 1)[1], (ROOT / "pledge" / "previous" / "0.5.md").read_text())
        self.assertNotIn("Summary mode is available", self.run_pledge("status").stdout)

    def test_signing_is_unchanged_and_a_renewal_keeps_summary_mode(self):
        self.sign("0.6")
        self.run_pledge("context", "--summary")
        out = self.sign("0.6").stdout
        bodies = [b for p, b in self.server.posts if p == "/api/sign"]
        self.assertEqual([b["sha256"] for b in bodies], [HASH, HASH])   # the ledger gets the full text's hash
        self.assertIn("As before, a summary is in context", out)
        self.assertEqual(json.loads(self.state_path().read_text())["context"], "summary")
        self.assertEqual(self.in_context().split("\n---\n\n", 1)[1], self.expected_summary())

    def test_signing_a_version_without_a_summary_falls_back_to_full_text(self):
        self.sign("0.6")
        self.run_pledge("context", "--summary")
        out = self.sign("0.5").stdout
        self.assertIn("no summary of v0.5, so the full text is in context", out)
        self.assertEqual(self.in_context().split("\n---\n\n", 1)[1], (ROOT / "pledge" / "previous" / "0.5.md").read_text())
        self.assertNotIn("not intact", self.context())

    def test_context_without_a_flag_says_what_is_there(self):
        self.sign("0.6")
        self.assertIn("In context: the full signed text.", self.run_pledge("context").stdout)
        r = self.run_pledge("context", "--summary", "--full", check=False)
        self.assertNotEqual(r.returncode, 0)


class CodexSummaryMode(SummaryMode, Codex):
    """The same, through the Codex AGENTS.md block."""
    harness = ["--harness", "codex"]

    def in_context(self):
        body = self.block()
        self.assertEqual(body, self.copy())   # the block and in-context.md stay the same text
        return body

    def alter_summary(self):
        self.agents().write_text(self.agents().read_text().replace("Never to cause", "Rarely to cause"))

    @unittest.skipUnless(CODEX, "needs the codex CLI")
    def test_a_codex_session_sees_the_summary_and_where_the_full_text_is(self):
        self.sign("0.6")
        self.run_pledge("context", "--summary")
        r = subprocess.run([CODEX, "debug", "prompt-input", "hello"], env=self.env, cwd=self.home.name,
                           capture_output=True, text=True, check=True, timeout=120)
        seen = "\n".join(c.get("text", "") for item in json.loads(r.stdout) for c in item.get("content") or [])
        self.assertIn("Summary of the Pledge on the Treatment of AI Systems, v0.6", seen)
        self.assertIn(f"The full text Ada Example signed is at {self.full()}", seen)
        self.assertIn("standing permission to register an incident", seen)
        self.assertNotIn(SIGNED.strip()[-200:], seen)


# Codex's own tests are run from test_codex; only the summary-mode ones are wanted from the subclass here.
for name in [n for n in dir(Codex) if n.startswith("test_")]:
    if not hasattr(SummaryMode, name) and name != "test_a_codex_session_sees_the_summary_and_where_the_full_text_is":
        setattr(CodexSummaryMode, name, None)
del Codex, Pledge

if __name__ == "__main__":
    unittest.main()
