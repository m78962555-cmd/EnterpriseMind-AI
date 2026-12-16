"""執行 python -m database.inventory 建立模擬商品與庫存。"""
from datetime import date
from decimal import Decimal
from pathlib import Path
from random import Random

import psycopg
from psycopg import sql

from .staff import connect

HERE = Path(__file__).resolve().parent
SCHEMA = (HERE / "002_inventory.sql").read_text(encoding="utf-8")
REPORT = (HERE / "low_stock.sql").read_text(encoding="utf-8")
AS_OF = date(2026, 12, 14)


def generate() -> list[tuple[str, str, list[tuple]]]:
    """按外鍵順序產生四組固定資料，金額從整數分換算以避免浮點誤差。"""
    rng = Random(20261214)
    cities = ["新北市", "桃園市", "臺中市", "新竹市", "臺南市", "高雄市"]
    types = ["連接器", "固定座", "散熱片", "絕緣墊", "線束",
             "轉接板", "支架", "外殼", "扣件", "端子"]
    customers = [(i, f"模擬客戶{i:03d}科技", rng.choice(cities))
                 for i in range(1, 101)]
    suppliers = [(i, f"模擬供應商{i:02d}精密工業") for i in range(1, 31)]
    products, inventory = [], []
    for key in range(1, 101):
        name = f"{types[(key - 1) // 10]} EM-{key:03d}"
        price = Decimal(rng.randint(1200, 200000)) / 100
        products.append((key, (key - 1) % 30 + 1, name, price))

        # 每五項各安排一項低於、一項等於、三項高於安全量。
        limit = rng.randint(20, 120)
        if key % 5 == 1:
            stock = 0 if key == 1 else rng.randrange(limit)
        elif key % 5 == 2:
            stock = limit
        else:
            stock = limit + rng.randint(1, 150)
        inventory.append((key, stock, limit, AS_OF))
    return [
        ("customers", "customer_id company_name city", customers),
        ("suppliers", "supplier_id supplier_name", suppliers),
        ("products", "product_id supplier_id product_name price", products),
        ("inventory", "product_id stock_quantity safety_stock as_of_date", inventory),
    ]


def install(conn: psycopg.Connection) -> None:
    """整批匯入或回滾。遇到人工更新過的資料，保留現況。"""
    with conn.transaction():
        conn.execute(SCHEMA)
        conn.execute("LOCK TABLE customers, suppliers, products, inventory "
                     "IN SHARE ROW EXCLUSIVE MODE")
        for table, fields, rows in generate():
            columns = sql.SQL(", ").join(map(sql.Identifier, fields.split()))
            target = sql.Identifier(table)
            query = sql.SQL("SELECT {} FROM {} ORDER BY 1").format(columns, target)
            current = conn.execute(query).fetchall()
            if current == rows:
                continue
            if current:
                raise ValueError(f"{table} 已有不同資料，停止匯入。")
            markers = sql.SQL(", ").join([sql.Placeholder()] * len(rows[0]))
            insert = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                target, columns, markers
            )
            with conn.cursor() as cur:
                cur.executemany(insert, rows)
            if conn.execute(query).fetchall() != rows:
                raise ValueError(f"{table} 匯入結果不符，取消交易。")


if __name__ == "__main__":
    try:
        with connect() as db:
            db.execute("SET LOCAL search_path TO public")
            install(db)
            result = db.execute(REPORT).fetchall()
        print("低庫存品項", len(result), "合計缺口", sum(r[5] for r in result))
        for row in result[:3]:
            print(row[1], "缺口", row[5])
    except (ValueError, psycopg.Error) as error:
        raise SystemExit(f"請檢查資料或連線。{error}") from None
