"""本機營運介面只執行固定查詢，不接收 SQL。"""
from io import BytesIO
from pathlib import Path
import re

import xlsxwriter

from database.inventory import REPORT as LOW_STOCK
from database.orders import REPORTS
from database.staff import REPORT as HEADCOUNT

ROOT = Path(__file__).resolve().parents[1]


def documents() -> list[str]:
    """只取內部示範 SOP，不讀取 FAQ 或評測答案。"""
    paths = (ROOT / "knowledge_base/documents").glob("*/*-SOP-*.md")
    docs = []
    for path in sorted(paths):
        text = path.read_text(encoding="utf8").strip()
        if (re.fullmatch(r"[A-Z]{2}-SOP-\d{3}", path.stem)
                and text.startswith(f"# {path.stem}｜")
                and text.splitlines()[2].endswith("閱讀權限 employee")):
            docs.append(text)
    return docs


def query(db, stock_only: bool = False) -> dict:
    """使用同一個唯讀交易，避免總數和明細來自不同時間。"""
    db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    db.execute("SET LOCAL statement_timeout='5s'")
    db.execute("SET LOCAL search_path TO public")
    first, last = db.execute(
        "SELECT min(as_of_date), max(as_of_date) FROM inventory"
    ).fetchone()
    result = dict(stock=db.execute(LOW_STOCK).fetchall(), dates=[first, last])
    if stock_only:
        return result
    count, start, end = db.execute(
        "SELECT count(*), min(order_date), max(order_date) FROM orders"
    ).fetchone()
    result.update(
        people=db.execute(HEADCOUNT).fetchall(),
        months=[(day.strftime("%Y-%m"), n, float(amount))
                for day, n, amount in db.execute(REPORTS[0])],
        orders=count, period=[start, end],
    )
    return result


def workbook(rows: list) -> bytes:
    """即使無缺貨仍保留表頭。外部文字不可解讀為公式或網址。"""
    output = BytesIO()
    options = {"in_memory": True, "strings_to_formulas": False,
               "strings_to_urls": False}
    with xlsxwriter.Workbook(output, options) as book:
        sheet = book.add_worksheet("補貨清單")
        header = book.add_format({"bg_color": "#143653", "font_color": "white",
                                  "bold": True, "valign": "vcenter"})
        date_fmt = book.add_format({"num_format": "yyyy-mm-dd"})
        sheet.freeze_panes(1, 0)
        sheet.set_column(0, 6, 16)
        sheet.set_column(1, 2, 29)
        sheet.set_row(0, 26)
        sheet.write_row(0, 0, ["產品 ID", "商品與編號", "供應商", "現有量",
                               "安全量", "缺口（件）", "快照日期"], header)
        for i, row in enumerate(rows, 1):
            sheet.write_row(i, 0, row[:-1])
            sheet.write_datetime(i, 6, row[-1], date_fmt)
        sheet.autofilter(0, 0, len(rows), 6)
    return output.getvalue()
