# 本文件是净值历史的路由文件，定义三个接口：
#   POST /api/v1/nav-history          新增或更新单条净值
#   POST /api/v1/nav-history/import   批量导入 CSV
#   GET  /api/v1/nav-history          分页查询净值列表
# datetime 含日期和时间，.date() 后只保留日期；nav_date 在库里只有日期，所以用 date
from datetime import date, datetime
# Decimal（十进制小数）：按十进制存储，没有 float 的二进制误差，净值和金额都用它
# 注意：只要值曾经是 float（比如 JSON 里的数字），精度在转成 float 时就已经丢了，Decimal 救不回来
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Blueprint, request

# 取数据库连接：get_connection 每调用一次就新建一个连接，不是连接池（connection pool）
# 下面两行同理，从别的模块引入已写好的函数，避免重复代码
from app.db import get_connection
from app.utils.nav_csv import parse_nav_history_csv
from app.utils.responses import error, success


# 创建蓝图
nav_history_bp = Blueprint("nav_history", __name__)
# 净值统一保留 4 位小数；写成常量是为了只在一处定义，改精度时不用到处找
NAV_QUANTIZE = Decimal("0.0001")


# ---------- 辅助函数：参数解析与校验 ----------
# parse_positive_int：把输入转成 int；布尔值、非数字、0 或负数一律返回 None（表示不合法）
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


# ---------- round_nav：把净值舍入到 4 位小数（四舍五入） ----------
def round_nav(value):
    # 传进来的如果不是 Decimal（比如 int、str），先转成 Decimal 再舍入
    if not isinstance(value, Decimal):
        value = Decimal(str(value))

    # quantize：按 NAV_QUANTIZE（0.0001）的位数舍入，结果固定是 4 位小数
    return value.quantize(NAV_QUANTIZE, rounding=ROUND_HALF_UP)

# 日期格式的唯一写法：解析日期和拼接错误提示都用它，避免各处各写一份
NAV_DATE_FORMAT = "%Y-%m-%d"


# ---------- parse_date_arg：解析列表接口里的日期筛选参数 ----------
# 为空返回 None（表示“没传这个筛选条件”，不是错误）；格式不对就往 details 追加一条错误
def parse_date_arg(raw_value, field_name, details):
    # 没传这个筛选条件（None 或空字符串）就跳过，不往 details 里记错误
    if raw_value in (None, ""):
        return None

    # strptime：把 '2026-01-31' 这样的字符串转成 date 对象
    try:
        return datetime.strptime(raw_value.strip(), NAV_DATE_FORMAT).date()
    # strptime 遇到格式不匹配的字符串会抛 ValueError，这里接住，转成一条校验错误
    except ValueError:
        details.append(
            {
                "field": field_name,
                "message": f"{field_name} 格式必须是 YYYY-MM-DD"
            }
        )
        return None

# ---------- parse_decimal：把输入转成 Decimal ----------
# 转不了、不是数字、NaN、Infinity 都返回 None（表示不合法）
def parse_decimal(value):
    if isinstance(value, bool):
        return None

    if isinstance(value, (int, float)):
        value = str(value)

    if not isinstance(value, str) or value.strip() == "": 
        return None

    try:
        result = Decimal(value.strip())
    except InvalidOperation:
        return None

    if not result.is_finite():
        return None

    return result


# ---------- parse_nav_payload：解析并校验 POST 请求体 ----------
# 返回 (payload, None) 表示校验通过；返回 (None, error(...)) 表示失败
def parse_nav_payload():
    # silent=True：请求体不是合法 JSON 时不抛异常，返回 None
    data = request.get_json(silent=True)

    # 不是字典（比如传了数组、字符串或空）就直接返回 400
    if not isinstance(data, dict):
        return None, error(
            code="VALIDATION_ERROR",
            message="请求体必须是 JSON对象",
            details=[],
            http_status=400
        )

    # data.get() 取出的是原始值（没传则为 None），还没有清洗；清洗由后面的 parse_* 函数完成
    fund_id = parse_positive_int(data.get("fund_id"))
    raw_nav_date = data.get("nav_date")
    nav = parse_decimal(data.get("nav"))
    details = []

    if fund_id is None:
        details.append(
            {
                "field": "fund_id",
                "message": "基金ID必须为正整数"
            }
        )

    parsed_nav_date = None

    if not isinstance(raw_nav_date, str):
        details.append(
            {
                "field": "nav_date",
                "message": "净值日期不能为空"
            }
        )
    else:
        try:
            # 将用于传入的日期转换成程序能计算的时间对象使用
            parsed_nav_date = datetime.strptime(
                raw_nav_date,
                "%Y-%m-%d"
            ).date()
        except ValueError:
            details.append(
                {
                    "field": "nav_date",
                    "message": "净值日期格式化必须是 YYYY-MM-DD"
                }
            )

    # 日期解析成功且晚于今天，才算错误；解析失败的情况上面已经记过了
    if parsed_nav_date is not None and parsed_nav_date > date.today():
        details.append(
            {
                "field": "nav_date",
                "message": "净值日期不能晚于今天"
            }
        )

    if nav is None:
        details.append(
            {
                "field": "nav",
                "message": "净值必须是数字"
            }
        )
    elif nav <= 0:
        details.append(
            {
                "field": "nav",
                "message": "净值必须大于0"
            }
        )

    if details:
        return None, error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=details,
            http_status=400
        )

    # 校验通过：三个已清洗的字段打包成字典返回，第二个值 None 表示没有错误
    return {
        "fund_id": fund_id,
        "nav_date": parsed_nav_date,
        "nav": nav
    }, None


# ---------- serialize_nav_history：把一行数据库记录转成能输出成 JSON 的字典 ----------
# 日期转成字符串，Decimal 转成保留 4 位小数的数字
def serialize_nav_history(row):
    # row逐行插入或者更新 
    nav_date = row["nav_date"]
    created_at = row["created_at"]
    updated_at = row["updated_at"]

    return {
        "nav_id": row["id"],
        "fund_id": row["fund_id"],
        "fund_name": row["fund_name"],
        "fund_code": row["fund_code"],
        "nav_date": nav_date.strftime("%Y-%m-%d"),
        "nav": float(round_nav(row["nav"])),
        "created_at": created_at.strftime("%Y-%m-%d %H:%M:%S"),
        "updated_at": updated_at.strftime("%Y-%m-%d %H:%M:%S"),
    }


# ---------- check_fund_exists：查一下这个 fund_id 在 funds 表里存不存在 ----------
def check_fund_exists(cursor, fund_id):
    cursor.execute(
        "SELECT id FROM funds WHERE id = %s",
        (fund_id,)
    )
    return cursor.fetchone() is not None


# ---------- find_nav_history_id：按“基金 + 日期”查已有记录的 id，没有则返回 None ----------
# 一条净值由“哪只基金、哪一天”共同确定，两个条件一起用，才能定位到唯一一条基金
def find_nav_history_id(cursor, fund_id, nav_date):
    cursor.execute(
        """
        SELECT id
        FROM nav_history
        WHERE fund_id = %s
            AND nav_date = %s
        """,
        (fund_id, nav_date)
    )
    row = cursor.fetchone()

    if row is None:
        return None

    return row["id"]


# ---------- fetch_nav_history_by_id：按 id 查一条完整记录（带基金名称和代码），转成可输出的字典 ----------
def fetch_nav_history_by_id(cursor, nav_history_id):
    cursor.execute(
        # n、f 是表别名；JOIN funds 是为了带出基金名称和代码
        """
        SELECT
            n.id,
            n.fund_id,
            f.name AS fund_name,
            f.fund_code,
            n.nav_date,
            n.nav,
            n.created_at,
            n.updated_at
        FROM nav_history n
        JOIN funds f ON f.id = n.fund_id
        WHERE n.id = %s
        """,
        (nav_history_id,)
    )
    row = cursor.fetchone()

    if row is None:
        return None

    return serialize_nav_history(row)


# ---------- 接口一：新增或更新单条净值 ----------
# POST /api/v1/nav-history：同一基金同一日期已有记录就更新净值，否则新增
@nav_history_bp.post("/api/v1/nav-history")
def upsert_nav_history():
    # 解包：函数返回 (payload, error) 两个值，分别赋给两个变量
    payload, error_response = parse_nav_payload()

    # 校验失败就立刻返回错误，不再往下执行
    if error_response is not None:
        return error_response

    # 新建一个数据库连接
    conn = get_connection()

# try/finally：不管中间是否出错、是否提前 return，最后都执行 conn.close()，避免连接泄漏
# 没有保证主动抛出异常，事务提交等
    try:
        with conn.cursor() as cursor:
            if not check_fund_exists(cursor, payload["fund_id"]):
                return error(
                    code="FUND_NOT_FOUND",
                    message="基金不存在",
                    details=[],
                    http_status=404
                )

            existing_id = find_nav_history_id(
                cursor,
                payload["fund_id"],
                payload["nav_date"]
            )

# 此判断就是“存在即更新，不存在则插入
            if existing_id is None:
                cursor.execute(
                    """
                    INSERT INTO nav_history(
                        fund_id,
                        nav_date,
                        nav
                    )
                    VALUES (%s, %s, %s)
                    """,
                    (
                        payload["fund_id"],
                        payload["nav_date"],
                        payload["nav"]
                    )
                )
                # lastrowid：刚插入这一行的自增主键 id
                nav_history_id = cursor.lastrowid
            else:
                # 已有记录：只更新净值
                cursor.execute(
                    """
                    UPDATE nav_history
                    SET nav = %s
                    WHERE id = %s
                    """,
                    (
                        payload["id"],
                        existing_id
                    )
                )
                nav_history_id = existing_id
                
            conn.commit()
            data = fetch_nav_history_by_id(cursor, nav_history_id)
    finally:
        conn.close()

    return success(data=data)


def map_fund_codes_to_ids(cursor, fund_codes):
    # 先去重再排序（集合无序，排序后输出才稳定）
    unique_codes = sorted(set(fund_codes))

    if not unique_codes:
        return {}, []

    placeholders = ",".join(["%s"] * len(unique_codes))
    sql = f"""
        SELECT id, fund_code
        FROM funds
        WHERE fund_code IN ({placeholders})
    """
    cursor.execute(sql, unique_codes)
    rows = cursor.fetchall()

    code_to_id = {
        row["fund_code"]: row["id"]
        for row in rows
    }

    missing_codes = [
        code
        for code in unique_codes
        if code not in code_to_id
    ]

    return code_to_id, missing_codes

# ---------- 接口二：批量导入 CSV ----------
# POST /api/v1/nav-history/import
@nav_history_bp.post("/api/v1/nav-history/import")
def import_nav_history_csv():
    # 取上传的文件；没传文件则为 None，由 parse_nav_history_csv 报错
    file = request.files.get("file")

    # 解包：rows 是解析通过的行，parse_errors 是错误清单
    rows, parse_errors = parse_nav_history_csv(file)

    # 有任何解析或校验错误就整批拒绝，不写库
    if parse_errors:
        return error(
            code="VALIDATION_ERROR",
            message="CSV 解析或校验失败",
            details=parse_errors,
            http_status=400
        )

    conn = get_connection()

    # 同接口一：保证连接最后一定被关闭
    try:
        # 打开游标；with 结束时自动关闭游标（注意：不会自动 commit）
        with conn.cursor() as cursor:
            # 取出所有行的 fund_code，可能大量重复
            fund_codes = [row["fund_code"] for row in rows]
            # code_to_id：基金代码到 id 的映射；missing_codes：库里不存在的代码
            code_to_id, missing_codes = map_fund_codes_to_ids(
                cursor,
                fund_codes
            )

            # 只要有不存在的基金代码，整批拒绝，一条都不写入
            if missing_codes:
                return error(
                    code="VALIDATION_ERROR",
                    message="CSV 中存在不存在的基金代码",
                    details=[
                        {
                            "field": "fund_code",
                            "message": f"基金代码 {code} 不存在"
                        }
                        for code in missing_codes
                    ],
                    http_status=400
                )

            processed_count = 0

            # 逐行处理：没有记录就插入，已有记录就更新
            for row in rows:
                fund_id = code_to_id[row["fund_code"]]
                nav_date = row["nav_date"]
                nav = row["nav"]

                existing_id = find_nav_history_id(
                    cursor,
                    fund_id,
                    nav_date
                )

                # existing_id 为 None 表示这条记录还不存在
                if existing_id is None:
                    cursor.execute(
                        """
                        INSERT INTO nav_history (
                            fund_id,
                            nav_date,
                            nav
                        )
                        VALUES (%s, %s, %s)
                        """,
                        (
                            fund_id,
                            nav_date,
                            nav
                        )
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE nav_history
                        SET nav = %s
                        WHERE id = %s
                        """,
                        (
                            nav,
                            existing_id
                        )
                    )

                # 统计实际处理了多少行（新增和更新都算）
                processed_count += 1

            conn.commit()
    finally:
        conn.close()

    # 用统一格式返回成功响应
    return success(
        data={
            "total_rows": len(rows),
            "processed_rows": processed_count
        }
    )


# ---------- parse_nav_history_list_params：解析列表接口的筛选和分页参数 ----------
# 返回 (params, None) 或 (None, error(...))，约定同 parse_nav_payload
def parse_nav_history_list_params():
    # details 是列表，用来收集多条错误
    details = []

    raw_fund_id = request.args.get("fund_id")
    fund_id = None

    if raw_fund_id not in (None, ""):
        fund_id = parse_positive_int(raw_fund_id)

        if fund_id is None:
            details.append(
                {
                    "field": "fund_id",
                    "message": "基金ID必须为正整数"
                }
            )

    nav_date = parse_date_arg(request.args.get("nav_date"), "nav_date", details)
    date_from = parse_date_arg(request.args.get("date_from"), "date_from", details)
    date_to = parse_date_arg(request.args.get("date_to"), "date_to", details)

    if date_from is not None and date_to is not None and date_from > date_to:
        details.append(
            {
                "field": "date_from",
                "message": "date_from不能晚于date_to"
            }
        )

    try:
        page = int(request.args.get("page", 1))
        page_size = int(request.args.get("page_size", 20))
    except (TypeError, ValueError):
        details.append(
            {
                "field": "page",
                "message": "page 和 page_size 必须是整数"
            }
        )
        page = 0
        page_size = 0

    if page < 1:
        details.append(
            {
                "field": "page",
                "message": "page不能小于1"
            }
        )

    if page_size < 1 or page_size > 100:
        details.append(
            {
                "field": "page_size",
                "message": "page_size必须在1 到100之间"
            }
        )

    if details:
        return None, error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=details,
            http_status=400
        )

    return {
        "fund_id": fund_id,
        "nav_date": nav_date,
        "date_from": date_from,
        "date_to": date_to,
        "page": page,
        "page_size": page_size,
    }, None


# ---------- build_nav_history_conditions：按传入的筛选条件拼出 WHERE 子句和对应的值 ----------
# 条件片段只从固定写法里选，值全部走 %s 占位符，所以拼 SQL 不会造成 SQL 注入
def build_nav_history_conditions(params):
    # 初始化空列表的目的只有一个就是让后面能往里append,不建就报NameError
    conditions = []
    values = []

    if params["fund_id"] is not None:
        conditions.append("n.fund_id = %s")
        values.append(params["fund_id"])

    if params["nav_date"] is not None:
        conditions.append("n.nav_date = %s")
        values.append(params["nav_date"])
    else:
        if params["date_from"] is not None:
            conditions.append("n.nav_date >= %s")
            values.append(params["date_from"])

        if params["date_to"] is not None:
            conditions.append("n.nav_date <= %s")
            values.append(params["date_to"])

    # 没有任何筛选条件时用 1 = 1，保证 WHERE 后面有内容,如果留空就会出现WHERE ORDER BY的语法错误
    where_sql = " AND ".join(conditions) if conditions else "1 = 1"

    return where_sql, values


# ---------- 接口三：分页查询净值列表 ----------
# GET /api/v1/nav-history
@nav_history_bp.get("/api/v1/nav-history")
def list_nav_history():
    params, error_response = parse_nav_history_list_params()

    if error_response is not None:
        return error_response

    where_sql, values = build_nav_history_conditions(params)
    # 第 page 页从第几条开始取：例如每页 20 条，第 2 页从第 20 条开始
    offset = (params["page"] - 1) * params["page_size"]

    conn = get_connection()

    # 保证连接最后一定被关闭
    try:
        with conn.cursor() as cursor:
            count_sql = f"""
                SELECT COUNT(*) AS total
                FROM nav_history n
                WHERE {where_sql}
            """
            # 先执行sql，用values填充占位符，获取第一行后，按键取值
            cursor.execute(count_sql, values)
            total = cursor.fetchone()["total"]

            # 查当前页的数据：按日期倒序、fund_id 升序、id 倒序排列，再分页
            list_sql = f"""
                SELECT 
                    n.id,
                    n.fund_id,
                    f.name AS fund_name,
                    f.fund_code,
                    n.nav_date,
                    n.nav,
                    n.created_at,
                    n.updated_at
                FROM nav_history n
                JOIN funds f ON f.id = n.fund_id
                WHERE {where_sql}
                ORDER BY n.nav_date DESC, n.fund_id ASC, n.id DESC
                LIMIT %s OFFSET %s
            """
            # 筛选值在前，分页的两个值在后，顺序要和 SQL 里 %s 出现的顺序一致
            query_values = values + [params["page_size"], offset]
            cursor.execute(list_sql, query_values)
            rows = cursor.fetchall()
    finally:
        conn.close()

    return success(
        data={
            "items": [serialize_nav_history(row) for row in rows],
            "page": params["page"],
            "page_size": params["page_size"],
            "total": total
        }
    )