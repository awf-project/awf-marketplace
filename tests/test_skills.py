"""Check the marketplace documentation without executing examples."""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(path for path in ROOT.glob("*/skills/*") if path.is_dir())
FENCE = re.compile(r"^`{3}(\w+)[ \t]*\n(.*?)^`{3}[ \t]*$", re.M | re.S)
LINK = re.compile(r"\]\(([^ )]+)")


class SkillDocumentationTest(unittest.TestCase):
    def test_structure(self):
        self.assertTrue(SKILLS)
        for skill in SKILLS:
            with self.subTest(skill=skill.name):
                text = (skill / "SKILL.md").read_text()
                self.assertLess(len(text.splitlines()), 500)
                self.assertTrue(text.startswith("---\n"))
                metadata = yaml.safe_load(text.split("---\n", 2)[1])
                self.assertEqual(metadata["name"], skill.name)
                self.assertTrue(metadata["description"].strip())
                links = {url.partition("#")[0] for url in LINK.findall(text)}
                for ref in (skill / "references").rglob("*"):
                    if ref.is_file():
                        self.assertIn(ref.relative_to(skill).as_posix(), links)

    def test_internal_links(self):
        for skill in SKILLS:
            for doc in skill.rglob("*.md"):
                for url in LINK.findall(doc.read_text()):
                    if ":" in url:
                        continue
                    with self.subTest(doc=doc.name, link=url):
                        path, _, anchor = url.partition("#")
                        target = doc.parent / path if path else doc
                        self.assertTrue(target.is_file())
                        if anchor:
                            titles = re.findall(r"^#+ (.+)$", target.read_text(), re.M)
                            anchors = {
                                re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
                                for title in titles
                            }
                            self.assertIn(anchor, anchors)

    def test_yaml_examples(self):
        for skill in SKILLS:
            for doc in skill.rglob("*.md"):
                text = doc.read_text()
                for block in FENCE.finditer(text):
                    if block[1].lower() in ("yaml", "yml"):
                        line = text.count("\n", 0, block.start()) + 1
                        with self.subTest(doc=doc.name, line=line):
                            list(yaml.safe_load_all(block[2]))


class SkillUpdateWorkflowTest(unittest.TestCase):
    def test_only_skill_changes_trigger_version_writes(self):
        workflow = yaml.safe_load((ROOT / ".awf/workflows/update-skill.yaml").read_text())
        states = workflow["states"]
        self.assertEqual(states["read_and_bump_version"]["on_success"], "create_branch")
        self.assertEqual(states["execute_update"]["on_success"], "check_changes")
        check = states["check_changes"]
        command = check["command"].replace("{{.states.resolve_skill.Output}}", "awf")
        with tempfile.TemporaryDirectory() as worktree:
            subprocess.run(["git", "init", "-q"], cwd=worktree, check=True)
            skill = Path(worktree) / "awf/skills/awf-knowledge"
            skill.mkdir(parents=True)
            (Path(worktree) / "unrelated.md").touch()

            def check_route(expected, destination):
                result = subprocess.run(
                    ["sh", "-c", command], cwd=worktree, check=True,
                    capture_output=True, text=True,
                )
                self.assertEqual(result.stdout, expected)
                self.assertIn(
                    {"when": f"states.check_changes.ExitCode == 0 and states.check_changes.Output == '{expected}'",
                     "goto": destination},
                    check["transitions"],
                )

            check_route("unchanged", "skip_update")
            (skill / "SKILL.md").touch()
            check_route("changed", "update_marketplace_version")
            subprocess.run(["git", "add", "awf"], cwd=worktree, check=True)
            check_route("changed", "update_marketplace_version")
        self.assertEqual(states["skip_update"]["on_success"], "unchanged")
        self.assertEqual(states["unchanged"]["status"], "success")
