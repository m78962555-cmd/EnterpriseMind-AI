import unittest
from uuid import uuid4

from psycopg import errors, sql

from database.inventory import AS_OF, REPORT, install
from database.staff import connect


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)
        name = sql.Identifier("test_" + uuid4().hex)
        self.run_sql = self.db.execute
        self.run_sql(sql.SQL("CREATE SCHEMA {}").format(name))
        self.run_sql(sql.SQL("SET LOCAL search_path TO {}").format(name))
        install(self.db)

    def test_repeat_and_coverage(self):
        install(self.db)
        self.assertEqual(self.run_sql("""
            SELECT (SELECT count(*) FROM customers),
                   (SELECT count(*) FROM suppliers),
                   (SELECT count(*) FROM products),
                   (SELECT count(*) FROM inventory),
                   count(*) FROM products JOIN inventory USING(product_id)
        """).fetchone(), (100, 30, 100, 100, 100))

    def test_thresholds(self):
        report = self.run_sql(REPORT).fetchall()
        self.assertEqual(sorted(r[0] for r in report), list(range(1, 101, 5)))
        for row in report:
            self.assertGreater(row[5], 0)
            self.assertEqual(row[5], row[4] - row[3])
            self.assertEqual(row[6], AS_OF)
        self.assertEqual(self.run_sql("""
            SELECT count(*) FILTER (WHERE stock_quantity = safety_stock),
                   count(*) FILTER (WHERE stock_quantity > safety_stock)
            FROM inventory
        """).fetchone(), (20, 60))

    def test_empty_report(self):
        self.run_sql("UPDATE inventory SET stock_quantity=safety_stock")
        cursor = self.run_sql(REPORT)
        self.assertEqual(cursor.fetchall(), [])
        self.assertEqual(len(cursor.description), 7)

    def test_invalid_data(self):
        cases = [
            ("UPDATE inventory SET stock_quantity=-1", errors.CheckViolation),
            ("UPDATE inventory SET safety_stock=-1", errors.CheckViolation),
            ("UPDATE products SET price=-1", errors.CheckViolation),
            ("UPDATE products SET supplier_id=999", errors.ForeignKeyViolation),
            ("UPDATE inventory SET product_id=999 WHERE product_id=1",
             errors.ForeignKeyViolation),
            ("INSERT INTO inventory SELECT * FROM inventory WHERE product_id=1",
             errors.UniqueViolation),
        ]
        for statement, error in cases:
            with self.subTest(statement=statement):
                with self.assertRaises(error), self.db.transaction():
                    self.run_sql(statement)

    def test_rollback_on_conflict(self):
        # 僅在本次交易的測試結構模擬缺表資料和人工修改。
        self.run_sql("DELETE FROM customers")
        self.run_sql("UPDATE inventory SET stock_quantity=7 WHERE product_id=1")
        with self.assertRaises(ValueError):
            install(self.db)
        self.assertEqual(self.run_sql("SELECT count(*) FROM customers").fetchone(), (0,))
        self.assertEqual(self.run_sql(
            "SELECT stock_quantity FROM inventory WHERE product_id=1"
        ).fetchone(), (7,))
