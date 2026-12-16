"""執行 python check_offline.py，驗證離線功能與作品集內容。"""
import re
import unittest
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
SUITES = ("chat", "evidence", "knowledge", "launch", "local_ai",
          "quality", "retrieval", "topics")


class PortfolioTests(unittest.TestCase):
    """確保讀者能從首頁找到展示檔與驗證程式。"""

    def test_links(self):
        for page in ("README.md", "DEMO.md", "SETUP.md", "TOPICS.md"):
            body = (ROOT / page).read_text("utf8")
            for link in re.findall(r"\]\(([^)]+)\)", body):
                if link.startswith(("https://", "http://", "#")):
                    continue
                target = (ROOT / link.partition("#")[0]).resolve()
                self.assertTrue(target.is_relative_to(ROOT) and target.is_file(), link)

    def test_slide_notes(self):
        with ZipFile(ROOT / "demo/EnterpriseMind.pptx") as deck:
            self.assertIsNone(deck.testzip())
            for i in range(1, 7):
                for folder, name in (("slides", "slide"), ("notesSlides", "notesSlide")):
                    xml = deck.read(f"ppt/{folder}/{name}{i}.xml")
                    self.assertTrue(ElementTree.fromstring(xml).findtext(".//{*}t"))

    def test_stock_example(self):
        with ZipFile(ROOT / "demo/Replenishment.xlsx") as book:
            self.assertIsNone(book.testzip())
            sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
        rows = sheet.findall(".//{*}row")[1:]
        self.assertEqual(len(rows), 20)
        total = 0
        for row in rows:
            qty, limit, gap = [int(c.findtext("{*}v")) for c in row.findall("{*}c")[3:6]]
            self.assertGreater(gap, 0)
            self.assertEqual(limit - qty, gap)
            total += gap
        self.assertEqual(total, 732)


def main() -> None:
    """明列測試檔，防止誤跑需要真實資料庫的整合測試。"""
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(PortfolioTests)
    for name in SUITES:
        tests = loader.discover(str(ROOT / "tests"), pattern=f"test_{name}.py")
        if not tests.countTestCases():
            raise RuntimeError(f"請確認測試檔 test_{name}.py")
        suite.addTests(tests)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
