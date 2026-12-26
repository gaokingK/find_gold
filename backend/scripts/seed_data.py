"""
    export DB_NAME=fund_db
    python -m scripts.seed_data
"""
from datetime import date, timedelta
from decimal import Decimal

from app.config import DB_CONFIG
from app.db import get_connection


DEV_DB_NAME = "fund_db"


# 什么是演示基准日： 所有演示数据围统这一天设计，手工验证也用这一天查询
# 写成固定日期，不读取系统当前日期，否则数据会随真实时间飘逸
SEED_BASE_DATE = date(2026, 9, 30)
NAV_START_DATE = date(2026, 9, 1)
NAV_END_DATE = SEED_BASE_DATE


BLOGGERS = [
    {"id": 1, "name": "演示博主-稳健哥", "sector": "权益",
     "observe_start_date": date(2026, 1, 5)},
    {"id": 2, "name": "演示博主-进取姐", "sector": "医药",
     "observe_start_date": SEED_BASE_DATE - timedelta(days=12)},
    {"id": 3, "name": "演示博主-新兵弟弟", "sector": "债券",
     "observe_start_date": SEED_BASE_DATE},
]


FUNDS = [
    {"id": 101, "name": "演示成长混合A", "fund_code": "DEMO0001"},
    {"id": 102, "name": "演示价值混合A", "fund_code": "DEMO0002"},
    {"id": 103, "name": "演示医药混合A", "fund_code": "DEMO0003"},
    {"id": 104, "name": "演示债券混合A", "fund_code": "DEMO0004"},
]


INITIAL_POSITIONS = [
    {"id": 1, "blogger_id": 1, "fund_id": 101, "shares": Decimal("1000.0000"),
     "cost_amount": Decimal("10000.0"), "record_date": date(2026, 9, 1)},
    {"id": 2, "blogger_id": 1, "fund_id": 101, "shares": Decimal("500.0000"),
     "cost_amount": Decimal("6000.00"), "record_date": date(2026, 9, 15)},
    {"id": 3, "blogger_id": 1, "fund_id": 102, "shares": Decimal("2000.0000"),
     "cost_amount": Decimal("30000.00"), "record_date": date(2026, 9, 1)},
    {"id": 4, "blogger_id": 2, "fund_id": 103, "shares": Decimal("500.0000"),
     "cost_amount": Decimal("10000.00"), "record_date": date(2026, 9, 8)},
    {"id": 5, "blogger_id": 2, "fund_id": 104, "shares": Decimal("1000.0000"),
     "cost_amount": Decimal("12000.00"), "record_date": date(2026, 9, 8)},
]


OPERATIONS = [
    {"id": 1, "blogger_id": 1, "fund_id": 101, "operation_type": "buy",
     "operation_date": date(2026, 9, 10), "shares": Decimal("200.0000"),
     "amount": Decimal("2600.00"), "remark": "演示: 同日先买"},
    {"id": 2, "blogger_id": 1, "fund_id": 101, "operation_type": "sell",
     "operation_date": date(2026, 9, 10), "shares": Decimal("300.0000"),
     "amount": Decimal("3450.00"), "remark": "演示: 同日后买"},
    {"id": 3, "blogger_id": 1, "fund_id": 101, "operation_type": "dividend_cash",
     "operation_date": date(2026, 9, 20), "shares": Decimal("0.0000"),
     "amount": Decimal("500.00"), "remark": "演示：现金分红"},
    {"id": 4, "blogger_id": 1, "fund_id": 102, "operation_type": "buy",
     "operation_date": date(2026, 9, 12), "shares": Decimal("500.0000"),
     "amount": Decimal("7500.00"), "remark": "演示：加仓"},
    {"id": 5, "blogger_id": 1, "fund_id": 102, "operation_type": "sell",
     "operation_date": date(2026, 9, 26), "shares": Decimal("800.0000"),
     "amount": Decimal("12800.00"), "remark": "演示：减仓"},
    {"id": 6, "blogger_id": 2, "fund_id": 103, "operation_type": "sell",
     "operation_date": date(2026, 9, 19), "shares": Decimal("800.0000"),
     "amount": Decimal("16800.00"), "remark": "演示：超额卖出"},
    {"id": 7, "blogger_id": 2, "fund_id": 103, "operation_type": "sell",
     "operation_date": date(2026, 9, 26), "shares": Decimal("200.0000"),
     "amount": Decimal("4200.00"), "remark": "演示：负份额后再卖"},
    {"id": 8, "blogger_id": 2, "fund_id": 104, "operation_type": "dividend_cash",
     "operation_date": date(2026, 9, 15), "shares": Decimal("0.0000"),
     "amount": Decimal("300.00"), "remark": "演示：债券分红"},
]


NAV_SERIES = [
    {"fund_id": 101, "first_nav": Decimal("10.9600"),
     "step": Decimal("0.0100"), "end_date": NAV_END_DATE},
    {"fund_id": 102, "first_nav": Decimal("15.0500"),
     "step": Decimal("0.0500"), "end_date": NAV_END_DATE},
    {"fund_id": 103, "first_nav": Decimal("15.2000"),
     "step": Decimal("0.2000"), "end_date": NAV_END_DATE},
    {"fund_id": 104, "first_nav": Decimal("12.0200"),
     "step": Decimal("0.0100"), "end_date": date(2026, 9, 29)},
]


def build_nav_record(config):
    rows = []
    current_date = NAV_START_DATE

    index = 0

    while current_date <= config["end_date"]:
        rows.append({
            "fund_id": config["fund_id"],
            "nav_date": current_date,
            "nav": config["first_nav"] + config["step"] * index
        })
        current_date += timedelta(days=1)
        index += 1

    return rows


INSERT_BLOGGER_SQL = """
    INSERT INTO bloggers (id, name, sector, observe_start_date)
    VALUES (%s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE sector = VALUES(sector),
        observe_start_date = VALUES(observe_start_date)
"""


INSERT_FUND_SQL = """
    INSERT INTO funds (id, name, fund_code) VALUES (%s, %s, %s)
    ON DUPLICATE KEY UPDATE name = VALUES(name)
"""


INSERT_INITIAL_POSITIONS_SQL = """
    INSERT INTO initial_positions
        (id, blogger_id, fund_id, shares, cost_amount, record_date)
    VALUES (%s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE shares = VALUES(shares),
        cost_amount = VALUES(cost_amount)
"""


INSERT_OPERATION_SQL = """
    INSERT INTO operations
        (id, blogger_id, fund_id, operation_type, operation_date, shares, amount, remark)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE operation_type = VALUES(operation_type),
        operation_date = VALUES(operation_date), shares = VALUES(shares),
        amount = VALUES(amount), remark = VALUES(remark)
"""


INSERT_NAV_SQL = """
    INSERT INTO nav_history (fund_id, nav_date, nav) VALUES (%s, %s, %s)
    ON DUPLICATE KEY UPDATE nav = VALUES(nav)
"""


def insert_rows(cursor, sql, rows, keys, label):
    for row in rows:
        cursor.execute(sql, tuple(row[key] for key in keys))

    print(f"{label}: {len(rows)} 行已经写入")


def assert_development_database():
    current = DB_CONFIG.get("database")

    if current != DEV_DB_NAME:
        raise RuntimeError(
            f"seed脚本只允许写入 {DEV_DB_NAME}"
            f"当前配置是 {current},已经终止执行"
            f"请执行 export DB_NAME={DEV_DB_NAME}后重试"
        )


def main():
    assert_development_database()

    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT DATABASE() AS current_db")
            current_db = cursor.fetchone()["current_db"]

            if current_db != DEV_DB_NAME:
                raise RuntimeError(
                    f"拒绝写入数据库{current_db}, 只允许写入{DEV_DB_NAME}"
                )

            insert_rows(cursor, INSERT_BLOGGER_SQL, BLOGGERS,
                        ("id", "name", "sector", "observe_start_date"), "bloggers")
            insert_rows(cursor, INSERT_FUND_SQL, FUNDS,
                        ("id", "name", "fund_code"), "funds")
            insert_rows(cursor, INSERT_INITIAL_POSITIONS_SQL, INITIAL_POSITIONS,
                        ("id", "blogger_id", "fund_id", "shares", "cost_amount",
                         "record_date"), "initial_positions")
            insert_rows(cursor, INSERT_OPERATION_SQL, OPERATIONS,
                        ("id", "blogger_id", "fund_id", "operation_type",
                         "operation_date", "shares", "amount", "remark"),
                         "operations")
            nav_total = 0
            for config in NAV_SERIES:
                rows = build_nav_record(config)
                insert_rows(cursor, INSERT_NAV_SQL, rows, ("fund_id", "nav_date", "nav"),
                            f"nav_history fund_id={config['fund_id']}")
                nav_total += len(rows)
            print(f"nav_history: 合计 {nav_total}行已经写入")

        conn.commit()
    finally:
        conn.close()

    print(f"seed data 已经写入完成，目标数据库: {DEV_DB_NAME}")
    print(f"演示基准日: {SEED_BASE_DATE}")


if __name__ == "__main__":
    main()