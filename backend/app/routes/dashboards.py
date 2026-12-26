from datetime import date, timedelta
from decimal import Decimal

from flask import Blueprint, request

from app.db import get_connection
from app.services.position_snapshot import calculate_position_snapshots
from app.services.return_calculation import (
    calculate_position_returns,
    calculate_total_returns,
)
from app.utils.responses import success, error
from app.utils.snapshot_data import (
    get_initial_positions,
    get_nav_on_date_map,
    get_operations,
    parse_snapshot_date,
)
from app.utils.list_params import MAX_PAGE_SIZE


dashboard_bp = Blueprint("dashboards", __name__)


# 说明ZERO是decimal 后面调用的时候需要再进行decimal验证
# 【纠正】ZERO 是一个值为 0 的 Decimal 常量，不需要再做验证。它的用途有两个：作为累加的起点；代替空值参与计算。
# 原因：Decimal 不能直接和 None、int、float 相加，拿 0 当起点可以保证等号两边类型一致
ZERO = Decimal("0")


# 私有函数，验证value是否为None或者为decimal
# 【纠正】它不是验证，是转换：把各种类型的值统一变成 Decimal。None 变成 0；已经是 Decimal 的原样返回；
# 其余的（int、float、str）转成 Decimal。目的是保证后面做加法时两边都是 Decimal
def _to_decimal(value):
    if value is None:
        return ZERO

    if isinstance(value, Decimal):
        return value

    return Decimal(str(value))


# 私有函数，内部实现，别冲外面用，这个函数是为了解析value做四舍五入返回浮点数类型说明传了位数
# 【纠正】“别冲外面用”应为“别从外面用”。它做的是：None 原样返回 None；其他值转成浮点数并保留 places 位小数，用于输出给前端
# 【注意】这里用的是浮点数的舍入，nav_history.py 里用的是 Decimal 的四舍五入，两处规则不统一，边界数值可能显示不一样
def _to_number(value, places):
    if value is None:
        return None

    return round(float(value), places)


# 解析value值
# 【纠正】太笼统。它把传入的值转成正整数；布尔值、转不成数字的、0 和负数都返回 None（表示不合法）
# 【注意】这个函数在 nav_history.py 里也有一份完全相同的，属于重复代码，适合挪到公共工具里
def parse_positive_int(value):
    if isinstance(value, bool):
        return None

    try:
        result = int(value)
    except (TypeError, ValueError):
        return None

    if result <= 0:
        return None

    return result


# 内部函数，计算博主列表，返回日期是否在初始持仓、操作中的持仓快照
# 【纠正】它不算博主列表，也没有“是否在……中”的判断。它算的是：某一个博主在指定日期，每只基金各自的收益明细。
# 分三步：取初始持仓和截止到该日的操作记录；算出当时的持仓；取当日净值，算出每只基金的收益
def _load_blogger_return_items(cursor, blogger, return_date):
    initial_positions = get_initial_positions(
        cursor, 
        blogger["id"],
        return_date
    )
    operations = get_operations(
        cursor, 
        blogger["id"],
        return_date
    )
    position_items = calculate_position_snapshots(
        initial_positions,
        operations
    )

    if not position_items:
        return []

    fund_ids = [item["fund_id"] for item in position_items]
    nav_map = get_nav_on_date_map(
        cursor,
        fund_ids,
        return_date
    )

    return calculate_position_returns(
        position_items,
        nav_map
    )


# 处理Get请求，GET不解析body、不commit
# 【纠正】GET 请求没有请求体，参数只来自 URL 的查询参数
# 【补充】接口一：博主收益概览。GET /api/v1/dashboards/bloggers，
# 按日期列出每个博主的总成本、总市值、利润、收益率，以及全体博主的合计
@dashboard_bp.get("/api/v1/dashboards/bloggers")
def get_blogger_overview_dashboard():
    # 解析请求体，参数通过request.aggs.get获取return_date
    # 【纠正】两处不对：不是请求体，是 URL 查询参数；是 request.args，不是 aggs
    return_date = parse_snapshot_date(request.args.get("return_date"))

# 对参数进行校验，收益日期如果大于今天的情况
    # 【纠正】这一处检查的不是“大于今天”。return_date 为 None 表示没传或格式不对，返回“格式必须是 YYYY-MM-DD”；
    # “大于今天”是下面另一个 if
    if return_date is None:
        return error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=[
                {
                    "field": "return_date",
                    "message": "收益日期格式必须是 YYYY-MM-DD"
                }
            ],
            http_status=400
        )

    if return_date > date.today():
        return error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=[
                {
                    "field": "return_date",
                    "message": "收益日期不能晚于今天"
                }
            ],
            http_status=400
        )

# 通过函数get_connection获取数据库连接
    conn = get_connection() 

# 通过try-finally语句确保数据库连接在使用后关闭，避免了连接泄露
    try:
        # 使用with语句创建游标对象，执行SQL查询操作
        with conn.cursor() as cursor:
            # 游标执行SQL语句操作
            # 【纠正】没说做了什么：查出全部博主的 id 和名称，按 id 排序
            cursor.execute(
                "SELECT id, name FROM bloggers ORDER BY id"
            )
            # 游标获取所有查询结果
            bloggers = cursor.fetchall()

# 定义空列表，用于存储字典键
            # 【纠正】这里有两个列表，存的不是“字典键”：blogger_items 存每个博主的汇总数据；
            # all_return_items 存所有博主的全部基金收益明细，最后用来算全体博主的合计
            all_return_items = []
            blogger_items = []

# 对博主表进行遍历，目的是为了校验收益信息是否在内部函数_load_blogger...内
            # 【纠正】不是校验。遍历每一个博主，分别算出他在这个日期的收益明细
            for blogger in bloggers:
                return_items = _load_blogger_return_items(
                    cursor,
                    blogger,
                    return_date
                )

                if not return_items:
                    # 【补充】这个博主在这个日期没有任何持仓，跳过，不计入结果
                    continue

# 对博主表进行汇总，调用计算总收益函数里面的收益表作为数值参考
                # 【纠正】把这个博主所有基金的收益明细汇总成一组合计：总成本、总市值、利润、收益率
                blogger_summary = calculate_total_returns(return_items)

# 对所有收益列表进行扩展
                # 【纠正】意思接近，说法要准：把这个博主的所有明细并入总列表。用 extend 而不用 append，
                # 是因为 extend 把每个元素单独加进去，append 会把整个列表当成一个元素加进去
                all_return_items.extend(return_items)
                # 向博主条目里添加id,名称、基金数量、总成本金额、总市值、利润额、收益率等并说明保留小数位数
                blogger_items.append(
                    {
                        "blogger_id": blogger["id"],
                        "blogger_name": blogger["name"],
                        "fund_count": len(return_items),
                        "total_cost_amount": _to_number(
                            blogger_summary["total_cost_amount"],
                            2
                        ),
                        "total_market_value": _to_number(
                            blogger_summary["total_market_value"],
                            2
                        ),
                        "profit_amount": _to_number(
                            blogger_summary["profit_amount"],
                            2
                        ),
                        "return_rate": _to_number(
                            blogger_summary["return_rate"],
                            6
                        )
                    }
                )

            total_summary = calculate_total_returns(all_return_items)
            position_count = len(all_return_items)
    finally:
        # 关闭连接
        conn.close()

# 返回统一格式响应，并调用内部函数_to_number对总成本金额等进行保留小数位数
            # 【纠正】“小数传位”应为“保留小数位数”。金额保留 2 位，收益率保留 6 位。
            # 【补充】上面两行算的是全体博主的合计，以及一共有多少条持仓明细；blogger_count 是有持仓的博主数量
    return success(
        data={
            "return_date": return_date.strftime("%Y-%m-%d"),
            "blogger_count": len(blogger_items),
            "position_count": position_count,
            "total_cost_amount": _to_number(
                total_summary["total_cost_amount"],
                2
            ),
            "total_market_value": _to_number(
                total_summary["total_market_value"],
                2
            ),
            "profit_amount": _to_number(
                total_summary["profit_amount"],
                2
            ),
            "return_rate": _to_number(
                total_summary["return_rate"],
                6
            ),
            "items": blogger_items
        }
    )


# 处理GET请求，不解析body，不commit
# 【补充】接口二：基金分布。GET /api/v1/dashboards/funds，按日期把所有博主持有的同一只基金合并成一组，
# 列出每组持有它的博主数、份额、成本、市值，以及成本占比和市值占比
@dashboard_bp.get("/api/v1/dashboards/funds")
def get_fund_distribution_dashboard():
    # 解析请求体参数
    # 【纠正】不是请求体，是 URL 查询参数
    return_date = parse_snapshot_date(request.args.get("return_date"))

# 对参数为None和收益日期大于今天的情况进行校验
    if return_date is None:
        return error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=[
                {
                    "field": "return_date",
                    "message": "收益日期格式必须是 YYYY-MM-DD"
                }
            ],
            http_status=400
        )

    if return_date > date.today():
        return error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=[
                {
                    "field": "return_date",
                    "message": "收益日期不能晚于今天"
                }
            ],
            http_status=400
        )

# 通过函数获取数据库连接
    conn = get_connection()

# 使用try-finally语句确保数据库连接在使用后关闭，避免连接泄露
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, name FROM bloggers ORDER BY id"
            )
            # 获取所有的查询结果
            bloggers = cursor.fetchall()
            # 定义空字典，（字典可变）收集信息
            # 【纠正】和可变性无关。它以 fund_id 为键，把同一只基金在不同博主手里的持仓合并到同一组里，方便后面累加
            fund_groups = {}

            for blogger in bloggers:
                return_items = _load_blogger_return_items(
                    cursor, 
                    blogger,
                    return_date
                )

# 通过遍历item用字典键获取fund_id
                for item in return_items:
                    fund_id = item["fund_id"]

# 对fund_id不在fund_group里面进行校验
                    # 【纠正】不是校验。第一次遇到这只基金时，先给它建一条分组记录，各项从 0 或空值开始
                    if fund_id not in fund_groups:
                        fund_groups[fund_id] = {
                            "fund_id": fund_id,
                            "fund_name": item["fund_name"],
                            "fund_code": item["fund_code"],
                            "blogger_ids": set(),
                            "shares": ZERO,
                            "cost_amount": ZERO,
                            "nav": item["nav"],
                            "nav_date": item["nav_date"],
                            "market_value": ZERO,
                            "has_missing_nav": False,
                        }

# 通过字典键提取blogger_ids添加新的博主表的id,对所持股份、成本金额通过调用内部函数更新最新数据
                    # 【纠正】意思接近，说法要准：往这只基金的分组里累加三样东西：持有它的博主 id、份额、成本金额。
                    # blogger_ids 是集合，同一个博主多次出现只算一次
                    group = fund_groups[fund_id]
                    group["blogger_ids"].add(blogger["id"])
                    group["shares"] += _to_decimal(item["shares"])
                    group["cost_amount"] += _to_decimal(item["cost_amount"])

# 对市值为None的情况进行解析
                    # 【纠正】市值为 None 表示这条持仓在那个日期没有净值，市值算不出来。这时不累加，
                    # 只给这只基金做上“缺净值”的标记
                    if item["market_value"] is None:
                        group["has_missing_nav"] = True
                    else:
                        group["market_value"] += _to_decimal(
                            item["market_value"]
                        )

# 通过对净值为None的情况进行字典键提取，目的是为了获取净值和净值日期最新更新情况返回给后端
                        # 【纠正】不是“最新更新情况”。分组里的净值一开始可能是空的，遇到第一条有净值的持仓就把它填上，
                        # 之后不再改动。所以取到的是第一条有净值的持仓的净值和日期
                        if group["nav"] is None:
                            group["nav"] = item["nav"]
                            group["nav_date"] = item["nav_date"]
    finally:
        conn.close()

# 总成本金额是遍历fund_group每一个值，用键取出成本金额，再全部加起来
    # 【纠正】“去除”应为“取出”。sum 的第二个参数 ZERO 是累加的起点
    # 【补充】下面这段：只要有一只基金缺净值，总市值就整体算作 None，不用其余基金的市值凑一个部分合计，
    # 否则前端会把一个偏小的数当成总市值
    total_cost_amount = sum(
        (group["cost_amount"] for group in fund_groups.values()),
        ZERO
    )

    if any(group["has_missing_nav"] for group in fund_groups.values()):
        total_market_value = None
    else:
        total_market_value = sum(
            (group["market_value"] for group in fund_groups.values()),
            ZERO
        )

# 定义空列表，用于装每只基金整理好之后的输出条目
    # 【纠正】“装东西”没有信息量。它装的是每只基金整理好之后的输出条目
    fund_items = []

# 对迭代对象进行排序并返回列表，通过降序排列
    # 【纠正】按成本金额从高到低排列，成本最高的基金排在最前
    for group in sorted(
        fund_groups.values(),
        key=lambda group: group["cost_amount"],
        reverse=True
    ):
        # 【补充】成本占比 = 这只基金的成本 / 全部基金的总成本。总成本为 0 时不能做除法，占比记为 None
        if total_cost_amount > ZERO:
            cost_ratio = group["cost_amount"] / total_cost_amount
        else: 
            cost_ratio = None

        if group["has_missing_nav"]:
            market_value = None
        else:
            market_value = group["market_value"]

        # 【补充】市值占比 = 这只基金的市值 / 全部基金的总市值。这只基金缺净值、总市值缺值、或总市值不大于 0 时，记为 None
        if (
            market_value is None
            or total_market_value is None
            or total_market_value <= ZERO 
        ):
            market_value_ratio = None
        else:
            market_value_ratio = market_value / total_market_value

        nav_date = group["nav_date"]

        fund_items.append(
            {
                "fund_id": group["fund_id"],
                "fund_name": group["fund_name"],
                "fund_code": group["fund_code"],
                "blogger_count": len(group["blogger_ids"]),
                "shares": _to_number(group["shares"], 4),
                "cost_amount": _to_number(group["cost_amount"], 2),
                "nav": _to_number(group["nav"], 4),
                "nav_date": (
                    nav_date.strftime("%Y-%m-%d")
                    if nav_date is not None
                    else None
                ),
                "market_value": _to_number(market_value, 2),
                "cost_ratio": _to_number(cost_ratio, 6),
                "market_value_ratio": _to_number(market_value_ratio, 6)
            }
        )

# 返回统一格式响应，对收益日期进行格式化，在返回格式总这样做的目的是为了将收益日期时间做统一处理
    # 【纠正】格式化的原因不是“统一处理”，而是 return_date 是日期对象，JSON 里不能直接放，必须先转成字符串。
    # “在返回格式总”应为“在返回格式中”
    return success(
        data={
            "return_date": return_date.strftime("%Y-%m-%d"),
            "fund_count": len(fund_items),
            "total_cost_amount": _to_number(total_cost_amount, 2),
            "total_market_value": _to_number(total_market_value, 2),
            "items": fund_items
        }
    )
        

# 内部函数，使用row来进行键值访问
# 【纠正】没说出目的。它把一条操作记录的数据库行转成输出用的字典：改键名、日期转字符串、数值保留小数位数
def _serialize_operation_item(row):
    return {
        "operation_id": row["id"],
        "blogger_id": row["blogger_id"],
        "blogger_name": row["blogger_name"],
        "fund_id": row["fund_id"],
        "fund_name": row["fund_name"],
        "fund_code": row["fund_code"],
        "operation_type": row["operation_type"],
        "operation_date": row["operation_date"].strftime("%Y-%m-%d"),
        "shares": _to_number(row["shares"], 4),
        "amount": _to_number(row["amount"], 2)
    }


# 【补充】接口三：近期操作统计。GET /api/v1/dashboards/recent-operations，
# 按日期范围统计买入、卖出、现金分红各多少笔，并列出最新的若干条操作明细
@dashboard_bp.get("/api/v1/dashboards/recent-operations")
def get_recent_operation_statistics():
    # 解析请求体
    # 【纠正】不是请求体，是 URL 查询参数里的 end_date（结束日期）
    raw_end_date = request.args.get("end_date")
    end_date = parse_snapshot_date(raw_end_date)

    if end_date is None:
        return error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=[
                {
                    "field": "end_date",
                    "message": "结束日期格式必须是 YYYY-MM-DD"
                }
            ],
            http_status=400
        )

    if end_date > date.today():
        return error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=[
                {
                    "field": "end_date",
                    "message": "结束日期不能晚于今天"
                }
            ], 
            http_status=400
        )

    raw_start_date = request.args.get("start_date")

    # 【补充】没传 start_date 时，默认取结束日期往前 6 天，连同结束日期一共 7 天
    if raw_start_date in (None, ""):
        start_date = end_date - timedelta(days=6)
    else:
        start_date = parse_snapshot_date(raw_start_date)

        if start_date is None:
            return error(
                code="VALIDATION_ERROR",
                message="参数校验失败",
                details=[
                    {
                        "field": "start_date",
                        "message": "开始日期格式必须是 YYYY-MM-DD"
                    }
                ],
                http_status=400
            )

        if start_date > end_date:
            return error(
                code="VALIDATION_ERROR",
                message="参数校验失败",
                details=[
                    {
                        "field": "start_date",
                        "message": "开始日期不能晚于结束日期"
                    }
                ],
                http_status=400
            )

    # 【补充】limit 是最多列出多少条明细，没传默认 20，上限沿用分页的每页上限
    limit = parse_positive_int(request.args.get("limit", 20))

    if limit is None or limit > MAX_PAGE_SIZE:
        return error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=[
                {
                    "field": "limit",
                    "message": f"limit 必须是1 到 {MAX_PAGE_SIZE} 之间的正整数"
                }
            ], 
            http_status=400
        )

    conn = get_connection()

# 使用try-finally语句确保数据库连接在使用后关闭，避免连接泄露
    try:
        # 使用with语句创建游标对象，执行SQL操作
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    operation_type,
                    COUNT(*) AS operation_count,
                    COALESCE(SUM(shares), 0) AS total_shares,
                    COALESCE(SUM(amount), 0) AS total_amount
                FROM operations
                WHERE operation_date >= %s
                    AND operation_date <= %s
                GROUP BY operation_type
                """,
                (start_date, end_date)
            )
            summary_rows = cursor.fetchall()

            # 【补充】先把各项统计都设为 0。某种操作类型在这段时间一条记录都没有时，上面的查询不会返回那一行，
            # 不预先设 0 的话，返回给前端的数据里会缺这些字段
            summary = {
                "operation_count": 0,
                "buy_count": 0,
                "buy_shares": _to_number(ZERO, 4),
                "buy_amount": _to_number(ZERO, 2),
                "sell_count": 0,
                "sell_shares": _to_number(ZERO, 4),
                "sell_amount": _to_number(ZERO, 2),
                "dividend_cash_count": 0,
                "dividend_cash_amount": _to_number(ZERO, 2)
            }

            for row in summary_rows:
                operation_type = row["operation_type"]
                summary["operation_count"] += row["operation_count"]

                if operation_type == "buy":
                    summary["buy_count"] = row["operation_count"]
                    summary["buy_shares"] = _to_number(row["total_shares"], 4)
                    summary["buy_amount"] = _to_number(row["total_amount"], 2)

                if operation_type == "sell": 
                    summary["sell_count"] = row["operation_count"]
                    summary["sell_shares"] = _to_number(row["total_shares"], 4)
                    summary["sell_amount"] = _to_number(row["total_amount"], 2)

                if operation_type == "dividend_cash":
                    summary["dividend_cash_count"] = row["operation_count"]
                    summary["dividend_cash_amount"] = _to_number(row["total_amount"], 2)

            # 【补充】第二条查询：取这段时间内最新的 limit 条操作明细，带出博主名称和基金名称。
            # 按日期倒序、id 倒序排列，保证相同日期的记录顺序固定
            cursor.execute(
                """
                SELECT
                    o.id,
                    o.blogger_id,
                    b.name AS blogger_name,
                    o.fund_id,
                    f.name AS fund_name,
                    f.fund_code,
                    o.operation_type,
                    o.operation_date,
                    o.shares,
                    o.amount
                FROM operations AS o
                JOIN bloggers AS b ON b.id = o.blogger_id
                JOIN funds AS f ON f.id = o.fund_id
                WHERE o.operation_date >= %s
                    AND o.operation_date <= %s
                ORDER BY o.operation_date DESC, o.id DESC
                LIMIT %s
                """,
                (start_date, end_date, limit)
            )
            operation_rows = cursor.fetchall()
            operation_items = [
                _serialize_operation_item(row)
                for row in operation_rows
            ]
    finally:
        conn.close()

# 返回统一格式响应，并且对开始日期和结束日期进行日期格式化
    return success(
        data={
            "start_date": start_date.strftime("%Y-%m-%d"),
            "end_date": end_date.strftime("%Y-%m-%d"),
            "limit": limit,
            "summary": summary,
            "items": operation_items
        }
    )