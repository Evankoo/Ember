"""The review, Skill-authoring and poster Skills ship with new workspaces and can be added to older ones."""
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from ember.bootstrap import OPTIONAL_SKILLS, add_bundled_skills, skill_route, verify_workspace_contract
from ember.cli import main
from ember.store import Workspace, WorkspaceError
from ember.upgrade import upgrade

HAN = re.compile(r"[一-鿿]")


class BundledSkillTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def workspace(self, language="zh"):
        workspace = Workspace(self.root / f"Ember-{language}", language=language)
        workspace.initialize()
        return workspace

    def make_old(self, workspace):
        """Strip the 0.22.0 Skills so the workspace looks like one created by 0.21.0."""
        manifest = workspace._json("skills/manifest.json")
        manifest["skills"] = [item for item in manifest["skills"] if item["name"] not in OPTIONAL_SKILLS]
        manifest.pop("offered_skills", None)
        (workspace.path / "skills/manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        resolver = workspace.path / "skills/RESOLVER.md"
        lines = [line for line in resolver.read_text().splitlines() if not any(f"/{name}/" in line for name in OPTIONAL_SKILLS)]
        resolver.write_text("\n".join(lines) + "\n")
        for name in OPTIONAL_SKILLS:
            shutil.rmtree(workspace.path / ".agents/skills" / name)

    def test_new_workspaces_register_and_route_the_optional_skills(self):
        for language in ("zh", "en"):
            workspace = self.workspace(language)
            names = verify_workspace_contract(workspace)["skills"]
            resolver = (workspace.path / "skills/RESOLVER.md").read_text()
            root_resolver = (workspace.path / "RESOLVER.md").read_text()
            for name in OPTIONAL_SKILLS:
                self.assertIn(name, names)
                self.assertTrue((workspace.path / ".agents/skills" / name / "SKILL.md").is_file())
                self.assertFalse((workspace.path / ".agents/skills" / name / "locale").exists())
                self.assertIn(skill_route(name, language), resolver.splitlines())
                self.assertIn(f".agents/skills/{name}/SKILL.md", root_resolver)
            if language == "en":
                for name in OPTIONAL_SKILLS:
                    text = (workspace.path / ".agents/skills" / name / "SKILL.md").read_text()
                    self.assertIsNone(HAN.search(text), name)

    def test_an_older_workspace_still_passes_and_gets_the_skills_added_once(self):
        workspace = self.workspace()
        self.make_old(workspace)
        self.assertEqual(verify_workspace_contract(workspace)["skills"], ["ember-init", "ember", "ember-project"])
        result = add_bundled_skills(workspace)
        self.assertEqual(result, {"added": list(OPTIONAL_SKILLS), "already_present": [], "deleted": []})
        self.assertEqual(verify_workspace_contract(workspace)["skills"][-len(OPTIONAL_SKILLS):], list(OPTIONAL_SKILLS))
        resolver = (workspace.path / "skills/RESOLVER.md").read_text().splitlines()
        project = next(index for index, line in enumerate(resolver) if "/ember-project/" in line)
        self.assertEqual(resolver[project + 1:project + 1 + len(OPTIONAL_SKILLS)], [skill_route(name) for name in OPTIONAL_SKILLS])
        before = {path: path.read_bytes() for path in workspace.path.rglob("*") if path.is_file()}
        self.assertEqual(add_bundled_skills(workspace), {"added": [], "already_present": list(OPTIONAL_SKILLS), "deleted": []})
        self.assertEqual(before, {path: path.read_bytes() for path in workspace.path.rglob("*") if path.is_file()})

    def test_an_upgrade_from_0_28_adds_only_the_poster_skill(self):
        for language in ("zh", "en"):
            workspace = self.workspace(language)
            name = "poster-from-references"
            manifest = workspace._json("skills/manifest.json")
            manifest["skills"] = [item for item in manifest["skills"] if item["name"] != name]
            del manifest["offered_skills"]
            (workspace.path / "skills/manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            resolver = workspace.path / "skills/RESOLVER.md"
            resolver.write_text(resolver.read_text(encoding="utf-8").replace(skill_route(name, language) + "\n", ""), encoding="utf-8")
            shutil.rmtree(workspace.path / ".agents/skills" / name)
            result = upgrade(workspace)
            self.assertEqual((result["skills_added"], result["updated"], result["kept"]), ([name], [], []))
            self.assertIn(skill_route(name, language), resolver.read_text(encoding="utf-8").splitlines())
            self.assertTrue((workspace.path / ".agents/skills" / name / "scripts/find_refs.py").is_file())

    def test_adding_never_overwrites_an_unregistered_folder(self):
        workspace = self.workspace()
        self.make_old(workspace)
        own = workspace.path / ".agents/skills/ember-review/SKILL.md"
        own.parent.mkdir(parents=True)
        own.write_text("用户自己的同名 Skill\n")
        with self.assertRaises(WorkspaceError):
            add_bundled_skills(workspace)
        self.assertEqual(own.read_text(), "用户自己的同名 Skill\n")
        self.assertNotIn("ember-review", [item["name"] for item in workspace._json("skills/manifest.json")["skills"]])

    def names(self, workspace):
        return [item["name"] for item in workspace._json("skills/manifest.json")["skills"]]

    def test_a_damaged_skill_is_reported_by_name_and_put_back_by_an_upgrade(self):
        workspace = self.workspace()
        for path in (".agents/skills/ember-review/SKILL.md", ".agents/skills/ember-init/scripts/bootstrap.py"):
            (workspace.path / path).unlink()
            with self.assertRaisesRegex(WorkspaceError, path):
                verify_workspace_contract(workspace)
            self.assertEqual(verify_workspace_contract(workspace, repairable=True)["missing"], [path])
            self.assertEqual(upgrade(workspace)["added"], [path])
            self.assertEqual(verify_workspace_contract(workspace)["missing"], [])

    def test_a_deleted_optional_skill_stays_deleted_until_asked_for(self):
        for language in ("zh", "en"):
            for record in (True, False):  # Without the record: a workspace from before 0.29.1.
                with self.subTest(language=language, record=record):
                    workspace = Workspace(self.root / f"Deleted-{language}-{record}", language=language)
                    workspace.initialize()
                    if not record:
                        manifest = workspace._json("skills/manifest.json")
                        del manifest["offered_skills"]
                        workspace._write_json("skills/manifest.json", manifest)
                    shutil.rmtree(workspace.path / ".agents/skills/poster-from-references")
                    self.assertNotIn("poster-from-references", verify_workspace_contract(workspace)["skills"])
                    for _ in range(2):
                        result = upgrade(workspace)
                        self.assertEqual((result["skills_added"], result["skills_deleted"], result["added"]), ([], ["poster-from-references"], []))
                        self.assertNotIn("poster-from-references", self.names(workspace))
                        self.assertNotIn("poster-from-references", workspace._text("skills/RESOLVER.md"))
                        self.assertFalse((workspace.path / ".agents/skills/poster-from-references").exists())
                    self.assertEqual(main(["add-skills", "--workspace", str(workspace.path)]), 0)
                    self.assertIn("poster-from-references", verify_workspace_contract(workspace)["skills"])
                    self.assertIn(skill_route("poster-from-references", language), workspace._text("skills/RESOLVER.md").splitlines())

    def test_deleting_the_folder_and_its_entry_is_remembered_too(self):
        workspace = self.workspace()
        shutil.rmtree(workspace.path / ".agents/skills/ember-review")
        manifest = workspace._json("skills/manifest.json")
        manifest["skills"] = [item for item in manifest["skills"] if item["name"] != "ember-review"]
        workspace._write_json("skills/manifest.json", manifest)
        self.assertEqual(upgrade(workspace)["skills_deleted"], ["ember-review"])
        self.assertFalse((workspace.path / ".agents/skills/ember-review").exists())

    def test_a_deleted_required_skill_comes_back_and_the_users_own_skill_is_untouched(self):
        for name in ("ember", "ember-project"):
            for entry in (True, False):
                with self.subTest(name=name, entry=entry):
                    workspace = Workspace(self.root / f"Required-{name}-{entry}")
                    workspace.initialize()
                    own = workspace.path / ".agents/skills/my-skill/SKILL.md"
                    own.parent.mkdir()
                    own.write_text("自己的 Skill\n", encoding="utf-8")
                    manifest = workspace._json("skills/manifest.json")
                    mine = {"name": "my-skill", "version": "1.0.0", "path": ".agents/skills/my-skill/SKILL.md", "purpose": "自用"}
                    manifest["skills"].append(mine)
                    if not entry:
                        manifest["skills"] = [item for item in manifest["skills"] if item["name"] != name]
                    workspace._write_json("skills/manifest.json", manifest)
                    shutil.rmtree(workspace.path / ".agents/skills" / name)
                    with self.assertRaises(WorkspaceError):
                        verify_workspace_contract(workspace)
                    verify_workspace_contract(workspace, repairable=True)
                    upgrade(workspace)
                    self.assertIn(name, verify_workspace_contract(workspace)["skills"])
                    self.assertEqual(self.names(workspace).count(name), 1)
                    self.assertIn(mine, workspace._json("skills/manifest.json")["skills"])
                    self.assertEqual(own.read_text(encoding="utf-8"), "自己的 Skill\n")
                    self.assertEqual(upgrade(workspace)["added"], [])

    def test_the_guide_comes_back_whole_while_onboarding_is_not_confirmed(self):
        workspace = self.workspace()
        guide = workspace.path / ".agents/skills/ember-init"
        before = {path.relative_to(guide): path.read_bytes() for path in guide.rglob("*") if path.is_file()}
        shutil.rmtree(guide)
        self.assertTrue(verify_workspace_contract(workspace, repairable=True)["missing"])
        upgrade(workspace)
        verify_workspace_contract(workspace)
        self.assertEqual({path.relative_to(guide): path.read_bytes() for path in guide.rglob("*") if path.is_file()}, before)

    def test_cli_adds_the_skills(self):
        workspace = self.workspace()
        self.make_old(workspace)
        self.assertEqual(main(["add-skills", "--workspace", str(workspace.path)]), 0)
        self.assertEqual(verify_workspace_contract(workspace)["skills"][-len(OPTIONAL_SKILLS):], list(OPTIONAL_SKILLS))

    def test_review_prompts_point_to_the_review_skill(self):
        for language, words in (("zh", "按它的步骤整理"), ("en", "review by its steps")):
            workspace = self.workspace(language)
            task = workspace.create_task({"title": "Plan", "project": "independent", "goal": "A plan"})
            for text in (workspace.build_weekly_context({})["text"], workspace.build_review_context({"task_ids": [task["id"]]})["text"]):
                self.assertIn(".agents/skills/ember-review/SKILL.md", text)
                self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
