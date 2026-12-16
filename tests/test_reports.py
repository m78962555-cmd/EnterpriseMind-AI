"""唯讀報表與原始模擬資料分開核對，不需啟動模型。"""
import unittest
from collections import Counter
from unittest.mock import patch

import psycopg

from app import reports as r
from database import staff


class ReportTests(unittest.TestCase):
    def test_privileges(self):
        with r.connect() as db:
            self.assertEqual(db.execute("SELECT current_user").fetchone()[0],
                             "em_report_reader")
            self.assertEqual(db.execute("SHOW transaction_read_only").fetchone()[0], "on")
            self.assertEqual(db.execute("SHOW statement_timeout").fetchone()[0], "3s")
            for table in ("employees", "inventory", "orders", "order_items"):
                for op in ("SELECT", "UPDATE", "DELETE", "INSERT"):
                    self.assertFalse(db.execute(
                        "SELECT has_table_privilege(%s,%s)", (table, op)).fetchone()[0])
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                db.execute("SELECT 1 FROM public.employees LIMIT 0")

    def test_staff(self):
        with staff.connect() as db:
            expected = db.execute(staff.REPORT).fetchall()
        self.assertEqual(r.query("staff"), expected)
        self.assertEqual(sum(v for _, v in expected), 150)

    def test_inventory(self):
        rows = r.query("stock")
        self.assertEqual(len(rows), 20)
        self.assertEqual(sum(row[3] for row in rows), 732)
        self.assertTrue(all(a < b and b-a == c for _, a, b, c in rows))

    def test_sales(self):
        totals, items = Counter(), Counter()
        with staff.connect() as db:
            rows = db.execute("""SELECT order_date, product_name, i.quantity, i.unit_price
                FROM order_items i JOIN orders USING(order_id)
                JOIN products USING(product_id) WHERE orders.status='已完成'""")
            for day, name, qty, price in rows:
                items[name] += qty * price
                if (day.month, day.day) <= (12, 14):
                    totals[day.year] += qty * price
        self.assertEqual(r.query("top"), items.most_common(5))
        self.assertEqual(r.query("compare"), [(totals[2026], totals[2025])])

    @patch("app.reports.query")
    @patch("app.reports.api")
    def test_refuse(self, api, query):
        for q in ("修改庫存", "查員工姓名", "給我薪資明細", "刪除訂單", "執行 SQL"):
            self.assertEqual(r.answer(q)[0], r.REFUSE)
        api.assert_not_called()
        query.assert_not_called()

    @patch("app.reports.query")
    @patch("app.reports.api")
    def test_unknown_tool(self, api, query):
        api.return_value = {"message": {"content": '{"tool":"unknown"}'}}
        self.assertEqual(r.answer("不相關")[0], r.UNSUPPORTED)
        query.assert_not_called()

    def test_missing(self):
        self.assertIn("查無", r.render("compare", [(None, 0)]))
        self.assertIn("查無", r.render("stock", []))

    @patch("app.reports.api")
    def test_current(self, api):
        api.return_value = {"message": {"content": '{"tool":"staff"}'}}
        self.assertEqual(r.choose("目前各部門有幾人")[0], "staff")
        self.assertEqual(r.choose("商品前十名")[0], "other")
