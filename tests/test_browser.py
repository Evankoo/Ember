"""Focused optional UI checks; install Playwright/Chromium for local execution."""

import hashlib
import json
import re
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from ember.server import LocalServer
from ember.store import Workspace

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipIf(sync_playwright is None, "Optional Playwright browser checks")
class SettingsBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.home = Path(cls.temp.name) / "machine-home"
        cls.workspace = Workspace(Path(cls.temp.name) / "workspace")
        cls.workspace.initialize(example=True)
        cls.server = LocalServer(cls.workspace, 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch()
        except Exception:
            cls.playwright.stop()
            cls.server.shutdown()
            cls.server.server_close()
            cls.thread.join()
            cls.temp.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    def setUp(self):
        offline = patch("ember.updates.fetch_latest", side_effect=OSError("offline"))
        offline.start()
        self.addCleanup(offline.stop)
        self.context = self.browser.new_context(viewport={"width": 1440, "height": 1000})
        self.addCleanup(self.context.close)
        self.context.add_init_script("""window.__copies=[]; Object.defineProperty(navigator,'clipboard',
            {value:{writeText:async text=>window.__copies.push(text)}});""")
        self.page = self.context.new_page()
        self.page.set_default_timeout(5000)
        self.errors, self.posts = [], []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("request", lambda request: self.posts.append((request.url, request.post_data_json)) if request.method == "POST" else None)
        self.original_files = self.workspace_bytes()
        self.native = [self.home / ".codex/config.toml", self.home / ".config/opencode/opencode.jsonc"]
        for path in self.native:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("invalid private model configuration: must stay untouched\n")

    def test_project_page_shows_registered_working_directories(self):
        location = str(Path(self.temp.name) / "code/chenyu-site")
        self.workspace.update_project_locations("chenyu", {"add": location})
        self.addCleanup(self.workspace.update_project_locations, "chenyu", {"remove": location})
        self.page.goto(self.base + "/#project/chenyu")
        self.page.locator('[data-board-tab="intro"]').click()
        # Registered after the card was written: shown once, beside the card's own entries.
        expect(self.page.locator(".project-entry-row code", has_text=location)).to_be_visible()
        expect(self.page.locator("#intro-timeline .bd-timeline li")).to_have_count(2)
        expect(self.page.locator(".project-entry-row")).to_have_count(2)
        self.page.goto(self.base + "/#project/studio")
        expect(self.page.locator("main h1")).to_contain_text("栖木")
        expect(self.page.locator(".project-entry-row")).to_have_count(1)
        self.assertEqual(self.errors, [])

    def test_task_page_fits_just_above_the_drawer_breakpoint(self):
        self.page.goto(self.base + "/#task/autumn-plan")
        expect(self.page.locator("main h1")).to_have_text("秋季内容方案")
        for width in (1181, 1200, 1215, 1240):
            self.page.set_viewport_size({"width": width, "height": 900})
            right = self.page.locator(".task-delivery-workspace").evaluate("e => e.getBoundingClientRect().right")
            self.assertLessEqual(right, width, width)
            self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), width)
        self.assert_untouched()

    def test_task_page_is_rendered_by_the_shared_template(self):
        self.page.goto(self.base + "/#task/autumn-plan")
        log = self.page.locator(".task-execution-log")
        expect(log.locator(".task-log-entry")).to_have_count(3)
        expect(log.locator(".task-log-entry").first.locator("time")).to_have_text("2026-09-18 12:00")
        expect(self.page.locator(".task-current-body h3").first).to_have_text("任务目标")
        expect(self.page.locator(".task-technical-info h3")).to_have_text("技术信息")
        expect(self.page.locator(".task-technical-summary")).to_contain_text("AI 工具 人工")
        expect(self.page.locator(".task-delivery-file .task-file-kind").first).to_have_text("MD")
        expect(self.page.locator(".task-file-preview .article h1, .task-file-preview .article h2").first).to_be_visible()
        expect(self.page.locator(".task-manage-menu")).to_have_count(0)
        expect(self.page.get_by_role("button", name="打开交付文件夹", exact=True)).to_be_enabled()
        self.page.set_viewport_size({"width": 390, "height": 900})
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        self.assert_untouched()

    def test_home_accepts_any_dropped_file_and_names_it_in_the_prompt(self):
        self.page.goto(self.base + "/#home")
        self.page.locator("#homeCommandInput").fill("按参考图改海报")
        transfer = self.page.evaluate_handle("""() => { const data = new DataTransfer();
            data.items.add(new File([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10, 1, 2, 3])], "参考图.png", { type: "image/png" }));
            data.items.add(new File(["# 要点\\n- 标题放大"], "要点.md", { type: "text/markdown" })); return data; }""")
        self.page.locator("#homeEntry").dispatch_event("drop", {"dataTransfer": transfer})
        chips = self.page.locator(".home-material-chip")
        expect(chips).to_have_count(2)
        expect(self.page.locator(".home-material-chip.error")).to_have_count(0)
        staged = sorted((self.workspace.path / ".ember/home-staging").glob("*/*"))
        self.assertEqual(sorted(path.name for path in staged), ["参考图.png", "要点.md"])
        self.page.locator("#homePromptLook").click()
        self.page.locator("#homePromptState.ready").wait_for()
        preview = self.page.locator("#homePromptPreview")
        expect(preview).to_contain_text("用户拖入的文件「参考图.png」（11 字节")
        expect(preview).to_contain_text("add_material(kind=input, staging_id=<暂存编号>)")
        expect(preview).to_contain_text("标题放大")
        self.assertEqual(self.errors, [])

    def test_home_requires_a_request_before_confirming(self):
        self.page.goto(self.base + "/#home")
        for value in ("", "   "):
            self.page.locator("#homeCommandInput").fill(value)
            self.page.locator("#homeConfirmOpen").click()
            expect(self.page.locator(".toast.show")).to_have_text("先写一句要做什么")
            self.assertFalse(self.page.locator("#homeConfirmDialog").evaluate("node => node.open"))
        self.page.locator("#homeCommandInput").fill("整理活动资料")
        expect(self.page.locator("#homeIntentHint")).to_contain_text("前往任务整理")
        self.page.locator("#homePromptLook").click()
        self.page.locator("#homePromptState.ready").wait_for()
        expect(self.page.locator("#homeTaskInput")).to_have_value("整理活动资料")
        self.page.locator("#homeTaskInput").fill("改过的任务")
        self.page.locator("#homeTaskReset").click()
        expect(self.page.locator("#homeTaskInput")).to_have_value("整理活动资料")
        expect(self.page.locator("#homePromptPreview")).to_contain_text("能做和不能做")
        expect(self.page.locator('input[name="route_mode"][value="continue"]')).to_be_disabled()
        self.page.locator("#homeConfirmBack").click()
        self.assertFalse(self.page.locator("#homeConfirmDialog").evaluate("node => node.open"))
        self.assert_untouched()

    def test_delivery_folder_button_is_explicit_and_absent_without_a_folder(self):
        for width in (1440, 1000, 390):
            self.page.set_viewport_size({"width": width, "height": 900})
            self.page.goto(self.base + "/#task/activity-review")
            button = self.page.get_by_role("button", name="打开交付文件夹", exact=True)
            expect(self.page.locator(".task-current-head")).to_be_visible()
            expect(button).to_have_count(0)
            expect(self.page.get_by_text("尚无交付文件夹")).to_have_count(0)
            self.assertFalse(any(url.endswith("/api/reveal") for url, _ in self.posts))
            self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        self.page.set_viewport_size({"width": 1440, "height": 900})
        self.page.goto(self.base + "/#task/autumn-plan")
        with patch("ember.server.subprocess.run") as run:
            run.return_value.returncode = 0
            self.page.get_by_role("button", name="打开交付文件夹", exact=True).click()
            expect(self.page.locator(".toast.show")).to_have_text("已打开文件夹。")
            self.assertEqual(Path(run.call_args.args[0][-1]), self.workspace.docs / "交付/autumn-plan")
        self.assert_untouched()

    def test_task_page_previews_files_and_opens_the_drawer_when_narrow(self):
        self.page.goto(self.base + "/#task/autumn-plan")
        expect(self.page.locator("#taskFilePreviewTitle")).to_have_text("秋季内容方案V0.2草稿.md")
        expect(self.page.locator("#taskFilePreviewActions")).to_contain_text("在 Finder 中显示")
        expect(self.page.locator("#taskDeliveryCount")).to_contain_text("个文件")
        self.page.locator("#taskDeliveryFiles [data-task-file-check]").first.check()
        expect(self.page.locator("#taskFileSelectionStatus")).to_have_text("已选 1 个文件")
        expect(self.page.locator("[data-task-continue-form] input[name=selection]")).to_have_count(1)
        self.page.locator("#taskInputTab").click()
        first = self.page.locator(".task-input-row .task-input-name").first
        name = first.inner_text()
        first.click()
        expect(self.page.locator("#taskFilePreviewTitle")).to_have_text(name)
        expect(self.page.locator("#taskFilePreviewActions")).not_to_contain_text("下载到本机")
        divider = self.page.locator("#taskDetailDivider")
        divider.focus()
        before = int(divider.get_attribute("aria-valuenow"))
        self.page.keyboard.press("ArrowDown")
        self.assertEqual(int(divider.get_attribute("aria-valuenow")), min(before + 20, int(divider.get_attribute("aria-valuemax"))))
        self.page.set_viewport_size({"width": 1000, "height": 900})
        expect(self.page.locator("#taskMaterialToggle")).to_be_visible()
        self.page.locator("#taskMaterialToggle").click()
        expect(self.page.locator("#taskDeliveryWorkspace")).to_have_class(re.compile("is-open"))
        expect(self.page.locator(".task-continue-actions [data-task-continue-form]")).to_have_count(1)
        self.page.keyboard.press("Escape")
        expect(self.page.locator("#taskDeliveryWorkspace")).not_to_have_class(re.compile("is-open"))
        expect(self.page.locator(".task-current-heading-tools [data-task-continue-form]")).to_have_count(1)
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        self.assert_untouched()

    def test_task_continue_shows_the_prompt_and_copies_the_edited_task(self):
        self.page.goto(self.base + "/#task/autumn-plan")
        self.page.locator("[data-task-continue-form] [data-execution-confirm-trigger]").click()
        dialog = self.page.locator("#executionConfirmDialog")
        expect(dialog).to_have_attribute("open", "")
        expect(self.page.locator("#executionConfirmFixed")).to_contain_text("能做和不能做")
        expect(self.page.locator("#executionConfirmAction")).to_have_text("继续 · 秋季内容方案")
        self.page.locator("#executionTaskInput").fill("只核对资料，不要修改。")
        self.page.locator("#executionConfirmCopy").click()
        expect(self.page.locator(".toast.show")).to_contain_text("提示词已复制")
        copied = self.page.evaluate("window.__copies")[-1]
        self.assertTrue(copied.startswith("## 余烬 · Ember 共享任务提示\n\n### 任务\n\n只核对资料，不要修改。\n\n### 上下文"))
        self.assertIn("本轮路由：继续所选任务", copied)
        self.assertFalse(dialog.evaluate("node => node.open"))
        self.assert_untouched()

    def test_home_copies_at_once_and_settings_registers_no_ai_tool(self):
        self.page.goto(self.base + "/#home")
        self.page.locator("#homeCommandInput").fill("请整理当前任务，不要发布或完成它。")
        self.page.locator("#homeConfirmOpen").click()
        self.page.wait_for_function("()=>window.__copies.length === 1")
        self.assertFalse(self.page.locator("#homeConfirmDialog").is_visible())
        self.preview()
        self.page.locator("#homePromptCopy").click()
        self.page.wait_for_function("()=>window.__copies.length === 2")
        copies = self.page.evaluate("window.__copies")
        self.assertEqual(copies[0], copies[1])
        self.assertTrue(copies[0].startswith("## 余烬 · Ember 共享任务提示\n\n### 任务\n\n请整理当前任务"))
        for width in (1440, 1000, 390):
            self.page.set_viewport_size({"width": width, "height": 900})
            self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
            self.assertTrue(self.page.locator("#homeConfirmOpen").is_visible())
        self.page.goto(self.base + "/#settings")
        self.page.locator("#skills").wait_for()
        self.assertEqual(self.page.locator("#execution, #executorSettingsForm").count(), 0)
        self.assertFalse(any("/api/executors/" in url for url, _ in self.posts))
        self.assert_untouched()

    def test_a_refused_clipboard_keeps_the_prompt_for_the_next_press(self):
        self.page.goto(self.base + "/#home")
        self.page.locator("#homeCommandInput").fill("复制失败时")
        self.page.evaluate("()=>{navigator.clipboard.writeText=async()=>{throw new Error('denied')};document.execCommand=()=>false}")
        self.page.locator("#homeConfirmOpen").click()
        expect(self.page.locator(".toast.show")).to_contain_text("没复制成功")
        self.page.evaluate("()=>{navigator.clipboard.writeText=async text=>window.__copies.push(text)}")
        self.page.locator("#homeConfirmOpen").click()
        self.page.wait_for_function("()=>window.__copies.length === 1")
        self.assert_untouched()

    def test_project_and_library_launchers_use_the_shared_confirmation(self):
        self.page.goto(self.base + "/#project/chenyu")
        self.page.locator(".bd-head-copy").first.click()
        self.page.wait_for_function("()=>window.__copies.length === 1")
        self.assertIn("项目归属：晨屿咖啡内容合作（chenyu）", self.page.evaluate("window.__copies[0]"))
        self.page.goto(self.base + "/#library")
        self.page.locator("#libraryMaterialList [data-material-check]").first.check()
        self.page.locator('[data-library-material-form="delivery"] [data-execution-confirm-trigger]').click()
        expect(self.page.locator("#executionConfirmScope")).to_have_text("所选资料 1 项")
        self.page.keyboard.press("Escape")
        self.page.locator("#libraryMaterialList [data-material-preview]").first.click()
        expect(self.page.locator("#libraryPreviewActions")).to_contain_text("在 Finder 中显示")
        expect(self.page.locator("#libraryMaterialPreview .article")).to_be_visible()
        self.page.locator('[data-library-kind="input"]').click()
        expect(self.page.locator("#libraryMaterialHeading")).to_have_text("输入资料")
        self.assertIn("material=input", self.page.url)
        self.page.keyboard.press("Escape")
        self.assert_untouched()

    def test_review_searches_previews_and_organizes_with_the_shared_confirmation(self):
        self.page.goto(self.base + "/#review")
        rows = self.page.locator("[data-organize-task]:visible")
        rows.first.wait_for()
        total = rows.count()
        self.page.locator("#organizeTaskSearch").fill("秋季")
        self.page.wait_for_function("() => document.querySelectorAll('[data-organize-task]:not([style*=\"none\"])').length < %d" % total)
        self.assertIn("q=", self.page.url)
        self.assertTrue(self.page.url.endswith("#review"))
        rows.first.locator("[data-organize-preview]").click()
        expect(self.page.locator("#organizationTaskPreviewTitle")).not_to_be_empty()
        expect(self.page.locator("#organizationTaskPreviewDetail")).to_have_attribute("href", re.compile("^#task/"))
        rows.nth(0).locator("input").check()
        rows.nth(1).locator("input").check()
        expect(self.page.locator("#organizeTaskCount")).to_have_text("已选 2 项")
        self.page.locator(".review-organize-trigger").click()
        expect(self.page.locator("#executionConfirmScope")).to_have_text("所选任务 2 项")
        expect(self.page.locator("#executionConfirmFixed")).to_contain_text("任务整理")
        self.page.keyboard.press("Escape")
        self.page.locator("[data-organization-report]").first.click()
        expect(self.page.locator("#organizationReportPreviewBody")).not_to_be_empty()
        self.assertEqual(self.page.locator("#createOrganizeTaskGroup").count(), 0)
        self.assert_untouched()

    def test_weekly_summary_hands_organizing_to_the_ai_and_stays_compact(self):
        self.page.goto(self.base + "/#review")
        summary = self.page.locator(".review-weekly-summary")
        expect(summary.locator(".weekly-state")).to_contain_text("九月末每周检视")
        expect(summary.locator(".weekly-action-label")).to_have_text("开始整理")
        expect(summary.locator("button")).to_have_count(1)
        summary.get_by_role("button", name="复制提示词：开始整理", exact=True).click()
        expect(self.page.locator("#executionConfirmScope")).to_have_text("未完成任务和最近 7 天更新的任务")
        expect(self.page.locator("#executionConfirmFixed")).to_contain_text("save_report")
        self.page.keyboard.press("Escape")
        self.page.set_viewport_size({"width": 390, "height": 900})
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        self.assert_untouched()

    def test_update_reminder_keeps_the_version_and_the_dialog_updates_in_place(self):
        newer = {"tag": "v99.0.0", "url": "https://github.com/Evankoo/Ember/releases/tag/v99.0.0",
                 "published_at": "2026-10-20", "notes": "<img src=x onerror=window.bad=1> 新功能"}
        current = re.compile(r"^v\d+\.\d+\.\d+ · 有更新$")
        # Installing and restarting are the server's job (test_updates); here they are answered at the network.
        installs = []
        def install(route):
            installs.append(route.request.post_data_json)
            route.fulfill(json={"ok": True, "data": {"previous": "0", "installed": "99.0.0", "source": "GitHub",
                                                     "skills_refreshed": True, "system_copies": {
                                                         "updated": ["SOUL.md"], "added": [], "skills_added": [], "unchanged": 9, "backup": "/b",
                                                         "kept": [{"path": "AGENTS.md", "official": "/x/AGENTS.md"}],
                                                         "prompt": {"text": "合并 AGENTS.md"}}}})
        self.page.route("**/api/update/install", install)
        self.page.route("**/api/health", lambda route: route.fulfill(json={"ok": True, "data": {"version": "99.0.0"}}))
        # Wherever the tests run, the program counts as installed in the system folder.
        with patch("ember.updates.fetch_latest", return_value=newer) as fetch, patch("ember.updates.program_outside", return_value=None):
            self.page.goto(self.base + "/#library")
            expect(self.page.locator("#update-button")).to_have_text(current)
            self.assertEqual(fetch.call_count, 1)
            self.page.reload()
            expect(self.page.locator("#update-button")).to_have_text(current)
            self.assertEqual(fetch.call_count, 1)
            self.page.locator("#update-button").click()
            expect(self.page.locator(".update-summary")).to_contain_text("发现新版本 99.0.0")
            expect(self.page.locator(".update-panel .form-actions button")).to_have_text(["更新", "暂不更新"])
            self.page.get_by_role("button", name="更新", exact=True).click()
            expect(self.page.locator("#update-feedback")).to_contain_text("已更新到 99.0.0", timeout=10000)
            expect(self.page.locator("#update-feedback")).to_contain_text("AGENTS.md")
            self.assertEqual(installs, [{"version": "99.0.0", "confirmation": True}])
            expect(self.page.get_by_role("button", name="刷新页面")).to_be_visible()
            expect(self.page.get_by_role("button", name="复制合并提示词")).to_be_visible()
        self.page.unroute("**/api/health")
        self.page.locator("#dialog-close").click()
        with patch("ember.updates.fetch_latest", side_effect=OSError("offline")):
            self.page.locator("#update-button").click()
            expect(self.page.locator(".update-summary")).to_contain_text("没能检查更新")
        self.assertFalse(self.page.evaluate("Boolean(window.bad)"))
        self.assert_untouched()

    def test_failed_update_offers_the_ai_prompt(self):
        newer = {"tag": "v99.0.0", "url": "https://github.com/Evankoo/Ember/releases/tag/v99.0.0", "published_at": "", "notes": ""}
        self.page.route("**/api/update/install", lambda route: route.fulfill(status=503, json={"ok": False, "error": "没能下载新版程序包。"}))
        with patch("ember.updates.fetch_latest", return_value=newer):
            self.page.goto(self.base + "/#library")
            self.page.locator("#update-button").click()
            self.page.get_by_role("button", name="更新", exact=True).click()
            expect(self.page.locator("#update-feedback")).to_contain_text("没能下载新版程序包")
            self.page.get_by_role("button", name="复制更新提示词").click()
            expect(self.page.locator("#update-feedback")).to_contain_text("已复制")
            self.assertIn("ember-init-99.0.0.zip", self.page.evaluate("window.__copies")[-1])
        self.assert_untouched()

    def test_a_check_older_than_an_hour_is_repeated(self):
        """A check made before a release must not hide that release for the rest of the day."""
        self.page.goto(self.base + "/#library")
        expect(self.page.locator("#update-button")).to_have_text(re.compile(r"^v\d+\.\d+\.\d+$"))
        version = self.page.locator("#update-button").text_content().lstrip("v")
        self.page.wait_for_function("() => localStorage.getItem('ember-update-check') !== null")  # the page's own first check
        self.page.evaluate("v => localStorage.setItem('ember-update-check', JSON.stringify({at: Date.now() - 61 * 60 * 1000, version: v, latest: ''}))", version)
        newer = {"tag": "v99.0.0", "url": "https://github.com/Evankoo/Ember/releases/tag/v99.0.0", "published_at": "", "notes": ""}
        with patch("ember.updates.fetch_latest", return_value=newer):
            self.page.reload()
            expect(self.page.locator("#update-button")).to_have_text(f"v{version} · 有更新")

    def test_version_stays_quiet_when_the_daily_check_fails(self):
        self.page.goto(self.base + "/#library")
        button = self.page.get_by_role("button", name="检查更新", exact=True)
        expect(button).to_have_text(re.compile(r"^v\d+\.\d+\.\d+$"))
        expect(self.page.locator(".version-update.has-update")).to_have_count(0)
        for _ in range(50):
            saved = self.page.evaluate("localStorage.getItem('ember-update-check')")
            if saved:
                break
            self.page.wait_for_timeout(100)
        self.assertEqual(json.loads(saved)["latest"], "")

    def test_sidebar_lists_projects_and_keeps_favorites(self):
        self.page.goto(self.base + "/#project/chenyu")
        favorites = self.page.locator("[data-sidebar-favorites] [data-sidebar-project]")
        expect(self.page.locator('.sidebar-section:not(.sidebar-favorites) [data-project-nav="chenyu"]')).to_have_attribute("aria-current", "page")
        expect(favorites).to_have_count(0)
        expect(self.page.locator(".sidebar-favorites-empty")).to_have_text("点击项目旁的星标收藏")
        self.page.locator('.sidebar-section:not(.sidebar-favorites) [data-sidebar-project="studio"] .sidebar-favorite-button').click()
        expect(favorites).to_have_count(1)
        expect(favorites.locator(".sidebar-favorite-button")).to_have_attribute("aria-pressed", "true")
        self.page.reload()
        expect(favorites).to_have_count(1)
        self.page.locator('[data-sidebar-favorites] [data-sidebar-project="studio"] .sidebar-favorite-button').click()
        expect(favorites).to_have_count(0)
        self.assertEqual(self.errors, [])
        self.assert_untouched()

    def test_projects_view_filters_and_drags_a_task_into_important(self):
        self.page.goto(self.base + "/#projects")
        cards = self.page.locator(".project-view-grid [data-project-card]:not(.hidden)")
        expect(cards).to_have_count(3)
        self.assertEqual(self.page.locator('.project-view-grid[data-card-sort="off"]').count(), 0)
        self.assertEqual(self.page.locator("#new-project-button").count(), 0)
        self.page.locator('[data-project-category-filter="c:工作室运营"]').click()
        expect(cards).to_have_count(1)
        expect(cards).to_have_attribute("data-project-card", "studio")
        # Leave and come back; wait for each page so the filter is checked on a freshly rendered view.
        self.page.goto(self.base + "/#review")
        expect(self.page.locator("#main-content h1")).to_have_text("任务整理")
        self.page.goto(self.base + "/#projects")
        expect(self.page.locator("#main-content h1")).to_have_text("项目视图")
        expect(cards).to_have_count(1)
        self.page.locator('[data-project-category-filter="all"]').click()
        expect(cards).to_have_count(3)
        self.addCleanup(lambda: self.workspace.set_important("autumn-assets", {"important": False, "revision": self.workspace.snapshot()["revision"]}))
        # Drag events sent directly: native drag-and-drop is unreliable in headless Chromium on Linux.
        transfer = self.page.evaluate_handle("() => new DataTransfer()")
        target = self.page.locator('[data-project="chenyu"][data-board-column="important"]')
        self.page.locator('[data-project="chenyu"][data-board-column="active"] [data-task-id="autumn-assets"]').dispatch_event("dragstart", {"dataTransfer": transfer})
        target.dispatch_event("dragover", {"dataTransfer": transfer})
        target.dispatch_event("drop", {"dataTransfer": transfer})
        expect(self.page.locator('[data-project="chenyu"][data-board-column="important"] [data-task-id="autumn-assets"]')).to_be_visible()
        self.assertTrue(any(url.endswith("/api/tasks/autumn-assets/important") and body["important"] is True for url, body in self.posts))
        self.assertEqual(self.errors, [])

    def test_projects_view_drags_a_card_into_a_new_order(self):
        self.page.goto(self.base + "/#projects")
        slugs = lambda: self.page.locator(".project-view-grid [data-project-card]").evaluate_all("cards => cards.map(card => card.dataset.projectCard)")  # noqa: E731
        expect(self.page.locator(".project-view-grid [data-project-card]")).to_have_count(3)
        before = slugs()
        self.addCleanup(lambda: self.workspace.set_project_order({"order": before, "revision": self.workspace.snapshot()["revision"]}))
        start = self.page.locator(f'[data-project-card="{before[1]}"] .project-focus').bounding_box()
        top = self.page.locator(f'[data-project-card="{before[0]}"]').bounding_box()
        self.page.mouse.move(start["x"] + 20, start["y"] + 10)
        self.page.mouse.down()
        self.page.mouse.move(start["x"] + 20, start["y"] - 20, steps=4)
        self.page.mouse.move(top["x"] + 40, top["y"] + 10, steps=8)
        self.page.mouse.up()
        expected = [before[1], before[0], *before[2:]]
        expect(self.page.get_by_text("已保存，任务状态没变。")).to_be_visible()
        self.assertEqual(self.workspace.snapshot()["project_order"], expected)
        self.page.reload()
        expect(self.page.locator(".project-view-grid [data-project-card]").first).to_have_attribute("data-project-card", expected[0])
        self.assertEqual(slugs(), expected)
        self.assertEqual(self.errors, [])

    def test_project_page_filters_opens_a_card_and_lists_files(self):
        self.page.goto(self.base + "/#project/chenyu/review")
        self.assertTrue(self.page.locator("#matter-review").evaluate("node => node.open"))
        rows = self.page.locator(".bd-main .bd-card:visible")
        expect(rows).to_have_count(4)
        search = self.page.locator("#boardFilterInput")
        search.press_sequentially("秋季")
        expect(rows).to_have_count(3)
        search.fill("")
        self.page.locator('[data-board-filter="wait"]').click()
        expect(rows).to_have_count(2)
        self.page.locator('[data-board-filter="all"]').click()
        self.page.locator('[data-board-card="autumn-plan"]').click()
        peek = self.page.locator("[data-board-peek]")
        expect(peek).to_contain_text("定新品名称")
        peek.get_by_role("button", name="复制提示词").click()
        self.page.wait_for_function("()=>window.__copies.length === 1")
        self.assertIn("继续所选任务", self.page.evaluate("window.__copies[0]"))
        self.page.locator("#matter-autumn [data-board-copy]").click()
        self.page.wait_for_function("()=>window.__copies.length === 2")
        self.assertIn("所属事项：秋季新一轮（autumn）", self.page.evaluate("window.__copies[1]"))
        self.page.locator('[data-board-tab="files"]').click()
        expect(self.page.locator('[data-project-panel="materials"] .library-material-row').first).to_be_visible()
        self.page.locator('[data-board-tab="intro"]').click()
        self.page.locator(".bd-doc-tools [data-execution-confirm-trigger]").click()
        expect(self.page.locator("#executionConfirmFixed")).to_contain_text("我同意才动")
        self.page.keyboard.press("Escape")
        self.assertTrue(self.page.url.endswith("#project/chenyu/review"))
        self.assert_untouched()

    def test_home_search_and_the_link_to_every_card(self):
        self.page.goto(self.base + "/#home")
        self.page.locator("#boardSearchInput").fill("五月")
        expect(self.page.locator("#boardSearchResults a.bd-result").first).to_be_visible()
        self.page.goto(self.base + "/#home/all/%E4%BA%94%E6%9C%88")
        expect(self.page.locator("#taskOverviewSearch")).to_have_value("五月")
        expect(self.page.locator("#taskOverviewRows tr:visible", has_text="五月内容方案")).to_have_count(1)
        self.assert_untouched()

    def test_new_project_dialog_stages_files_and_copies_a_prompt(self):
        self.page.goto(self.base + "/#home")
        self.page.locator(".sidebar-group-add").click()
        dialog = self.page.locator("#newProjectDialog")
        dialog.locator("textarea").fill("虚构读书会")
        self.page.evaluate("()=>{const data=new DataTransfer();data.items.add(new File(['虚构'],'书单.md'));document.getElementById('newProjectDrop').dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:data}))}")
        self.page.locator(".new-project-file input").wait_for(state="attached")
        dialog.locator("[type=submit]").click()
        self.page.wait_for_function("()=>window.__copies.length === 1")
        copied = self.page.evaluate("window.__copies[0]")
        self.assertIn("> 虚构读书会", copied)
        self.assertIn("用户拖入的文件「书单.md」", copied)
        self.assertFalse(dialog.is_visible())
        self.assertEqual(len(self.workspace.snapshot()["projects"]), 2)
        self.workspace.clean_staging()

    def workspace_bytes(self):
        return {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                for root in (self.workspace.path, self.workspace.docs) for path in root.rglob("*") if path.is_file()}

    def preview(self):
        self.page.goto(self.base + "/#home")
        self.page.locator("#homeCommandInput").fill("请整理当前任务，不要发布或完成它。")
        self.page.locator("#homePromptLook").click()
        self.page.locator("#homePromptState.ready").wait_for()

    def assert_untouched(self):
        self.assertEqual(self.workspace_bytes(), self.original_files)
        for path in self.native:
            self.assertEqual(path.read_text(), "invalid private model configuration: must stay untouched\n")
        self.assertEqual(self.errors, [])

    def test_five_public_pages_and_retired_archive_route_on_desktop_and_mobile(self):
        routes = {'home': '首页', 'projects': '项目视图', 'review': '任务整理', 'library': '资料浏览', 'settings': '设置'}
        for width in (1440, 1024, 390):
            self.page.set_viewport_size({'width': width, 'height': 1000})
            for route, title in routes.items():
                self.page.goto(self.base + '/#' + route)
                self.page.locator('#main-content h1', has_text=title).wait_for()
                self.assertEqual(self.page.locator('[data-nav]').count(), 5)
                self.assertEqual(self.page.locator('a[href="#archive"]').count(), 0)
                self.assertEqual(self.page.locator('.archive-workspace').count(), 0)
                self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
            self.page.goto(self.base + '/#archive')
            self.page.locator('#main-content h1', has_text='页面不存在').wait_for()
            self.page.locator('#main-content a[href="#home"]').focus()
            self.page.keyboard.press('Enter')
            self.page.locator('#homeCommandForm').wait_for()
        self.assert_untouched()

    def test_empty_workspace_pages_have_no_archive_or_automatic_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Workspace(Path(temporary) / 'empty')
            workspace.initialize()
            before = {str(p.relative_to(workspace.path)): p.read_bytes() for p in workspace.path.rglob('*') if p.is_file()}
            server = LocalServer(workspace, 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for width in (1440, 390):
                    self.page.set_viewport_size({'width': width, 'height': 1000})
                    self.page.goto(f'http://127.0.0.1:{server.server_port}/#home')
                    expect(self.page.locator('#taskOverviewEmpty')).to_contain_text('还没有任务记录')
                    self.assertEqual(self.page.locator('#taskOverviewCount').inner_text(), '显示 0 / 0 条')
                    self.assertEqual(self.page.locator('a[href="#archive"]').count(), 0)
                    self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
                self.assertEqual(before, {str(p.relative_to(workspace.path)): p.read_bytes() for p in workspace.path.rglob('*') if p.is_file()})
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
        self.assert_untouched()

    def test_unavailable_workspace_is_an_explicit_error_not_a_blank_success(self):
        self.page.route('**/api/state', lambda route: route.fulfill(status=503, content_type='application/json',
                                                                  body=json.dumps({'ok': False, 'error': 'fixture workspace unavailable'})))
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 1000})
            self.page.goto(self.base + '/#home')
            self.page.locator('#main-content h1', has_text='工作区读取失败').wait_for()
            self.assertIn('fixture workspace unavailable', self.page.locator('#main-content').inner_text())
            self.assertIn('不会被覆盖', self.page.locator('#main-content').inner_text())
            self.assertEqual(self.page.locator('a[href="#archive"]').count(), 0)
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
        self.assert_untouched()

    def test_guided_installation_empty_then_daily_first_task_and_confirmed_removal(self):
        from urllib.request import Request, urlopen
        from ember import __version__
        from ember.onboarding import begin_installation, record_installation
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Workspace(Path(temporary) / 'new-data')
            workspace.initialize()
            app = workspace.path / 'app'
            app.mkdir()
            system = begin_installation(workspace, app_dir=app, executor='opencode')
            receipt = {**system, 'version': __version__, 'workspace': str(workspace.path),
                       'app_dir': str(app.resolve()), 'mode': 'empty', 'status': 'ready', 'stage': 'complete',
                       'checks': ['workspace-contract', 'persisted-workflow', 'loopback-health'],
                       'verification_workspace_cleaned': True, 'service_running': False}
            (app / 'installation.json').write_text(json.dumps(receipt))
            record_installation(workspace, receipt)
            self.assertEqual(workspace.snapshot()['tasks'], [])
            server = LocalServer(workspace, 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'

            def post(path, payload):
                request = Request(base + path, data=json.dumps(payload).encode(), method='POST',
                                  headers={'Content-Type': 'application/json', 'X-Ember-Token': server.csrf_token})
                with urlopen(request) as response:
                    return json.load(response)['data']

            try:
                self.page.goto(base + '/#home')
                expect(self.page.locator('#taskOverviewCount')).to_have_text('显示 0 / 0 条')
                first = post('/api/tasks', {'title': '余烬首次使用', 'project': 'ember',
                    'work_type': 'system', 'artifact_mode': 'none', 'executor': 'opencode',
                    'skills_used': ['ember-init', 'ember'], 'goal': '安装并完成新手实操'})
                post('/api/tasks/' + first['id'] + '/materials', {'kind': 'input', 'name': '安装记录.json',
                    'source_locator': 'ember-init:installation-receipt', 'content': json.dumps(receipt)})
                post('/api/tasks/' + first['id'], {'current': '真实对话已整理，等待用户检查任务卡。',
                     'next': '用户检查 OK 后再创建练习项目。', 'log_entry': '日常 Skill 创建第一张任务卡。'})
                for width in (1440, 390):
                    self.page.set_viewport_size({'width': width, 'height': 1000})
                    self.page.goto(base + '/#home')
                    self.page.reload()
                    self.page.locator('#taskOverviewRows', has_text='余烬首次使用').wait_for(state='attached')
                    self.page.locator('.bd-start').wait_for()
                    self.assertEqual(self.page.locator('#taskOverviewCount').text_content(), '显示 1 / 1 条')
                    self.page.goto(base + '/#task/' + first['id'])
                    self.page.locator('#main-content h1', has_text='余烬首次使用').wait_for()
                    self.assertIn('等待用户检查任务卡', self.page.locator('#main-content').inner_text())
                    self.page.goto(base + '/#settings')
                    # The Skill inventory starts collapsed behind 查看全部 and opens on demand.
                    self.page.locator('#compactSkillList .compact-skill-row').first.wait_for(state='attached')
                    self.assertFalse(self.page.locator('#compactSkillBrowser').evaluate('node => node.open'))
                    self.page.locator('#compactSkillBrowser > summary').click()
                    self.page.locator('#compactSkillList .compact-skill-row').first.wait_for()
                    self.assertEqual(self.page.locator('#compactSkillList .compact-skill-row strong').all_text_contents(),
                                     ['ember-init', 'ember', 'ember-project', 'ember-review', 'ember-report', 'ember-skill-authoring', 'poster-from-references'])
                self.assertEqual(workspace.snapshot()['tasks'][0]['status'], 'active')
                post('/api/projects', {'id': 'practice', 'name': '余烬练习项目', 'kind': 'project',
                    'description': '隔离测试中模拟用户确认的练习', 'overview': '# 余烬练习项目'})
                post('/api/tasks/' + first['id'], {'skills_used': ['ember-project'],
                    'current': '隔离测试模拟完成引导与最终确认。', 'log_entry': '测试夹具确认建项，模拟最终完成与移除确认。'})
                post('/api/tasks/' + first['id'] + '/complete', {'confirmation': True})
                post('/api/onboarding/remove-init-skill', {'task_id': first['id'], 'confirmation': True})
                for width in (1440, 390):
                    self.page.set_viewport_size({'width': width, 'height': 1000})
                    self.page.goto(base + '/#settings')
                    self.page.reload()
                    expect(self.page.locator('#compactSkillList .compact-skill-row')).to_have_count(6)
                    self.assertEqual(self.page.locator('#compactSkillList .compact-skill-row strong').all_text_contents(),
                                     ['ember', 'ember-project', 'ember-review', 'ember-report', 'ember-skill-authoring', 'poster-from-references'])
                    self.assertNotIn('三项基础 Skill', self.page.locator('#main-content').inner_text())
                    self.page.goto(base + '/#project/practice')
                    self.page.locator('#main-content h1', has_text='余烬练习项目').wait_for()
                    self.page.goto(base + '/#task/' + first['id'])
                    self.page.locator('#main-content h1', has_text='余烬首次使用').wait_for()
                    self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
                state = workspace.snapshot()
                self.assertEqual((len(state['projects']), len(state['tasks'])), (2, 1))
                self.assertEqual(state['tasks'][0]['status'], 'completed')
                self.assertFalse((workspace.path / '.agents/skills/ember-init').exists())
                self.assertFalse((workspace.path / '交付/正式交付' / first['id']).exists())
                self.assertTrue((app / 'installation-report.md').is_file())
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
        self.assert_untouched()
