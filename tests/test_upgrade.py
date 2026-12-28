"""ember upgrade replaces only unedited released copies of the rules and bundled Skills, after a backup."""
import contextlib
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from ember import __version__, cli, upgrade
from ember.store import Workspace, WorkspaceError

ROOT = Path(__file__).resolve().parents[1]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workspace = Workspace(Path(self.temp.name) / "Ember")
        self.workspace.initialize()

    def documents(self):
        return {path: path.read_bytes() for path in self.workspace.docs.rglob("*") if path.is_file()}

    def released(self, older):
        """Pretend each given workspace path was released with the given text."""
        table = {path: {sha(text.encode())} for path, text in older.items()}
        return patch.object(upgrade, "_released", lambda language: table)

    def test_a_fresh_workspace_is_already_current(self):
        before = self.documents()
        result = upgrade.upgrade(self.workspace)
        self.assertEqual((result["updated"], result["added"], result["kept"], result["backup"]), ([], [], [], None))
        self.assertGreater(result["unchanged"], 10)
        self.assertNotIn("prompt", result)
        self.assertEqual(self.documents(), before)

    def test_an_unedited_older_copy_is_backed_up_and_replaced(self):
        old_rules, old_skill = "# 旧版规则\n", "---\nname: ember\nversion: 0.0.1\n---\n# 旧版\n"
        # Bytes, not text: Windows would turn \n into \r\n and the copy would no longer be the released one.
        (self.workspace.path / "AGENTS.md").write_bytes(old_rules.encode())
        (self.workspace.path / ".agents/skills/ember/SKILL.md").write_bytes(old_skill.encode())
        manifest = self.workspace._json("skills/manifest.json")
        next(item for item in manifest["skills"] if item["name"] == "ember")["version"] = "0.0.1"
        self.workspace._write_json("skills/manifest.json", manifest)
        before = self.documents()
        with self.released({"AGENTS.md": old_rules, ".agents/skills/ember/SKILL.md": old_skill}):
            result = upgrade.upgrade(self.workspace, now=datetime(2026, 12, 18, 9, 30))
        self.assertEqual(sorted(result["updated"]), [".agents/skills/ember/SKILL.md", "AGENTS.md"])
        self.assertEqual((self.workspace.path / "AGENTS.md").read_bytes(), upgrade.official_files("zh")["AGENTS.md"])
        backup = Path(result["backup"])
        self.assertEqual(backup, self.workspace.path / f".ember/upgrade-backups/20261218-093000-before-{__version__}")
        self.assertEqual((backup / "AGENTS.md").read_text(encoding="utf-8"), old_rules)
        self.assertEqual((backup / ".agents/skills/ember/SKILL.md").read_text(encoding="utf-8"), old_skill)
        version = next(item for item in self.workspace._json("skills/manifest.json")["skills"] if item["name"] == "ember")["version"]
        self.assertNotEqual(version, "0.0.1")
        self.assertEqual(self.documents(), before)
        self.assertEqual(upgrade.plan(self.workspace)["update"], [])

    def test_an_edited_copy_is_kept_and_listed_with_its_official_text_and_a_merge_prompt(self):
        edited = (self.workspace.path / "SOUL.md").read_text(encoding="utf-8") + "\n我自己加的一条。\n"
        (self.workspace.path / "SOUL.md").write_text(edited, encoding="utf-8")
        result = upgrade.upgrade(self.workspace)
        self.assertEqual(result["updated"], [])
        self.assertEqual([item["path"] for item in result["kept"]], ["SOUL.md"])
        self.assertTrue(Path(result["kept"][0]["official"]).is_file())
        self.assertEqual((self.workspace.path / "SOUL.md").read_text(encoding="utf-8"), edited)
        self.assertIsNone(result["backup"])
        self.assertIn("SOUL.md", result["prompt"]["text"])
        self.assertIn("确认", result["prompt"]["text"])

    def test_a_missing_bundled_skill_is_added_and_the_init_skill_is_never_touched(self):
        manifest = self.workspace._json("skills/manifest.json")
        manifest["skills"] = [item for item in manifest["skills"] if item["name"] != "ember-review"]
        del manifest["offered_skills"]  # A workspace from before 0.29.1 has no such record.
        self.workspace._write_json("skills/manifest.json", manifest)
        shutil.rmtree(self.workspace.path / ".agents/skills/ember-review")
        init = self.workspace.path / ".agents/skills/ember-init/SKILL.md"
        init.write_text(init.read_text(encoding="utf-8") + "\n本地改动\n", encoding="utf-8")
        result = upgrade.upgrade(self.workspace)
        self.assertEqual(result["skills_added"], ["ember-review"])
        self.assertTrue((self.workspace.path / ".agents/skills/ember-review/SKILL.md").is_file())
        self.assertFalse(any("ember-init" in path for path in result["updated"] + [item["path"] for item in result["kept"]]))
        self.assertTrue(init.read_text(encoding="utf-8").endswith("本地改动\n"))

    def test_resolver_without_the_init_route_counts_as_unedited(self):
        resolver = upgrade.official_files("zh", every_variant=True)["RESOLVER.md"]
        self.assertEqual(len(resolver), 2)
        self.assertIn(b"ember-init/SKILL.md", resolver[0])
        self.assertNotIn(b"ember-init/SKILL.md", resolver[1])

    def test_an_english_workspace_compares_with_the_english_text(self):
        english = Workspace(Path(self.temp.name) / "English", language="en")
        english.initialize()
        result = upgrade.upgrade(english)
        self.assertEqual((result["updated"], result["kept"]), ([], []))
        self.assertTrue(upgrade.official_source(".agents/skills/ember/SKILL.md", "en").as_posix().endswith("locale/en/SKILL.md"))

    def test_every_shipped_copy_is_recorded_as_released(self):
        # Run tools/upgrade_fingerprints.py after changing a rule file or bundled Skill, before releasing.
        result = subprocess.run([sys.executable, str(ROOT / "tools/upgrade_fingerprints.py"), "--check"],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class UpgradeCommandTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workspace = Workspace(Path(self.temp.name) / "Ember")
        self.workspace.initialize()

    def ember(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["upgrade", "--workspace", str(self.workspace.path), *argv])
        return code, out.getvalue(), err.getvalue()

    def test_rules_only_reports_in_plain_words(self):
        code, out, _ = self.ember("--rules-only")
        self.assertEqual(code, 0)
        self.assertIn("规则与自带 Skill 已是这一版", out)

    def test_json_is_for_the_workbench(self):
        code, out, _ = self.ember("--json")
        self.assertEqual((code, json.loads(out)["version"]), (0, __version__))

    def test_running_from_source_skips_the_program_and_still_updates_the_rules(self):
        with patch("ember.updates.PACKAGE", Path(self.temp.name) / "checkout/src/ember"):
            code, out, _ = self.ember()
        self.assertEqual(code, 0)
        self.assertIn("从源码运行", out)
        self.assertIn("规则与自带 Skill 已是这一版", out)

    def test_a_newer_program_needs_a_yes_when_nobody_can_answer(self):
        newer = {"newer": True, "latest": "99.0.0"}
        installed = Path(self.temp.name) / "lib/python3.12/site-packages/ember"
        with patch("ember.updates.PACKAGE", installed), patch("ember.updates.check_update", return_value=newer), \
                patch("ember.updates.install_update", side_effect=AssertionError("must not install")), \
                patch.object(sys, "stdin", io.StringIO()):
            code, _, err = self.ember()
        self.assertEqual(code, 1)
        self.assertIn("--yes", err)

    def test_yes_installs_the_program_and_shows_what_the_new_program_did_to_the_rules(self):
        newer = {"newer": True, "latest": "99.0.0"}
        copies = {"updated": ["AGENTS.md"], "added": [], "kept": [], "skills_added": [], "unchanged": 9, "backup": "/b"}
        installed = Path(self.temp.name) / "lib/python3.12/site-packages/ember"
        with patch("ember.updates.PACKAGE", installed), patch("ember.updates.check_update", return_value=newer), \
                patch("ember.updates.install_update", return_value={"previous": __version__, "installed": "99.0.0", "source": "GitHub",
                                                                    "skills_refreshed": True, "system_copies": copies}) as install, \
                patch("ember.upgrade._restart_service") as restart:
            code, out, _ = self.ember("--yes")
        self.assertEqual(code, 0)
        install.assert_called_once()
        self.assertEqual(install.call_args.args[1], {"confirmation": True, "version": "99.0.0"})
        restart.assert_called_once()
        self.assertIn("更新到 99.0.0", out)
        self.assertIn("已更新 1 个没改过的规则与自带 Skill 文件：AGENTS.md", out)


if __name__ == "__main__":
    unittest.main()


def as_before_0_27(workspace) -> None:
    """Give a library the 0.26 folder names: tasks/, 任务资料/ and 管理中心/ (English: tasks/, Admin/), old paths on the cards."""
    v = workspace.v
    tasks_before = workspace.docs / f".{v.tasks}.old"
    (workspace.docs / v.tasks).rename(tasks_before)
    tasks_before.rename(workspace.docs / v.tasks_v026)
    if v.inputs != v.inputs_v026:
        (workspace.docs / v.inputs).rename(workspace.docs / v.inputs_v026)
    (workspace.docs / v.admin).rename(workspace.docs / v.admin_v027)
    for card in (workspace.docs / v.tasks_v026).rglob("*.md"):
        text = card.read_text(encoding="utf-8").replace(f"{v.tasks}/", f"{v.tasks_v026}/")
        text = text.replace(f"{v.inputs}/", f"{v.inputs_v026}/")
        card.write_text(text.replace(f"{v.admin}/", f"{v.admin_v027}/"), encoding="utf-8")


class FolderRenameTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def library(self, language="zh"):
        workspace = Workspace(Path(self.temp.name) / "Ember", language=language)
        workspace.initialize(example=True)
        return workspace

    def test_a_new_library_uses_the_current_names(self):
        import os
        self.assertTrue({"任务卡", "输入"} <= set(os.listdir(self.library().docs)))

    def test_an_old_library_still_reads_and_writes_before_upgrading(self):
        workspace = self.library()
        as_before_0_27(workspace)
        workspace = Workspace(workspace.path)
        self.assertEqual(len(workspace.snapshot()["tasks"]), 8)
        task = workspace.create_task({"title": "写方案", "project": "independent", "goal": "形成方案"})
        workspace.add_material(task["id"], {"kind": "input", "name": "notes.md", "content": "notes"})
        self.assertTrue((workspace.docs / "tasks/active" / f"{task['id']}.md").is_file())
        self.assertTrue((workspace.docs / "任务资料" / task["id"] / "notes.md").is_file())
        self.assertFalse((workspace.docs / "任务卡").exists())
        self.assertFalse((workspace.docs / "输入").exists())
        report = workspace.save_report({"title": "旧库整理", "content": "内容"})
        self.assertTrue(report["id"].startswith("管理中心/整理记录/"))
        workspace.set_important(task["id"], {"important": True, "revision": workspace.snapshot()["revision"]})
        self.assertTrue((workspace.docs / "管理中心/运行状态/任务视图/workbench-views.json").is_file())
        self.assertFalse((workspace.docs / "Ember工作台").exists())

    def test_upgrade_renames_the_folders_backs_up_the_cards_and_rewrites_their_paths(self):
        workspace = self.library()
        expected = {p.name: p.read_text() for p in (workspace.docs / "任务卡").rglob("*.md")}
        as_before_0_27(workspace)
        old_card = (workspace.docs / "tasks/active/autumn-plan.md").read_text()
        self.assertIn("任务资料/autumn-plan/", old_card)
        workspace = Workspace(workspace.path)
        result = upgrade.upgrade(workspace, now=datetime(2026, 12, 18, 9, 30))
        self.assertEqual(result["folders"]["renamed"], [{"from": "tasks", "to": "任务卡"}, {"from": "任务资料", "to": "输入"},
                                                       {"from": "管理中心", "to": "Ember工作台"}])
        self.assertGreater(result["folders"]["cards"], 0)
        import os
        names = set(os.listdir(workspace.docs))
        self.assertTrue({"任务卡", "输入", "Ember工作台"} <= names and not {"tasks", "任务资料", "管理中心"} & names)
        self.assertEqual({p.name: p.read_text() for p in (workspace.docs / "任务卡").rglob("*.md")}, expected)
        backup = Path(result["backup"])
        self.assertEqual((backup / "cards/tasks/active/autumn-plan.md").read_text(), old_card)
        self.assertEqual(len(Workspace(workspace.path).snapshot()["tasks"]), 8)
        out = []
        upgrade.report(result, out.append)
        self.assertIn("tasks/ → 任务卡/", out[0])
        self.assertEqual(upgrade.upgrade(Workspace(workspace.path))["folders"]["renamed"], [])

    def test_old_and_new_folders_together_stop_without_changes(self):
        workspace = self.library()
        as_before_0_27(workspace)
        (workspace.docs / "任务卡/active").mkdir(parents=True)
        before = sorted(p.relative_to(workspace.docs).as_posix() for p in workspace.docs.rglob("*"))
        with self.assertRaises(WorkspaceError) as caught:
            upgrade.upgrade(Workspace(workspace.path))
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(sorted(p.relative_to(workspace.docs).as_posix() for p in workspace.docs.rglob("*")), before)
        self.assertFalse((workspace.path / upgrade.BACKUPS).exists())

    def test_an_english_library_renames_tasks_to_tasks_even_on_a_case_insensitive_disk(self):
        import os
        workspace = self.library("en")
        as_before_0_27(workspace)
        self.assertIn("tasks", os.listdir(workspace.docs))
        workspace = Workspace(workspace.path)
        result = upgrade.upgrade(workspace, now=datetime(2026, 12, 18, 9, 30))
        self.assertEqual(result["folders"]["renamed"], [{"from": "tasks", "to": "Tasks"}, {"from": "Admin", "to": "Ember Workbench"}])
        names = os.listdir(workspace.docs)
        self.assertIn("Tasks", names)
        self.assertNotIn("tasks", names)
        self.assertEqual(len(Workspace(workspace.path).snapshot()["tasks"]), 8)
