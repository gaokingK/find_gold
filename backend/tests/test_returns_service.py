from decimal import Decimal, ROUND_HALF_UP

from app.db import get_connection
from app.services.position_snapshot import calculate_position_snapshots
from app.services.return_calculation import (
    calculate_position_returns,
    calculate_return_metrics,
    calculate_total_returns,
)
from app.utils.snapshot_data import get_nav_on_date_map
from factories import create_fund, create_nav_history


MONEY = Decimal("0.0001")
RATE = Decimal("0.000001")

RETURN_DATE = "2026-01-31"
MISSTING_NAV_DATE = "2026-02-01"


def assert_number(actual, expected, exp=MONEY):
    assert actual is not None, "期望是数值， 实际是None"
    assert actual.quantize(exp, rounding=ROUND_HALF_UP) == Decimal(
        str(expected)
    ).quantize(exp, rounding=ROUND_HALF_UP)


def assert_null(actual):
    assert actual is None, f"期望是None, 实际是{actual}"


def test_calculate_return_metrics_with_positive_cost():
    result = calculate_return_metrics(Decimal("100"), Decimal("120"))

    assert_number(result["profit_amount"], "20")
    assert_number(result["return_rate"], "0.2", RATE)


def test_calculate_return_metrics_with_zero_cost():
    result = calculate_return_metrics(Decimal("0"), Decimal("120"))

    assert_number(result["profit_amount"], "120")
    assert_null(result["return_rate"])


def test_calculate_return_metrics_with_negative_cost():
    result = calculate_return_metrics(Decimal("-30"), Decimal("120"))

    assert_number(result["profit_amount"], "150")
    assert_null(result["return_rate"])


def test_calculate_return_metrics_with_without_market_value():
    result = calculate_return_metrics(Decimal("100"), None)

    assert_null(result["profit_amount"])
    assert_null(result["return_rate"])


def _position(fund_id, shares, cost_amount):
    return {
        "fund_id": fund_id,
        "fund_name": "测试基金",
        "fund_code": "TEST0001",
        "shares": Decimal(str(shares)),
        "cost_amount": Decimal(str(cost_amount)),
    }


def test_calculate_position_returns_missing_nav_returns_null():
    position = [_position(1, "10000", "20000")]
    results = calculate_position_returns(position, {})

    item = results[0]

    assert_number(item["shares"], "10000")
    assert_number(item["cost_amount"], "20000")

    assert_null(item["market_value"])
    assert_null(item["profit_amount"])
    assert_null(item["nav_date"])
    assert_null(item["market_value"])
    assert_null(item["return_rate"])


def test_calculate_position_returns_zero_cost_keeps_numbers():
    positions = [_position(1, "1000", "0")]
    nav_map = {1: {"fund_id": 1, "nav_date": RETURN_DATE, "nav": Decimal("2.5")}}
    results = calculate_position_returns(positions, nav_map)

    item = results[0]

    assert_number(item["market_value"], "2500")
    assert_number(item["profit_amount"], "2500")

    assert_null(item["return_rate"])


def test_calculate_position_returns_negative_cost_not_truncated():
    positions = [_position(1, "-500", "-500")]
    nav_map = {1: {"fund_id": 1, "nav_date": RETURN_DATE, "nav": Decimal("2.5")}}
    results = calculate_position_returns(positions, nav_map)

    item = results[0]

    assert_number(item["shares"], "-500")
    assert_number(item["cost_amount"], "-500")

    assert_number(item["market_value"], "-1250")
    assert_number(item["profit_amount"], "-750")
    assert_null(item["return_rate"])


def test_calculate_total_returns_empty_items_returns_zero():
    result = calculate_total_returns([])

    assert_number(result["total_cost_amount"], "0")
    assert_number(result["total_market_value"], "0")
    assert_number(result["profit_amount"], "0")
    assert_null(result["return_rate"])


def test_calculate_total_returns_all_missing_nav_never_returns_zero():
    items = [
        {"cost_amount": Decimal("100"), "market_value": None},
        {"cost_amount": Decimal("50"), "market_value": None},
    ]
    result = calculate_total_returns(items)

    assert result["total_market_value"] is None
    assert result["total_market_value"] != 0
    assert_null(result["total_market_value"])
    assert_null(result["profit_amount"])
    assert_null(result["return_rate"])

    assert_number(result["total_cost_amount"], "150")


def test_calculate_total_returns_partial_missing_nav_is_null():
    items = [
        {"cost_amount": Decimal("100"), "market_value": Decimal("120")},
        {"cost_amount": Decimal("50"), "market_value": None},
    ]
    result = calculate_total_returns(items)

    assert_null(result["total_market_value"])
    assert_null(result["profit_amount"])
    assert_null(result["return_rate"])
    assert_number(result["total_cost_amount"], "150")


def test_calculate_position_snapshots_uses_only_earliest_initial_position():
    fund_id = 1
    initial_positions = [
        {"id": 1, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "record_date": "2026-01-01", "shares": "1000", "cost_amount": "1000"},
        {"id": 2, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "record_date": "2026-01-05", "shares": "500", "cost_amount": "600"},
        {"id": 3, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "record_date": "2026-01-10", "shares": "200", "cost_amount": "300"},
    ]
    operations = [
        {"id": 1, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "operation_type": "buy", "operation_date": "2026-01-20",
         "shares": "100", "amount": "110"},
    ]
    results = calculate_position_snapshots(initial_positions, operations)

    item = results[0]

    assert_number(item["shares"], "1100")
    assert_number(item["cost_amount"], "1110")


def test_calculate_position_snapshots_same_day_operations_ordered_by_id():
    fund_id = 1
    initial_positions = [
        {"id": 1, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "record_date": "2026-01-01", "shares": "1000", "cost_amount": "1000"},
    ]
    operations = [
        {"id": 1, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "operation_type": "buy", "operation_date": "2026-01-10",
         "shares": "1000", "amount": "1200"},
        {"id": 2, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "operation_type": "sell", "operation_date": "2026-01-10",
         "shares": "500", "amount": "700"},
    ]
    results = calculate_position_snapshots(initial_positions, operations)

    item = results[0]

    assert_number(item["shares"], "1500")
    assert_number(item["cost_amount"], "1650")


def test_calculate_position_snapshots_dividend_cash_not_counted_in_profit():
    fund_id = 1
    initial_positions = [
        {"id": 1, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "record_date": "2026-01-01", "shares": "1000", "cost_amount": "1000"},
    ]
    operations = [
        {"id": 1, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "operation_type": "dividend_cash", "operation_date": "2026-01-15",
         "shares": "0", "amount": "120"},
    ]
    snapshots = calculate_position_snapshots(initial_positions, operations)
    item = snapshots[0]

    assert_number(item["shares"], "1000")
    assert_number(item["cost_amount"], "1000")
    assert_number(item["dividend_cash_amount"], "120")

    nav_map = {fund_id: {"fund_id": fund_id, "nav_date": RETURN_DATE, "nav": Decimal("2.5")}}
    returns = calculate_position_returns(snapshots, nav_map)

    assert_number(returns[0]["market_value"], "2500")
    assert_number(returns[0]["profit_amount"], "1500")
    assert_number(returns[0]["return_rate"], "1.5", RATE)


def test_calculate_position_snapshots_sell_when_shares_already_zero():
    fund_id = 1
    initial_positions = [
        {"id": 1, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "record_date": "2026-01-01", "shares": "1000", "cost_amount": "1000"},
    ]
    operations = [
        {"id": 1, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "operation_type": "sell", "operation_date": "2026-01-10",
         "shares": "1000", "amount": "1500"},
        {"id": 2, "fund_id": fund_id, "fund_name": "甲", "fund_code": "F001",
         "operation_type": "sell", "operation_date": "2026-01-20",
         "shares": "500", "amount": "750"},
    ]
    results = calculate_position_snapshots(initial_positions, operations)

    item = results[0]

    assert_number(item["shares"], "-500")
    assert_number(item["cost_amount"], "0")


def test_get_nav_on_date_map_only_matches_exact_date(client):
    fund= create_fund(client, name="净值查询基金", fund_code="RETSVC01")
    create_nav_history(client, fund["fund_id"], RETURN_DATE, "2.5000")

    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            nav_map = get_nav_on_date_map(cursor, [fund["fund_id"]], RETURN_DATE)

            assert fund["fund_id"] in nav_map
            assert_number(nav_map[fund["fund_id"]]["nav"], "2.5000")
            assert str(nav_map[fund["fund_id"]]["nav_date"]) == RETURN_DATE

            missing_map = get_nav_on_date_map(
                cursor, [fund["fund_id"]], MISSTING_NAV_DATE
            )

            assert missing_map == {}

            assert get_nav_on_date_map(cursor, [], RETURN_DATE) == {}
    finally:
        conn.close()

