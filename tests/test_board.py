import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from ember import board, pages
from ember.store import Workspace, WorkspaceError

TODAY = date(2026, 12, 30)
CARD = "# 甲\n\n## 想做成什么\n\n一句话。\n\n## 项目总览\n\n概况。\n\n## 事项\n\n| 编号 | 事项 | 时间 | 责任 | 做完是 | 办完 |\n|---|---|---|---|---|---|\n| spring | 春天的课 | 1 月 | | 八期办完 | |\n| Bad Id | 不合格 | | | | |\n| old | 去年的课 | | | | 2026-12-01 |\n"


def task(next_steps, **extra):
    return {"id": "t", "title": "名字", "project": "p", "status": "active", "updated_at": "2026-12-28 10:00:00+08:00", "next": next_steps, **extra}


class StepTests(unittest.TestCase):
    def test_owner_and_date_decide_where_a_step_is_listed(self):
        item = task("- 我：定听众\n- 我：2027-01-05 前确认报价\n- AI：1 月 3 日 14:30 发出初稿\n  续行说明\n- 按 12 月 28 日定的方案继续\n")
        self.assertEqual(board.asks(item), ["定听众"])
        self.assertEqual([(row["text"], str(row["day"]), row["clock"], row["bucket"]) for row in board.todos([item], TODAY)],
                         [("发出初稿", "2027-01-03", "14:30", "near"), ("确认报价", "2027-01-05", "", "near")])

    def test_english_steps_and_missing_years(self):
        item = task("- Me: Jan 5 confirm the quote\n- me: by December 29, 2026 pay\n1. Me: pick a name\n- AI: march on")
        self.assertEqual(board.asks(item), ["pick a name"])
        self.assertEqual([(row["text"], str(row["day"]), row["bucket"]) for row in board.todos([item], TODAY)],
                         [("pay", "2026-12-29", "overdue"), ("confirm the quote", "2027-01-05", "near")])
        self.assertEqual(str(board.steps(task("- 我：12 月 20 日前交"))[0]["day"]), "2026-12-20")

    def test_completed_cards_and_plain_paragraphs_ask_nothing(self):
        self.assertEqual(board.steps(task("- 我：定听众", status="completed")), [])
        self.assertEqual(board.asks(task("核对资料，再调整。")), [])
        self.assertEqual(board.todos([task("13 月 40 日核对")], TODAY), [])

    def test_matters_and_aim_come_from_the_project_card(self):
        self.assertEqual([item["id"] for item in board.matters(CARD)], ["spring", "old"])
        self.assertEqual(board.aim(CARD), "一句话。")
        english = "## What It Should Become\n\nOne line.\n\n## Workstreams\n\n| ID | Workstream | When | Area | Done when | Closed |\n|---|---|---|---|---|---|\n| a | First | | | Done | |\n"
        self.assertEqual((board.matters(english)[0]["name"], board.aim(english)), ("First", "One line."))
        self.assertEqual(board.matters("# 没有\n"), [])


class BoardPageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workspace = Workspace(Path(self.temp.name) / "Ember")

    def test_a_fresh_workspace_offers_two_ways_to_begin(self):
        self.workspace.initialize()
        self.workspace.create_project({"id": "ember", "name": "余烬", "kind": "system"})
        self.workspace.create_task({"title": "余烬首次使用", "project": "ember", "goal": "装好"})
        markup = pages.render_home(self.workspace.snapshot())
        self.assertIn("让 AI 看看我手头的事", markup)
        self.assertIn("data-new-project", markup)
        for empty in ("等你定</b>", "近期待办</b>", "在做的事项</b>", "最近做完的", "很久没动的"):
            self.assertNotIn(empty, markup)
        self.workspace.create_task({"title": "第一件事", "goal": "做"})
        self.assertNotIn("让 AI 看看我手头的事", pages.render_home(self.workspace.snapshot()))

    def test_home_lists_what_waits_what_is_dated_and_what_is_open(self):
        self.workspace.initialize(example=True)
        quote = next(item for item in self.workspace.snapshot()["tasks"] if item["id"] == "pricing-template")
        self.workspace.update_task(quote["id"], {"next": f"- 我：{date.today().isoformat()} 发新报价"})
        page = pages.home_board_data(self.workspace.snapshot())
        self.assertEqual({card["id"] for card in page["waiting"]}, {"autumn-plan", "activity-review", "talk-outline"})
        self.assertEqual([(item["text"], item["label"], item["href"]) for item in page["todos"]], [("发新报价", "今天", "#task/pricing-template")])
        self.assertEqual([item["name"] for item in page["matters"]], ["秋季新一轮", "活动复盘", "报价说清楚"])
        self.assertIsNone(page["start"])
        with patch.object(pages, "_today", return_value=date(2030, 1, 1)):
            self.assertTrue(pages.home_board_data(self.workspace.snapshot())["todos"][0]["overdue"])

    def test_project_page_groups_cards_and_shows_the_description(self):
        self.workspace.initialize(example=True)
        page = pages.project_board_data(self.workspace.snapshot(), "chenyu")
        self.assertEqual([(item["name"], [card["id"] for card in item["open"]]) for item in page["groups"][0]["matters"]],
                         [("秋季新一轮", ["autumn-assets", "autumn-plan"]), ("活动复盘", ["activity-review"])])
        self.assertEqual([card["id"] for card in page["other"]["open"]], ["chenyu-line"])
        self.assertIn("老顾客", page["aim"])
        markup = pages.render_project(self.workspace.snapshot(), "chenyu")["html"]
        self.assertIn('action="/actions/maintain-project-intro"', markup)
        self.assertIn('id="matter-autumn"', markup)

    def test_search_reaches_matters_cards_and_projects(self):
        self.workspace.initialize(example=True)
        found = pages.board_search(self.workspace.snapshot(), "秋季 方案")
        self.assertIn('href="#project/chenyu/autumn"', found)
        self.assertIn('href="#task/autumn-plan"', found)
        self.assertIn("没有找到", pages.board_search(self.workspace.snapshot(), "没有这回事"))
        self.assertEqual(pages.board_search(self.workspace.snapshot(), " "), "")

    def test_only_a_listed_matter_can_be_recorded(self):
        self.workspace.initialize(example=True)
        created = self.workspace.create_task({"title": "补拍", "project": "chenyu", "goal": "补拍", "matter": "autumn"})["id"]
        get = lambda: next(item for item in self.workspace.snapshot()["tasks"] if item["id"] == created)["matter"]
        self.assertEqual(get(), "autumn")
        with self.assertRaisesRegex(WorkspaceError, "autumn（秋季新一轮）"):
            self.workspace.update_task(created, {"matter": "winter"})
        self.workspace.update_task(created, {"matter": ""})
        self.assertEqual(get(), "")
        with self.assertRaises(WorkspaceError):
            self.workspace.create_task({"title": "独立", "goal": "做", "matter": "autumn"})

    def test_prompts_are_fixed_and_never_create_anything(self):
        for language in ("zh", "en"):
            workspace = Workspace(Path(self.temp.name) / f"Ember-{language}", language=language)
            workspace.initialize(example=True)
            before = workspace.snapshot()
            texts = [workspace.build_start_context({})["text"], workspace.build_project_context({"request": "Reading club"})["text"],
                     workspace.build_project_context({})["text"], workspace.build_intro_context({"project_id": "chenyu"})["text"],
                     workspace.build_context({"request": "Go", "project_id": "chenyu", "matter": "autumn", "page": "project"})["text"]]
            self.assertEqual(workspace.snapshot(), before)
            self.assertIn("> Reading club", texts[1])
            self.assertIn("`matter`", texts[4])
            if language == "en":
                for text in texts:
                    self.assertNotRegex(text, r"[一-鿿]")
        with self.assertRaises(WorkspaceError):
            workspace.build_context({"request": "Go", "project_id": "chenyu", "matter": "gone", "page": "project"})


if __name__ == "__main__":
    unittest.main()
