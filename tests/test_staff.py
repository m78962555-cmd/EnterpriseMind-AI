import unittest

from database.staff import REPORT, connect, install
from psycopg import errors, sql
from uuid import uuid4


class StaffTests(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        # 測試專用結構不含 public，結束時連同資料全部回滾。
        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)
        schema = sql.Identifier("test_" + uuid4().hex)
        self.db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        self.db.execute(sql.SQL("SET LOCAL search_path TO {}").format(schema))
        install(self.db)

    def test_repeat(self):
        install(self.db)
        counts = self.db.execute(REPORT).fetchall()
        self.assertEqual([n for _, n in counts], [8, 8, 6, 15, 8, 10, 75, 20])
        self.assertEqual(self.db.execute("SELECT count(*) FROM employees").fetchone(), (150,))

    def test_unknown_department(self):
        with self.assertRaises(errors.ForeignKeyViolation):
            self.db.execute("UPDATE employees SET department_id=999 WHERE employee_id=1001")

    def test_empty(self):
        self.db.execute("INSERT INTO departments VALUES (9, '測試部')")
        self.assertEqual(self.db.execute(REPORT).fetchall()[-1], ("測試部", 0))

    def test_departure(self):
        self.db.execute("UPDATE employees SET status='離職' WHERE department_id=1")
        self.assertEqual(self.db.execute(REPORT).fetchone(), ("人力資源部", 0))

    def test_preserve(self):
        self.db.execute("UPDATE employees SET position='代理主管' WHERE employee_id=1001")
        with self.assertRaises(ValueError):
            install(self.db)
        self.assertEqual(self.db.execute(
            "SELECT position FROM employees WHERE employee_id=1001"
        ).fetchone(), ("代理主管",))

    def test_status(self):
        with self.assertRaises(errors.CheckViolation):
            self.db.execute("UPDATE employees SET status='其他' WHERE employee_id=1001")
