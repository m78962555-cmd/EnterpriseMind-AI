"""建立可重現的訂單樣本，並比對三份報表。"""
from datetime import date, timedelta
from pathlib import Path
from random import Random

import psycopg

from .inventory import AS_OF
from .staff import connect

HERE = Path(__file__).resolve().parent
START = date(2024, 1, 1)
REPORTS = [
    (HERE / f"{name}.sql").read_text(encoding="utf-8")
    for name in ("monthly_sales", "top_products", "sales_team")
]


def generate(db: psycopg.Connection) -> tuple[list, list]:
    """先取得穩定排序的主檔，再按訂單日期篩選已到職的業務員。"""
    customers = db.execute("SELECT customer_id FROM customers ORDER BY 1").fetchall()
    team = db.execute("""
        SELECT employee_id, hire_date FROM employees JOIN departments USING (department_id)
        WHERE department_name='業務部' AND status='在職' ORDER BY 1
    """).fetchall()
    catalog = db.execute("SELECT product_id, price FROM products ORDER BY 1").fetchall()
    if not customers or len(catalog) < 3 or not team:
        raise ValueError("請先匯入人事及商品資料。")

    rng = Random(20261214)
    headers, lines = [], []
    days = (AS_OF - START).days
    # 涵蓋起訖日，近期訂單才有處理中的狀態。
    offsets = sorted([0, days] + [rng.randint(0, days) for _ in range(2998)])
    for key, offset in enumerate(offsets, 1):
        day = START + timedelta(days=offset)
        eligible = [person for person, hired in team if hired <= day]
        if not eligible:
            raise ValueError(f"{day} 無已到職的業務員。")
        status = "已取消" if key % 20 == 0 else "已完成"
        if days - offset < 7 and key % 2:
            status = "處理中"
        headers.append((key, rng.choice(customers)[0], rng.choice(eligible), day, status))
        # 抽樣不放回，成交價存於明細，後續調價不影響歷史金額。
        for product, price in rng.sample(catalog, 3):
            lines.append((len(lines) + 1, key, product, rng.randint(1, 50), price))
    return headers, lines


def install(db: psycopg.Connection) -> None:
    """僅寫入空白訂單表，資料不符時保留原值並中止。"""
    with db.transaction():
        db.execute((HERE / "003_orders.sql").read_text(encoding="utf-8"))
        db.execute("LOCK TABLE orders, order_items IN SHARE ROW EXCLUSIVE MODE")
        headers, lines = generate(db)
        for table, query, command, rows in [
            ("orders", "SELECT order_id, customer_id, employee_id, order_date, status "
             "FROM orders ORDER BY 1",
             "COPY orders (order_id, customer_id, employee_id, order_date, status) "
             "FROM STDIN", headers),
            ("order_items", "SELECT item_id, order_id, product_id, quantity, unit_price "
             "FROM order_items ORDER BY 1",
             "COPY order_items (item_id, order_id, product_id, quantity, unit_price) "
             "FROM STDIN", lines),
        ]:
            existing = db.execute(query).fetchall()
            if existing == rows:
                continue
            if existing:
                raise ValueError(f"{table} 資料已變動，停止匯入。")
            with db.cursor() as cursor, cursor.copy(command) as stream:
                for row in rows:
                    stream.write_row(row)
            if db.execute(query).fetchall() != rows:
                raise ValueError(f"{table} 回讀失敗。")

        # 以 Python 從原始樣本獨立計算，避免三份 SQL 犯同一種錯。
        done = {row[0] for row in headers if row[-1] == "已完成"}
        expected = sum(q * price for _, k, _, q, price in lines if k in done)
        for query in REPORTS:
            if sum(row[-1] for row in db.execute(query)) != expected:
                raise ValueError("報表金額不一致，取消交易。")


if __name__ == "__main__":
    try:
        with connect() as conn:
            conn.execute("SET LOCAL search_path TO public")
            install(conn)
            months = conn.execute(REPORTS[0]).fetchall()
        print("完成訂單", sum(m[1] for m in months), "營業額", sum(m[2] for m in months))
    except (ValueError, psycopg.Error) as error:
        raise SystemExit(f"請檢查主檔、連線及訂單資料。{error}") from None
