"""建立本機示範資料。任何資料衝突都會回滾整次交易。"""
import os
import random
from datetime import date, timedelta
from getpass import getpass
from pathlib import Path

import psycopg

HERE = Path(__file__).resolve().parent
SCHEMA = (HERE / "001_staff.sql").read_text(encoding="utf-8")
REPORT = (HERE / "headcount.sql").read_text(encoding="utf-8")
# 固定編號避免調整清單順序時改變部門身分。
PLAN = [
    (1, "人力資源部", 8, "人資專員"),
    (2, "資訊部", 8, "資訊工程師"),
    (3, "財務部", 6, "會計專員"),
    (4, "業務部", 15, "業務專員"),
    (5, "採購部", 8, "採購專員"),
    (6, "倉儲部", 10, "倉管員"),
    (7, "生產部", 75, "技術員"),
    (8, "品質管理部", 20, "品管員"),
]


def connect() -> psycopg.Connection:
    """僅連本機專題資料庫，未配置密碼時隱藏輸入。"""
    secret = Path(os.environ.get(
        "ENTERPRISE_PASSWORD_FILE",
        HERE.parents[1] / "EnterpriseLocal" / "enterprise_app.txt",
    ))
    password = secret.read_text().strip() if secret.is_file() else getpass("密碼：")
    return psycopg.connect(
        host="127.0.0.1", port=5432, user="enterprise_app",
        dbname="enterprise_ai", password=password, connect_timeout=5,
    )


def generate() -> list[tuple]:
    """以固定種子生成虛構姓名，所有業務員在 2024 年訂單前到職。"""
    rng = random.Random(20261214)
    names = [s + a + b for s in "陳林黃張李王吳劉蔡楊"
             for a in "志佳怡宇家俊雅冠" for b in "安婷翔萱哲文豪涵"]
    rng.shuffle(names)
    rows = []
    for dept, _, count, role in PLAN:
        for i in range(count):
            hired = date(2016, 1, 1) + timedelta(days=rng.randrange(2922))
            rows.append((dept * 1000 + i + 1, names.pop(), dept,
                         "部門主管" if i == 0 else role, hired, "在職"))
    return rows


def install(conn: psycopg.Connection) -> None:
    """空表才寫入，既有資料須與種子完全一致才能視為已完成。"""
    with conn.transaction():
        conn.execute(SCHEMA)
        conn.execute("LOCK TABLE departments, employees IN SHARE ROW EXCLUSIVE MODE")
        departments = [(key, name) for key, name, _, _ in PLAN]
        staff = generate()
        existing = conn.execute(
            "SELECT department_id, department_name FROM departments ORDER BY 1"
        ).fetchall()
        people = conn.execute(
            "SELECT employee_id, employee_name, department_id, position, "
            "hire_date, status FROM employees ORDER BY 1"
        ).fetchall()
        if existing or people:
            if existing != departments or people != staff:
                raise ValueError("已有不同資料，已停止匯入，請核對現況。")
            return

        # 先寫部門，才能讓每位員工的外鍵指向有效的部門。
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO departments (department_id, department_name) "
                "VALUES (%s, %s)", departments,
            )
            cur.executemany(
                "INSERT INTO employees (employee_id, employee_name, department_id, "
                "position, hire_date, status) VALUES (%s,%s,%s,%s,%s,%s)", staff,
            )


if __name__ == "__main__":
    try:
        with connect() as db:
            db.execute("SET LOCAL search_path TO public")
            install(db)
            result = db.execute(REPORT).fetchall()
            if result != [(name, n) for _, name, n, _ in PLAN]:
                raise ValueError("人數驗收失敗，已取消交易。")
        for department, total in result:
            print(department, total)
        print("合計", sum(n for _, n in result))
    except (ValueError, psycopg.Error) as error:
        raise SystemExit(f"匯入失敗，請檢查連線與資料。{error}") from None
