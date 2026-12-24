"""The update notes: a newer plugin (which the assistant updates itself, once per version) and a newer pledge text (a
different thing, told once), and `autoupdate`, which turns on Claude Code's background updates for the marketplace.
Run through pledge.py's entry point against a throwaway HOME, as the other tests are. Run: python3 -m unittest discover tests"""
import json
import os
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hook import Pledge  # noqa: E402


class Updates(Pledge):
    def setUp(self):
        super().setUp()
        # No real `claude` or `codex` on the PATH, and no desktop app folders from the machine running the tests.
        self.env.update(PATH="/usr/bin:/bin")
        for var in ("APPDATA", "LOCALAPPDATA", "DISABLE_UPDATES", "DISABLE_AUTOUPDATER",
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "FORCE_AUTOUPDATE_PLUGINS"):
            self.env.pop(var, None)
        self.ai_pledge = Path(self.home.name, ".claude", "ai-pledge")
        self.settings = Path(self.home.name, ".claude", "settings.json")

    def published(self, version):
        (self.ai_pledge / "update-check.json").write_text(json.dumps({"day": date.today().isoformat(), "latest": version}))

    def executable(self, *parts):
        p = Path(self.home.name, *parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("#!/bin/sh\n")
        p.chmod(0o755)
        return p

    def test_told_once_per_version_as_a_software_update(self):
        self.sign("0.6")
        self.published("9.9.9")
        note = self.context()
        self.assertIn("has an update", note)
        self.assertIn("to 9.9.9", note)
        self.assertIn("The pledge Ada Example signed (v0.6) is unchanged", note)
        self.assertIn("not a new pledge", note)
        self.assertNotIn("newer version of the pledge text", note)
        self.assertNotIn("9.9.9", self.context())   # the next session isn't told again
        self.published("9.9.10")
        self.assertIn("9.9.10", self.context())     # a newer one is told, once

    def test_the_assistant_runs_the_update_as_separate_commands(self):
        self.sign("0.6")
        self.published("9.9.9")
        note = self.context()
        self.assertIn("Update it yourself; don't ask them to run anything", note)
        self.assertIn("\n  claude plugin marketplace update separatrix\n  claude plugin update ai-pledge@separatrix\n", note)
        self.assertNotIn("&&", note)
        self.assertNotIn("/plugin ", note)   # not in the Claude desktop app

    def test_names_the_native_install_when_claude_isnt_on_the_path(self):
        self.sign("0.6")
        self.published("9.9.9")
        exe = self.executable(".local", "bin", "claude")
        self.assertIn(f"  {exe} plugin update ai-pledge@separatrix", self.context())

    def test_finds_the_desktop_apps_own_copy_newest_first(self):
        self.sign("0.6")
        self.published("9.9.9")
        cc = ("Library", "Application Support", "Claude", "claude-code")
        self.executable(*cc, "2.1.99", "ab12", "claude.app", "Contents", "MacOS", "claude")
        newest = self.executable(*cc, "2.1.347", "868551ef31b5", "claude.app", "Contents", "MacOS", "claude")
        self.assertIn(f"  '{newest}' plugin marketplace update separatrix", self.context())

    def test_finds_the_windows_desktop_apps_copy_in_appdata(self):
        self.sign("0.6")
        self.published("9.9.9")
        self.env["APPDATA"] = str(Path(self.home.name, "AppData", "Roaming"))
        self.env["LOCALAPPDATA"] = str(Path(self.home.name, "AppData", "Local"))
        self.executable("AppData", "Roaming", "Claude", "claude-code", "2.1.229", "claude.exe")
        # The Microsoft Store app keeps its copy in the package's own folder, sometimes one level deeper.
        newest = self.executable("AppData", "Local", "Packages", "Claude_pzs8sxrjxfjjc", "LocalCache", "Roaming",
                                 "Claude", "claude-code", "2.1.295", "0f1e2d", "claude.exe")
        self.assertIn(f"{newest} plugin update ai-pledge@separatrix", self.context())

    def test_without_any_claude_it_says_where_to_look(self):
        self.sign("0.6")
        self.published("9.9.9")
        note = self.context()
        self.assertIn("%APPDATA%\\Claude\\claude-code\\<version>\\claude.exe", note)
        self.assertIn("~/.local/bin/claude", note)

    def test_offers_automatic_updates_until_theyre_on(self):
        self.sign("0.6")
        self.published("9.9.9")
        self.assertIn(" autoupdate`", self.context())
        self.run_pledge("autoupdate")
        self.published("9.9.10")
        notes = json.loads((self.ai_pledge / "notices.json").read_text())
        notes["plugin_update"]["claude"]["first_seen"] = (date.today() - timedelta(days=3)).isoformat()
        notes["plugin_update"]["claude"]["latest"] = "9.9.10"
        (self.ai_pledge / "notices.json").write_text(json.dumps(notes))
        note = self.context()   # auto-update had days to do it and didn't, so the assistant is told
        self.assertIn("9.9.10", note)
        self.assertNotIn(" autoupdate`", note)

    def test_with_automatic_updates_on_the_note_waits_for_them(self):
        self.sign("0.6")
        self.run_pledge("autoupdate")
        self.published("9.9.9")
        self.assertNotIn("9.9.9", self.context())

    def test_autoupdate_sets_the_marketplace_entry_and_keeps_the_rest(self):
        self.sign("0.6")
        self.settings.write_text(json.dumps({"model": "opus", "extraKnownMarketplaces": {
            "other": {"source": {"source": "github", "repo": "a/b"}}}}))
        known = Path(self.home.name, ".claude", "plugins", "known_marketplaces.json")
        known.parent.mkdir(parents=True)
        known.write_text(json.dumps({"separatrix": {"source": {"source": "git", "url": "https://example.com/p.git"},
                                                    "installLocation": "/x"}}))
        out = self.run_pledge("autoupdate").stdout
        s = json.loads(self.settings.read_text())
        self.assertEqual(s["extraKnownMarketplaces"]["separatrix"],
                         {"source": {"source": "git", "url": "https://example.com/p.git"}, "autoUpdate": True})
        self.assertEqual((s["model"], s["extraKnownMarketplaces"]["other"]), ("opus", {"source": {"source": "github", "repo": "a/b"}}))
        self.assertIn("never the pledge you signed", out)
        self.assertIn("Automatic plugin updates: on.", self.run_pledge("status").stdout)
        self.run_pledge("autoupdate", "--off")
        self.assertIs(json.loads(self.settings.read_text())["extraKnownMarketplaces"]["separatrix"]["autoUpdate"], False)
        self.assertIn("Automatic plugin updates: off", self.run_pledge("status").stdout)

    def test_autoupdate_keeps_an_existing_entrys_source(self):
        self.settings.write_text(json.dumps({"extraKnownMarketplaces": {
            "separatrix": {"source": {"source": "directory", "path": "/dev/ai-pledge"}}}}))
        self.run_pledge("autoupdate")
        self.assertEqual(json.loads(self.settings.read_text())["extraKnownMarketplaces"]["separatrix"],
                         {"source": {"source": "directory", "path": "/dev/ai-pledge"}, "autoUpdate": True})

    def test_autoupdate_without_any_record_uses_this_repository(self):
        self.run_pledge("autoupdate")
        self.assertEqual(json.loads(self.settings.read_text())["extraKnownMarketplaces"]["separatrix"]["source"],
                         {"source": "github", "repo": "separatrix-ai/ai-pledge"})

    def installed_from(self, marketplace):
        """Run a copy of the plugin from where Claude Code keeps one installed from `marketplace`."""
        import shutil
        root = Path(__file__).resolve().parent.parent
        dest = Path(self.home.name, ".claude", "plugins", "cache", marketplace, "ai-pledge", "1.4.1")
        shutil.copytree(root, dest, ignore=shutil.ignore_patterns(".git", "tests", "__pycache__", ".pytest_cache"))
        self.script = dest / "scripts" / "pledge.py"

    def test_a_copy_from_another_marketplace_names_that_one(self):
        # Listed in Anthropic's plugin directory, the plugin can be installed from a marketplace other than separatrix.
        self.installed_from("claude-community")
        self.sign("0.6")
        self.published("9.9.9")
        note = self.context()
        self.assertIn("\n  claude plugin marketplace update claude-community\n  claude plugin update ai-pledge@claude-community\n", note)
        self.assertNotIn("ai-pledge@separatrix", note)
        # It didn't come from this repository's marketplace, so the assistant offers the update rather than running it.
        self.assertIn("Offer to update it, in one short line; on their yes, run these two commands", note)
        self.assertNotIn("Update it yourself", note)
        out = self.run_pledge("autoupdate", check=False)   # no record of that marketplace's source: change nothing
        self.assertNotEqual(out.returncode, 0)
        self.assertFalse(self.settings.exists() and "claude-community" in self.settings.read_text())

    def test_an_official_marketplace_copy_is_already_auto_updated(self):
        self.installed_from("claude-plugins-official")
        self.sign("0.6")
        self.assertIn("Automatic plugin updates: on.", self.run_pledge("status").stdout)
        self.published("9.9.9")
        self.assertNotIn("9.9.9", self.context())   # Claude Code gets its couple of days to update it
        self.assertIn("already on", self.run_pledge("autoupdate").stdout)
        self.assertFalse(self.settings.exists() and "extraKnownMarketplaces" in self.settings.read_text())

    def test_a_newer_pledge_text_is_its_own_note_told_once(self):
        self.sign("0.5")
        note = self.context()
        self.assertIn("A newer version of the pledge text itself, v0.6, can be signed if they want to", note)
        self.assertIn("Ada Example signed v0.5", note)
        self.assertIn("stays exactly as it is and in force", note)
        self.assertNotIn("A newer version of the pledge text", self.context())

    def test_no_pledge_note_for_a_signer_of_the_newest_text(self):
        self.sign("0.6")
        self.assertNotIn("pledge text itself", self.context())


class CodexUpdates(Updates):
    harness = ["--harness", "codex"]

    def test_told_once_per_version_as_a_software_update(self):
        super().test_told_once_per_version_as_a_software_update()

    def test_the_assistant_runs_the_update_as_separate_commands(self):
        self.sign("0.6")
        self.published("9.9.9")
        note = self.context()
        self.assertIn("\n  codex plugin marketplace upgrade separatrix\n  codex plugin add ai-pledge@separatrix\n", note)
        self.assertIn("/hooks", note)
        self.assertNotIn("&&", note)
        self.assertNotIn("autoupdate", note)

    def test_autoupdate_says_its_claude_codes(self):
        r = self.run_pledge("autoupdate", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("codex plugin marketplace upgrade separatrix", r.stderr)
        self.assertFalse(self.settings.exists())

    # The rest are Claude Code's: its executable and its auto-update setting.
    test_names_the_native_install_when_claude_isnt_on_the_path = None
    test_finds_the_desktop_apps_own_copy_newest_first = None
    test_finds_the_windows_desktop_apps_copy_in_appdata = None
    test_without_any_claude_it_says_where_to_look = None
    test_offers_automatic_updates_until_theyre_on = None
    test_with_automatic_updates_on_the_note_waits_for_them = None
    test_autoupdate_sets_the_marketplace_entry_and_keeps_the_rest = None
    test_autoupdate_keeps_an_existing_entrys_source = None
    test_autoupdate_without_any_record_uses_this_repository = None
    test_a_copy_from_another_marketplace_names_that_one = None   # Anthropic's directory lists it for Claude Code only
    test_an_official_marketplace_copy_is_already_auto_updated = None


if __name__ == "__main__":
    unittest.main()
