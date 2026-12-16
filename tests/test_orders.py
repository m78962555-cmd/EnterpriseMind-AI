import unittest
from uuid import uuid4

from psycopg import errors, sql

from database import inventory, orders, staff


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.db = staff.connect()
        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)
        self.query = self.db.execute
        name = sql.Identifier("test_" + uuid4().hex)
        self.query(sql.SQL("CREATE SCHEMA {}").format(name))
        self.query(sql.SQL("SET LOCAL search_path TO {}").format(name))
        for module in (staff, inventory, orders):
            module.install(self.db)

    def test_repeat_and_dates(self):
        orders.install(self.db)
        self.assertEqual(self.query("""
            SELECT count(*), min(order_date), max(order_date),
                   count(*) FILTER (WHERE order_date < hire_date
                                    OR department_name <> '業務部')
            FROM orders JOIN employees USING(employee_id)
            JOIN departments USING(department_id)
        """).fetchone(), (3000, orders.START, orders.AS_OF, 0))
        self.assertEqual(self.query("""
            SELECT count(*) FROM (SELECT order_id FROM order_items GROUP BY order_id
                HAVING count(*)=3 AND count(DISTINCT product_id)=3) t
        """).fetchone(), (3000,))

    def test_constraints(self):
        for statement, error in [
            ("UPDATE orders SET customer_id=-1", errors.ForeignKeyViolation),
            ("UPDATE orders SET employee_id=-1", errors.ForeignKeyViolation),
            ("UPDATE order_items SET product_id=-1 WHERE item_id=1", errors.ForeignKeyViolation),
            ("UPDATE order_items SET order_id=-1 WHERE item_id=1", errors.ForeignKeyViolation),
            ("UPDATE order_items SET quantity=0", errors.CheckViolation),
            ("UPDATE order_items SET unit_price=-1", errors.CheckViolation),
            ("UPDATE orders SET status='未知'", errors.CheckViolation),
            ("INSERT INTO order_items SELECT 99999, order_id, product_id, 1, 1 "
             "FROM order_items LIMIT 1", errors.UniqueViolation),
        ]:
            with self.subTest(statement=statement):
                with self.assertRaises(error), self.db.transaction():
                    self.query(statement)

    def test_reports(self):
        months, products, people = [self.query(q).fetchall() for q in orders.REPORTS]
        self.assertEqual((len(months), len(products), len(people)), (36, 100, 15))
        done = self.query("SELECT count(*) FROM orders WHERE status='已完成'").fetchone()[0]
        self.assertEqual(sum(row[1] for row in months), done)
        self.assertEqual(sum(row[2] for row in people), done)
        self.assertEqual(products[0][3], max(row[3] for row in products))
        self.query("UPDATE products SET price=0")
        self.assertEqual(self.query(orders.REPORTS[1]).fetchall(), products)

    def test_no_completed_orders(self):
        self.query("UPDATE orders SET status='已取消' WHERE status='已完成'")
        for q in orders.REPORTS[:2]:
            self.assertFalse(self.query(q).fetchall())
        self.assertEqual(self.query(orders.REPORTS[2]).fetchall()[0][2:], (0, 0))

    def test_existing_data(self):
        self.query("UPDATE order_items SET quantity=101 WHERE item_id=1")
        with self.assertRaises(ValueError):
            orders.install(self.db)
        self.assertEqual(self.query(
            "SELECT quantity FROM order_items WHERE item_id=1"
        ).fetchone(), (101,))
