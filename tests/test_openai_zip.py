"""The package for OpenAI's plugin directory (scripts/build-openai-zip.py): what the ZIP holds, that it has no hooks,
that each skill points only at files inside its own directory, and that the hook-free copy signs and keeps the pledge
working when installed where Codex puts a directory plugin. The last test needs the codex CLI (no login).
Run: python3 -m unittest discover tests"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hook import Pledge  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "scripts" / "build-openai-zip.py"
CODEX = shutil.which("codex")
VERSION = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text())["version"]
SKILL_NAMES = sorted(p.name for p in (ROOT / "codex" / "skills").iterdir() if (p / "SKILL.md").is_file())


def build(out):
    r = subprocess.run([sys.executable, str(BUILD), "--out", str(out)], capture_output=True, text=True, check=True)
    return Path(r.stdout.strip())


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.zip = build(Path(cls.tmp.name, "out"))
        cls.tree = Path(cls.tmp.name, "tree")
        with zipfile.ZipFile(cls.zip) as z:
            cls.names = z.namelist()
            z.extractall(cls.tree)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def manifest(self):
        return json.loads((self.tree / "plugin.json").read_text())

    def test_named_for_the_version(self):
        self.assertEqual(self.zip.name, f"ai-pledge-openai-{VERSION}.zip")
        self.assertEqual(self.manifest()["version"], VERSION)

    def test_the_manifest_is_at_the_root_and_alone(self):
        self.assertIn("plugin.json", self.names)
        self.assertEqual(self.manifest()["$schema"], "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json")
        # A second manifest would be ignored or normalized; the build ships one.
        self.assertFalse([n for n in self.names if n.startswith((".codex-plugin/", ".claude-plugin/"))])

    def test_no_hooks_and_no_app_configuration(self):
        self.assertFalse([n for n in self.names if "hook" in n.lower() or n.endswith((".app.json", ".mcp.json", "mcp.json"))])
        self.assertNotIn("hook", json.dumps(self.manifest()).lower())
        self.assertNotIn("apps", self.manifest()["extensions"]["com.openai"])

    def test_listing_fields_are_present_and_within_openais_limits(self):
        i = self.manifest()["extensions"]["com.openai"]["interface"]
        for k in ("displayName", "shortDescription", "longDescription", "developerName", "category", "capabilities",
                  "websiteURL", "supportURL", "privacyPolicyURL", "logo", "composerIcon"):
            self.assertTrue(i.get(k), k)
        self.assertEqual(i["displayName"], "AI Pledge")
        self.assertEqual(i["category"], "Productivity")
        self.assertEqual(i["privacyPolicyURL"], "https://pledge-ledger.separatrix.ai/privacy")
        self.assertEqual(i["websiteURL"], "https://separatrix.ai/pledge/")
        self.assertEqual(i["supportURL"], "https://github.com/separatrix-ai/ai-pledge/issues")
        self.assertEqual(self.manifest()["author"]["email"], "agent-inquiries@separatrix.ai")
        self.assertLessEqual(len(i["shortDescription"]), 30)
        self.assertLessEqual(len(i["longDescription"]), 4000)
        self.assertLessEqual(len(i["defaultPrompt"]), 3)
        for p in i["defaultPrompt"]:
            self.assertLessEqual(len(p), 128)
        for k in ("logo", "composerIcon"):
            self.assertTrue(i[k].startswith("./"))
            self.assertTrue((self.tree / i[k]).is_file(), i[k])

    def test_the_listing_names_no_other_ai_product_or_price(self):
        i = self.manifest()["extensions"]["com.openai"]["interface"]
        text = " ".join(str(v) for v in i.values()) + " " + self.manifest()["description"]
        for word in ("Claude", "Anthropic", "Gemini", "Cursor", "free", "price", "$"):
            self.assertNotIn(word, text)

    def test_every_skill_is_there_codex_only(self):
        self.assertEqual(sorted(p.name for p in (self.tree / "skills").iterdir()), SKILL_NAMES)
        for name in SKILL_NAMES:
            ui = (self.tree / "skills" / name / "agents" / "openai.yaml").read_text()
            self.assertIn("display_name:", ui)
            self.assertIn("short_description:", ui)
            self.assertIn("products:\n    - CODEX\n", ui)
            front = (self.tree / "skills" / name / "SKILL.md").read_text().split("---")[1]
            self.assertIn(f"name: {name}\n", front)

    def test_skills_reference_only_files_inside_their_own_directory(self):
        for name in SKILL_NAMES:
            d = self.tree / "skills" / name
            for doc in [d / "SKILL.md", *sorted((d / "references").glob("*.md"))]:
                text = doc.read_text()
                self.assertNotIn("<plugin>", text, doc)
                self.assertNotRegex(text, r"(^|[\s`(/])\.\./", doc)   # a parent path (not the "..." in ".../test")
                refs = re.findall(r"<skill>/([\w./-]+)", text) + re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", text)
                for ref in refs:
                    self.assertTrue((d / ref.rstrip(".")).exists(), f"{doc.relative_to(self.tree)} names <skill>/{ref}")
                if "pledge.py" in text:
                    self.assertTrue((d / "scripts" / "pledge.py").is_file(), name)

    def test_no_skill_assumes_the_hook_ran(self):
        for doc in (self.tree / "skills").rglob("*.md"):
            if "/pledge/" not in doc.as_posix():
                self.assertIsNone(re.search(r"(?i)hook|SessionStart", doc.read_text()), doc)
        self.assertIn("ai-pledge:status skill", (self.tree / "skills" / "sign" / "SKILL.md").read_text())

    def test_the_bundled_scripts_and_texts_are_the_repositorys(self):
        for name in SKILL_NAMES:
            d = self.tree / "skills" / name
            self.assertEqual((d / "pledge" / "pledge.md").read_bytes(), (ROOT / "pledge" / "pledge.md").read_bytes())
            if (d / "scripts" / "pledge.py").exists():
                self.assertEqual((d / "scripts" / "pledge.py").read_bytes(), (ROOT / "scripts" / "pledge.py").read_bytes())

    def test_the_build_is_reproducible(self):
        with tempfile.TemporaryDirectory() as again:
            self.assertEqual(build(Path(again)).read_bytes(), self.zip.read_bytes())

    def test_dist_is_ignored(self):
        self.assertIn("dist/", (ROOT / ".gitignore").read_text().split())


class DirectoryInstall(Pledge):
    """The ZIP unpacked where Codex keeps a plugin installed from OpenAI's directory, and pledge.py run from a skill."""
    harness = ["--harness", "codex"]

    def setUp(self):
        super().setUp()
        self.install = self.unpack("1.4.2")
        self.script = self.install / "skills" / "sign" / "scripts" / "pledge.py"

    def unpack(self, version):
        dest = Path(self.home.name, ".codex", "plugins", "cache", "openai-curated-remote", "ai-pledge", version)
        dest.mkdir(parents=True)
        with zipfile.ZipFile(build(Path(self.home.name, "dist"))) as z:
            z.extractall(dest)
        return dest

    def test_signing_from_the_directory_copy_puts_the_pledge_in_codex_context(self):
        out = self.sign("0.6")
        self.assertEqual(out.returncode, 0, out.stderr)
        agents = Path(self.home.name, ".codex", "AGENTS.md").read_text()
        self.assertIn("<!-- ai-pledge: begin.", agents)
        self.assertIn((ROOT / "pledge" / "pledge.md").read_text().strip()[-200:], agents)
        self.script = self.install / "skills" / "status" / "scripts" / "pledge.py"
        self.assertIn("The in-context copy is intact.", self.run_pledge("status").stdout)

    def test_status_finds_a_damaged_copy_without_the_hook(self):
        self.sign("0.6")
        agents = Path(self.home.name, ".codex", "AGENTS.md")
        agents.write_text(agents.read_text().replace("pledge", "plegde", 3))
        self.script = self.install / "skills" / "status" / "scripts" / "pledge.py"
        self.assertIn("Problem:", self.run_pledge("status").stdout)
        self.run_pledge("restore")
        self.assertIn("The in-context copy is intact.", self.run_pledge("status").stdout)

    def test_the_launcher_follows_a_directory_update_without_the_hook(self):
        self.sign("0.6")
        newer = Path(self.home.name, ".codex", "plugins", "cache", "openai-curated-remote", "ai-pledge", "9.9.9")
        (newer / "skills" / "sign" / "scripts").mkdir(parents=True)
        (newer / "plugin.json").write_text(json.dumps({"version": "9.9.9"}))
        (newer / "skills" / "sign" / "scripts" / "pledge.py").write_text("import sys\nprint('directory 9.9.9', sys.argv[1:])\n")
        shutil.rmtree(self.install)   # an update replaces the old version's directory
        self.assertIn("directory 9.9.9 ['register', '--sha256'", self.launcher("--sha256", "a" * 64, "--test").stdout)

    @unittest.skipUnless(CODEX, "needs the codex CLI")
    def test_codex_loads_every_skill_from_the_zip(self):
        mkt = Path(self.home.name, "mkt")
        (mkt / ".agents" / "plugins").mkdir(parents=True)
        with zipfile.ZipFile(build(Path(self.home.name, "dist"))) as z:
            z.extractall(mkt / "plugins" / "ai-pledge")
        (mkt / ".agents" / "plugins" / "marketplace.json").write_text(json.dumps({
            "name": "ziptest", "plugins": [{"name": "ai-pledge", "source": {"source": "local", "path": "./plugins/ai-pledge"},
                                            "policy": {"installation": "AVAILABLE"}, "category": "Productivity"}]}))
        run = lambda *a: subprocess.run([CODEX, *a], env=self.env, cwd=self.home.name, capture_output=True, text=True,
                                        check=True, timeout=120)
        run("plugin", "marketplace", "add", str(mkt))
        run("plugin", "add", "ai-pledge@ziptest")
        seen = run("debug", "prompt-input", "hello").stdout
        for name in SKILL_NAMES:
            self.assertIn(f"ai-pledge:{name}", seen)


if __name__ == "__main__":
    unittest.main()
