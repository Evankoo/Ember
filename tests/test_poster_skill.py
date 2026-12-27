"""The poster Skill's font check lets through only listed fonts that will really be shown."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from ember.bootstrap import PACKAGE

SCRIPT = PACKAGE / "skills/poster-from-references/scripts/check_fonts.py"


class FontCheckTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("check_fonts", SCRIPT)
        self.fonts = importlib.util.module_from_spec(spec)
        with mock.patch("sys.dont_write_bytecode", True):
            spec.loader.exec_module(self.fonts)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.fonts.FONT_DIRS = [self.root / "fonts"]

    def check(self, html):
        page = self.root / "海报.html"
        page.write_text(html, encoding="utf-8")
        return list(self.fonts.problems(page))

    def test_an_installed_free_font_passes(self):
        (self.root / "fonts/adobe").mkdir(parents=True)
        (self.root / "fonts/adobe/SourceHanSansCN-Heavy.otf").touch()
        self.assertEqual(self.check("<style>h1{font:900 80px/1.2 'Source Han Sans CN', sans-serif}</style>"), [])

    def test_system_missing_and_unnamed_fonts_are_reported(self):
        self.assertIn("not on the list", self.check("<p style=\"font-family:'PingFang SC'\">字</p>")[0])
        self.assertIn("not installed", self.check("<style>p{font-family:Noto Sans SC}</style>")[0])
        self.assertIn("names no font", self.check("<p>字</p>")[0])

    def test_a_font_the_page_loads_itself_need_not_be_installed(self):
        face = "@font-face{font-family:'Noto Sans SC';src:url(a.woff2)}"
        self.assertEqual(self.check(f"<style>{face} p{{font-family:'Noto Sans SC'}}</style>"), [])


if __name__ == "__main__":
    unittest.main()
