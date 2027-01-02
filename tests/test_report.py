"""Daily and weekly reports: counted from the cards, by completion time, without changing anything."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
import re
import tempfile
import unittest

import yaml

from ember import report
from ember.cli import main
from ember.store import Workspace, WorkspaceError

NOW = datetime.fromisoformat("2027-01-06 08:00:00+08:00")  # Wednesday of 2027-W01
HAN = re.compile(r"[一-鿿]")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.make("zh")

    def make(self, language):
        self.store = Workspace(Path(self.temporary.name) / language, language=language)
        self.store.initialize()
        self.store.create_project({"id": "site", "name": "Site", "kind": "project", "description": "x"})

    def card(self, title, created, updated, *, draft=False, finish=None, log=(), **header):
        """A card as it would stand with these dates; finish is promote, complete or undelivered."""
        task = self.store.create_task({"title": title, "project": header.pop("project", "site"), "goal": "x"})["id"]
        if "next" in header:
            self.store.update_task(task, {"next": header.pop("next")})
        if draft:
            self.store.add_material(task, {"kind": "draft", "name": "a.md", "content": "a"})
        if finish == "promote":
            self.store.promote_task(task, {"confirmation": True})
        elif finish:
            if finish == "undelivered":
                self.rewrite(task, artifact_mode="delivery")
            self.store.complete_task(task, {"confirmation": True, "undelivered": finish == "undelivered"})
        entries = "".join(f"- [{stamp}] x\n" for stamp in (*log, created))
        self.rewrite(task, entries, created_at=created, updated_at=updated, **({"completed_at": updated} if finish else {}), **header)
        return task

    def rewrite(self, task, entries=None, **header):
        path = next((self.store.docs / self.store.tasks_dir).rglob(f"{task}.md"))
        _, head, body = path.read_text(encoding="utf-8").split("---\n", 2)
        metadata = {**yaml.safe_load(head), **header}
        metadata = {key: value for key, value in metadata.items() if value is not None}
        if entries is not None:
            body = re.sub(r"(?s)(## (?:执行日志|Execution Log)\n\n).*", lambda match: match[1] + entries, body)
        path.write_text("---\n" + yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False) + "---\n" + body, encoding="utf-8")

    def titles(self, data, key):
        return [item["title"] for item in data[key]]

    def test_finishing_a_task_records_when_and_only_then(self):
        for finish in ("promote", "complete", "undelivered"):
            task = self.card(finish, "2027-01-05 09:00:00+08:00", "2027-01-05 10:00:00+08:00")
            if finish == "promote":
                self.store.add_material(task, {"kind": "draft", "name": "a.md", "content": "a"})
                self.store.promote_task(task, {"confirmation": True})
            else:
                if finish == "undelivered":
                    self.rewrite(task, artifact_mode="delivery")
                self.store.complete_task(task, {"confirmation": True, "undelivered": finish == "undelivered"})
            view = next(item for item in self.store.snapshot()["tasks"] if item["id"] == task)
            self.assertEqual((view["completed_at"], bool(view["completed_at"])), (view["updated_at"], True))
        self.rewrite(task, completed_at="2027-01-05")
        with self.assertRaisesRegex(WorkspaceError, "completed_at"):
            self.store.snapshot()
        self.rewrite(task, completed_at=None)
        opened = self.card("open", "2027-01-05 09:00:00+08:00", "2027-01-05 10:00:00+08:00")
        self.rewrite(opened, completed_at="2027-01-05 10:00:00+08:00")
        with self.assertRaisesRegex(WorkspaceError, "completed_at"):
            self.store.snapshot()

    def test_a_day_counts_by_completion_time_and_by_log_entries(self):
        day, later = "2027-01-05 {}:00:00+08:00", "2027-01-06 07:00:00+08:00"
        self.card("finished", "2027-01-01 09:00:00+08:00", day.format("10"), draft=True, finish="promote")
        edited = self.card("edited after", "2027-01-01 09:00:00+08:00", later, finish="complete")
        self.rewrite(edited, completed_at=day.format("11"))
        old = self.card("old version", "2027-01-01 09:00:00+08:00", day.format("12"), finish="complete")
        self.rewrite(old, completed_at=None)
        self.card("dropped", "2027-01-01 09:00:00+08:00", day.format("13"), finish="undelivered")
        self.card("new draft", day.format("09"), later, draft=True)
        self.card("touched twice", "2027-01-01 09:00:00+08:00", later, log=(later, day.format("14")))
        self.card("other day", "2027-01-01 09:00:00+08:00", "2027-01-04 23:59:59+08:00")
        self.card("midnight", "2027-01-06 00:00:00+08:00", "2027-01-06 00:00:00+08:00")
        self.card("confirmed next day", "2027-01-01 09:00:00+08:00", later, draft=True, finish="promote", log=(day.format("15"),))
        data = report.build(self.store, "daily", now=NOW)
        self.assertEqual((data["period"], data["unfinished"], data["estimated"]), ("2027-01-05", False, 1))
        self.assertEqual(self.titles(data, "completed"), ["edited after", "old version", "finished"])
        self.assertEqual(self.titles(data, "final"), ["finished"])
        self.assertEqual(self.titles(data, "undelivered"), ["dropped"])
        self.assertEqual(self.titles(data, "created"), ["new draft"])
        self.assertCountEqual(self.titles(data, "updated"), ["touched twice", "confirmed next day"])
        self.assertCountEqual(self.titles(data, "draft"), ["new draft", "confirmed next day"])
        text = report.render(data, "zh")
        self.assertIn("2027-01-05：完成 3、新建 1、更新 2、不做 1；草稿 2、正式交付 1。", text)
        self.assertIn("- finished（Site）", text)
        self.assertIn("1 项是旧版本关闭的", text)

    def test_what_waits_on_the_user_is_only_in_the_latest_report(self):
        self.card("方案", "2027-01-05 09:00:00+08:00", "2027-01-05 10:00:00+08:00", project="independent",
                  next="- 我：定一下标题\n- 我：2027-01-04 前确认报价\n- AI：2027-01-08 交初稿\n- AI：接着写")
        text = report.render(report.build(self.store, "daily", now=NOW), "zh")
        self.assertIn("## 等你定\n\n- 定一下标题（方案）\n", text)
        self.assertIn("- 2027-01-04 确认报价（方案）、已过期\n- 2027-01-08 交初稿（方案）", text)
        self.assertIn("- 方案（独立任务）", text)
        older = report.build(self.store, "daily", "2027-01-04", now=NOW)
        self.assertIsNone(older["now"])
        self.assertEqual(report.render(older, "zh"), "# 余烬日报｜2027-01-04\n\n2027-01-04 没有任务变化。\n")

    def test_a_long_list_says_how_many_are_left_out(self):
        for number in range(7):
            self.card(f"T{number}", "2027-01-05 09:00:00+08:00", "2027-01-05 10:00:00+08:00")
        text = report.render(report.build(self.store, "daily", now=NOW), "zh")
        self.assertEqual(text.count("（Site）"), 5)
        self.assertIn("- 另有 2 项未列", text)

    def test_a_week_runs_monday_to_sunday_and_groups_by_project(self):
        self.card("first minute", "2026-12-28 00:00:00+08:00", "2026-12-28 00:00:00+08:00")
        self.card("last minute", "2026-12-28 09:00:00+08:00", "2027-01-03 23:59:59+08:00", finish="complete")
        self.card("next week", "2027-01-04 00:00:00+08:00", "2027-01-04 00:00:00+08:00", draft=True)
        self.card("ongoing", "2026-12-01 09:00:00+08:00", "2026-12-30 09:00:00+08:00", long_term=True,
                  log=("2026-12-30 09:00:00+08:00", "2026-12-29 09:00:00+08:00"))
        self.card("quiet", "2026-12-01 09:00:00+08:00", "2026-12-02 09:00:00+08:00", long_term=True)
        data = report.build(self.store, "weekly", now=NOW)
        self.assertEqual((data["period"], data["first"], data["last"]), ("2026-W53", "2026-12-28", "2027-01-03"))
        self.assertEqual((self.titles(data, "completed"), data["counts"]["created"]), (["last minute"], 2))
        text = report.render(data, "zh")
        self.assertIn("### Site\n\n- 完成：last minute\n- 新建：first minute\n", text)
        self.assertIn("- ongoing：这一周有 2 条记录\n- quiet：这一周没有新记录，最近更新 2026-12-02", text)
        self.assertIn("## 等你确认的草稿\n\n- next week（Site）\n\n要逐项确认或收口", text)
        running = report.build(self.store, "weekly", "2027-W01", now=NOW)
        self.assertTrue(running["unfinished"])
        self.assertIn("（截至 2027-01-06 08:00，还没结束）", report.render(running, "zh"))

    def test_impossible_dates_are_refused(self):
        for kind, value in (("daily", "2027-1-x"), ("daily", "2027-01-07"), ("weekly", "2027-01"), ("weekly", "2027-W53"), ("weekly", "2027-W02")):
            with self.subTest(value=value), self.assertRaises(WorkspaceError):
                report.build(self.store, kind, value, now=NOW)

    def test_an_english_workspace_reports_in_english(self):
        self.make("en")
        self.card("Copy", "2027-01-05 09:00:00+08:00", "2027-01-05 10:00:00+08:00", finish="complete", project="independent")
        self.card("Plan", "2027-01-05 09:00:00+08:00", "2027-01-05 10:00:00+08:00", draft=True, next="- Me: pick a title")
        self.card("Ongoing", "2027-01-05 09:00:00+08:00", "2027-01-05 10:00:00+08:00", long_term=True, status="blocked")
        for kind, value in (("daily", ""), ("weekly", "2027-W01")):
            text = report.render(report.build(self.store, kind, value, now=NOW), "en")
            self.assertIsNone(HAN.search(text), text)
            self.assertIn("completed 1, new 3, updated 0; drafts 1, final deliverables 0.", text)
            self.assertIn("- pick a title (Plan)", text)

    def test_the_command_prints_and_changes_nothing(self):
        self.card("one", "2027-01-05 09:00:00+08:00", "2027-01-05 10:00:00+08:00")
        where = ["--workspace", str(self.store.path)]
        base = Path(self.temporary.name)
        before = {path: path.read_bytes() for path in base.rglob("*") if path.is_file()}
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["report", "daily", *where]), 0)
            self.assertEqual(main(["report", "weekly", *where]), 0)
        self.assertIn("# 余烬日报｜", out.getvalue())
        self.assertIn("# 余烬周报｜", out.getvalue())
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["report", "daily", "--json", *where]), 0)
        self.assertEqual(json.loads(out.getvalue())["kind"], "daily")
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(["report", "daily", "--week", "2026-W50", *where]), 1)
            self.assertEqual(main(["report", "daily", "--date", "nonsense", *where]), 1)
        self.assertEqual(before, {path: path.read_bytes() for path in base.rglob("*") if path.is_file()})


if __name__ == "__main__":
    unittest.main()
