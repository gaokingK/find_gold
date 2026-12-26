# 这是管理博主表的路由文件，负责查询博主列表、查询单个博主、新增、更新和删除博主。每个接口解析并校验参数，参数来自
# 请求体或URL，然后读写数据库，最后按照统一格式返回。不负责计算收益和处理净值数据，分页和排序的通用规则交给公共工具处理
# 【纠正】上面两行不对。这里导入的是日期时间的类，不是数据库查询；创建数据库连接的是 app.db 里的 get_connection
from datetime import date, datetime

# 【纠正】这里只是导入 Blueprint 和 request，创建蓝图在下面的 bloggers_bp = Blueprint(...) 那一行
# 【注意】下一行导入的 IntegrityError 在文件里没有被用到，属于多余的导入
from flask import Blueprint, request
from pymysql.err import IntegrityError

from app.db import get_connection
from app.utils.responses import error, success
from app.utils.list_params import parse_list_query_params

bloggers_bp = Blueprint("bloggers", __name__)

# 定义允许排序的字段映射，统一做管理，在一处定义，改动的时候不需要到处修改
ALLOWED_SORT_FIELDS = {
    'name': 'b.name',
    'observe_start_date': 'b.observe_start_date',
    'observe_days': 'observe_days',
    'created_at': 'b.created_at'
}

# 解析创建博主请求体
def parse_create_blogger_payload():
    # 解析请求体为JSON对象，将JSON对象转换为python字典，方便后续的数据校验和处理，而silent的作用
    # 解析失败时候不抛出异常，返回None
    # 【纠正】slient 拼写是 silent；“这返回 None”应为“则返回 None”。silent=True 的意思是解析失败时不抛异常、返回 None
    data = request.get_json(silent=True)

# 进行数据校验，确保请求体是一个字典对象
    if not isinstance(data, dict):
        return None, error(
            code='VALIDATION_ERROR',
            message='请求体必须是JSON对象',
            # 【注意】上面提示文字里的 JOSN 拼错了，应为 JSON。这是返回给前端的文案，要改
            details=[],
            http_status=400
        )

# 解析请求体中的字段
    name = data.get('name')
    sector = data.get('sector')
    observe_start_date = data.get('observe_start_date')

# 定义空列表，用于收集数据校验的错误信息
    details = []

# 对name字段进行数据校验，非空校验，和类型校验
    if not isinstance(name, str) or not name.strip():
        details.append(
            {
                'field': 'name',
                'message': 'blogger not be empty'
                # 【注意】这句提示是英文，和另外两个字段的中文提示不一致，应统一成中文
            }
        )

# .strip()用于去除字符串首尾空白字符，返回一个新字符串，原字符串保持不变
    if not isinstance(sector, str) or not sector.strip():
        details.append(
            {
                'field': 'sector',
                'message': '所属板块不能为空'
            }
        )

    parsed_date = None

    if not isinstance(observe_start_date, str) or not observe_start_date.strip():
        # 【注意】这里是代码错误，不是注释问题：下面的 try/except 缩进在了这个 if 里面。
        # 日期合法时不会进 if，日期根本不会被解析，parsed_date 一直是 None，写进库的是空值或直接报错；
        # 日期是 None 或不是字符串时反而会去解析，strptime 报的是 TypeError，这里接不住，会变成 500。
        # 正确的结构：try/except 应该在 else 里，写法参考 parse_update_blogger_payload
        details.append(
            {
                'field': 'observe_start_date',
                'message': '观察开始日不能为空'
            }
        )
    else:
        try:
            # 将字符串类型的日期转换为datetime对象，并提取日期部分
            parsed_date = datetime.strptime(
                observe_start_date,
                '%Y-%m-%d'
            ).date()
        except ValueError:
            details.append(
                {
                    'field': 'observe_start_date',
                    'message': '观察开始日格式必须为YYYY-MM-DD'
                }
            )

# 如果存在数据校验错误，返回错误响应
    if details:
        return None, error(
            code='VALIDATION_ERROR',
            message='参数校验失败',
            details=details,
            http_status=400
        )

# 返回统一格式的请求体数据，去除首尾空白字符，并返回解析后的日期对象
    return {
        'name': name.strip(),
        'sector': sector.strip(),
        'observe_start_date': parsed_date
    }, None


# 计算博主状态
# 【注意】这里会返回三种状态，但列表接口的 status 筛选只放行 observing 和 active，inactive 筛选不到
def calculate_status(observe_days):
    if observe_days is None:
        return 'inactive'

    if observe_days < 30:
        return 'observing'

    return 'active'


# 将数据库查询结果转换为统一格式的字典对象
def serialize_blogger(row):
    observe_start_date =row['observe_start_date']
    created_at = row['created_at']
    updated_at = row['updated_at']

# 返回统一的字典对象，包含博主的Id，名称所属板块，观察开始日期，观察天数，状态创建时间更新时间
    return {
        'blogger_id': row['id'],
        'name': row['name'],
        'sector': row['sector'],
        'observe_start_date': observe_start_date.strftime("%Y-%m-%d"),
        'observe_days': row['observe_days'],
        'status': calculate_status(row['observe_days']),
        'created_at': created_at.strftime("%Y-%m-%d %H:%M:%S"),
        'updated_at': updated_at.strftime("%Y-%m-%d %H:%M:%S"),
    }


# 解析通用查询参数，包括关键字、板块、状态，排序字段
# 【纠正】“天数”应为“参数”。这个函数解析列表接口的筛选参数、排序参数和分页参数；排序和分页交给 parse_list_query_params 处理
def parse_common_params():
    details = []
    keyword = request.args.get("keyword", "").strip()
    sector = request.args.get("sector", "").strip()
    status = request.args.get("status", "").strip()

# 判断状态是否在观察范围内，如果不在添加错误信息到details列表中
    if status and status not in ["observing", "active"]:
        details.append(
            {
                "field": "status",
                "message": "status 只允许observing或active"
            }
        )

# 获取排序参数，将其转换为小写，确保排序参数的一致性
# 【注意】这里直接改写 request.args 是绕过去的写法。更合适的做法是把“转小写”放进 parse_list_query_params 里
    raw_order = request.args.get("order")
    if raw_order:
        request.args = request.args.copy()
        request.args["order"] = raw_order.lower()

# 通过调用parse...函数，默认排序字段为创建时间，允许排序范围是ALL...默认排序顺序为降序
    common_params, common_details = parse_list_query_params(
        default_sort_by="created_at",
        allowed_sort_fields=ALLOWED_SORT_FIELDS,
        default_order="desc"
    )
    # 将通用参数解析的错误信息添加到details列表中
    details.extend(common_details)

# 如果存在参数校验错误，返回错误响应
    if details:
        return None, error(
            code="VALIDATION_ERROR",
            message="参数校验失败",
            details=details,
            http_status=400
        )

# 返回统一格式的查询参数字典对象，包括关键字.....
# 【纠正】这句没写完。包括：关键字、板块、状态、排序字段、排序顺序、页码、每页条数、偏移量
    return {
        "keyword": keyword,
        "sector": sector,
        "status": status,
        "sort_column": common_params["sort_column"],
        "order": common_params["order"],
        "page": common_params["page"],
        "page_size": common_params["page_size"],
        "offset": common_params["offset"]
    }, None
 

# 构建查询条件和参数值列表
def build_conditions(params):
    # 定义空列表，用于存储查询条件和参数值
    conditions = []
    values = []

# 根据关键字和板块参数构建查询条件
    if params['keyword']:
        # 使用LIKE操作符进行模糊匹配，查询博主名称包含关键字的记录
        conditions.append('b.name LIKE %s')
        values.append(f"%{params['keyword']}%")

    if params['sector']:
        # 使用等于操作符进行精确匹配
        conditions.append('b.sector = %s')
        values.append(params['sector'])

# 根据状态参数构建查询条件
    if params['status'] == 'observing':
        # 查询观察天数小于三十的记录
        conditions.append('DATEDIFF(CURDATE(), b.observe_start_date) < 30')

    if params['status'] == 'active': 
        conditions.append('DATEDIFF(CURDATE(), b.observe_start_date) >= 30')

# 使用AND操作符将查询条件连接起来，如果没有条件使用1=1作为默认条件，确保SQL语句的有效性
    where_sql = " AND ".join(conditions) if conditions else "1 = 1"
    # 返回查询条件字符串和参数值列表
    return where_sql, values


# 定义路由处理函数，处理GET请求，URL路径为...返回博主列表
# URL里的内容都是字符串
@bloggers_bp.get('/api/v1/bloggers')
# 定义函数，用于处理获取博主列表的请求
def list_bloggers():
    # 解包解析通过查询参数获取的通用参数和错误响应，如果存在错误响应直接返回错误响应不再继续执行
    params, error_response = parse_common_params()

    if error_response is not None:
        return error_response

# 调用build_conditions函数构建查询条件和参数值列表
    where_sql, values = build_conditions(params)

    sort_column = params["sort_column"]
    # 说明排序顺序不是升序就是降序，默认是降序
    order_sql = 'ASC' if params['order'] == 'asc' else 'DESC'
    offset = params["offset"]

# 获取数据库连接对象，使用get_connection函数获取数据库连接
    conn = get_connection()

# 使用try-finally语句确保数据库连接在使用后关闭，避免资源泄露
    try:
        # 使用with语句创建游标对象，执行SQL查询操作
        with conn.cursor() as cursor:
            # 计数查询，获取满足条件的博主总数
            count_sql = f"SELECT COUNT(*) AS total FROM bloggers b WHERE {where_sql}"
            # 游标执行计数查询SQL语句，传入参数值列表
            cursor.execute(count_sql, values)
            # 获取查询结果的第一行数据，包含总数信息
            total_row = cursor.fetchone()
            # 从查询结果中提取总数值
            total = total_row['total']

# 构建查询博主列表的SQL语句，使用f-string格式化字符串，将查询条件、排序字段和排序顺序插入到SQL语句中
            list_sql = f"""
                SELECT
                    b.id,
                    b.name,
                    b.sector,
                    b.observe_start_date,
                    DATEDIFF(CURDATE(), b.observe_start_date) AS observe_days,
                    b.created_at,
                    b.updated_at
                FROM bloggers b
                WHERE {where_sql}
                ORDER BY {sort_column} {order_sql}
                LIMIT %s OFFSET %s
            """
            query_values = values + [params['page_size'], offset]
            # 游标执行构建博主列表SQL语句，传入查询列表值
            cursor.execute(list_sql, query_values)
            # 获取查询结果第一行数据
            # 【纠正】这里是 fetchall，取出的是全部行，不是第一行。上面 fetchone 取的才是第一行
            rows = cursor.fetchall()
    finally:
        conn.close()

# 返回统一成功响应格式，并且以字典格式遍历row，提取解析好的页参数，页数大小参数和总数
# 【纠正】意思对，说法要具体：items 是每一行经 serialize_blogger 转换后的列表，另带页码、每页条数、总数
    return success(
        {
            'items': [serialize_blogger(row) for row in rows],
            'page': params['page'],
            'page_size': params['page_size'],
            'total': total
        }
    )


# 创建路由处理POST请求，URL路径是/api/v1/bloggers，并创建博主
# 【纠正】这个接口创建的是一个博主，不是博主列表
@bloggers_bp.post('/api/v1/bloggers')
def create_bloggers():
    payload, error_response = parse_create_blogger_payload()

# 如果响应错误，不再往下执行
    if error_response is not None:
        return error_response

# 获取数据库连接对象，使用get..函数获取数据库连接
    conn = get_connection()

# 使用try-finally语句确保数据库连接在使用完毕后关闭，避免资源泄露
    try:
        # 使用with语句创建游标对象，执行SQl查询操作
        with conn.cursor() as cursor:
            # 执行SQL语句从博主表中选择符合名字的Id,并字典键提取关键字name防止创建重名博主
            # 【纠正】这一步的目的没说出来：查一下这个名字有没有被占用，防止创建重名博主
            cursor.execute(
                'SELECT id FROM bloggers WHERE name = %s', 
                (payload['name'],)
            )
            # 提取第一行，名字没被占用时候得到的是None
            # 【纠正】取出第一行；名字没被占用时得到的是 None
            existing = cursor.fetchone()

# 如果博主名称存在返回错误响应格式
            if existing:
                return error(
                    code='BLOGGER_NAME_DUPLICATED',
                    message='博主名称已经存在',
                    details=[],
                    http_status=409
                )

# 游标执行SQL插入语句并以字典提取名称、所属板块、观察起始日期
            cursor.execute(
                """
                INSERT INTO bloggers (name, sector, observe_start_date)
                VALUES (%s, %s, %s)
                """,
                (
                    payload['name'],
                    payload['sector'],
                    payload['observe_start_date']
                )
            )
            # lastrowid是刚插入这一行的自增主键Id,不是判断插入是否发生
            # 【纠正】lastrowid 是刚插入这一行的自增主键 id，不是判断插入是否发生
            blogger_id = cursor.lastrowid

# 使用SQL进行回查，按id查出刚创建的博主
            # 【纠正】两处都不对：这是回查，按 id 查出刚创建的博主；这条 SQL 也没有用 f-string
            cursor.execute(
                """
                SELECT
                    id,
                    name,
                    sector,
                    observe_start_date,
                    DATEDIFF(CURDATE(), observe_start_date) AS observe_days,
                    created_at,
                    updated_at
                FROM bloggers
                WHERE id = %s
                """,
                (blogger_id,)
            )
            row = cursor.fetchone()

# 提交事务，不然会出现rollback看似存在实则未保存的情况
        conn.commit()
    finally:
        conn.close()

# 返回刚创建的这一个博主
# 【纠正】返回的是刚创建的这一个博主，不是列表，也没有排序
    return success(serialize_blogger(row))


# 接受一个值，把这个值转成整数，转不了就返回None或者不是正整数
# 【纠正】它只接收一个值，不接收列表：把这个值转成整数，转不了或不是正整数就返回 None
def parse_blogger_id(value):
    if isinstance(value, bool):
        return None

    try:
        blogger_id = int(value)
    except (TypeError, ValueError):
        return None

    if blogger_id <= 0:
        return None

    return blogger_id


# 按id查一个博主并且转成可输出的字典，查不到就返回None，接收cursor是为了公用路由已经打开的连接
def fetch_blogger(cursor, blogger_id):
    cursor.execute(
        """
        SELECT
            id, 
            name,
            sector,
            observe_start_date,
            DATEDIFF(CURDATE(), observe_start_date) AS observe_days,
            created_at,
            updated_at
        FROM bloggers
        WHERE id = %s
        """,
        (blogger_id,)
    )
    row = cursor.fetchone()

    if row is None:
        return None

    return serialize_blogger(row)


# 解析更新博主
def parse_update_blogger_payload():
    # 解析请求体，如果请求体不是合法JSON不抛出异常则是返回None
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return None, error(
            code='VALIDATION_ERROR',
            message='请求体必须是JSON对象',
            details=[],
            http_status=400
        )

# 获取名称、所属板块、观察开始日期等字段
    name = data.get('name')
    sector = data.get('sector')
    observe_start_date = data.get('observe_start_date')
    # 初始化details为空列表
    details= []

# 校验字段并且去除字符串首尾空白，并且将错误信息添加进details内
    if not isinstance(name, str) or not name.strip():
        details.append({'field': 'name', 'message': '博主名称不能为空'})

    if not isinstance(sector, str) or not sector.strip():
        details.append({'field': 'sector', 'message': '所属板块不能为空'})

# 校验观察开始日期字段，并且将开始日期转换为datetime类型，并且取日期date解析日期
# 【纠正】转换后取的是日期（date），不是 datetime；“收集日期”应为“解析日期”
    if not isinstance(observe_start_date, str):
        details.append({'field': 'observe_start_date', 'message': '观察开始日不能为空'})
    else:
        try:
            observe_start_date = datetime.strptime(
                observe_start_date,
                "%Y-%m-%d"
            ).date()
        except ValueError:
            details.append(
                {
                    'field': 'observe_start_date',
                    'message': '观察开始日格式必须是 YYYY-MM-DD'
                }
            )

    if details:
        return None, error(
            code='VALIDATION_ERROR',
            message='参数校验失败',
            details=details,
            http_status=400
        )

# 返回统一python字典格式，并且对字段进行去除首尾空白操作
    return {
        'name': name.strip(),
        'sector': sector.strip(),
        'observe_start_date': observe_start_date
    }, None


# 处理GET请求，URL路径为api...按接口路径里的id查询单个博主
# 【纠正】这里没有“用户表”。这个接口按路径里的 id 查询单个博主；路径是 /api/v1/bloggers/<blogger_id>
@bloggers_bp.get('/api/v1/bloggers/<blogger_id>')
def get_blogger(blogger_id):
    # 率先声明blogger_id是从函数parse_blogger_id中获取
    blogger_id = parse_blogger_id(blogger_id)

# 对blogger_id进行参数校验，如果不存在返回错误格式
    if blogger_id is None:
        return error(
            code='VALIDATION_ERROR',
            message='参数校验失败',
            details=[
                {
                    'field': 'blogger_id',
                    'message': '博主ID必须为正整数'
                }
            ],
            http_status=400
        )

# 获取数据库连接对象，使用get_connection获取数据库连接对象
    conn = get_connection()

    try:
        # with语句创建游标对象，执行SQL操作
        with conn.cursor() as cursor:
            data = fetch_blogger(cursor, blogger_id)
    finally:
        conn.close()

    if data is None:
        return error(
            code='BLOGGER_NOT_FOUND',
            message='博主不存在',
            details=[],
            http_status=404
        )

# 返回统一成功响应格式，并传入数据
    return success(data=data)


# 定义路由处理函数处理PUT请求，并返回bloggers表中的blogger_id
@bloggers_bp.put('/api/v1/bloggers/<blogger_id>')
def update_blogger(blogger_id):
    # blogger_id从函数parse_blogger_id中获取已经存在的blogger_id
    blogger_id = parse_blogger_id(blogger_id)

# 校验blogger_id的失败情况下返回错误响应格式
    if blogger_id is None:
        return error(
            code='VALIDATION_ERROR',
            message='参数校验失败',
            details=[
                {
                    'field': 'blogger_id',
                    'message': '博主ID必须为正整数'
                }
            ],
            http_status=400
        )

# 解包，将变量赋予存在的函数变量parse_uodate_blogger_payload
    payload, error_response = parse_update_blogger_payload()

# 如果存在错误响应直接返回错误响应不再继续执行
    if error_response is not None:
        return error_response

# 使用get_connection函数获取数据库连接
    conn = get_connection()

    try:
        # with语句创建游标对象，执行SQL操作
        with conn.cursor() as cursor:
            # 游标执行查询blogger_id操作
            cursor.execute(
                'SELECT id FROM bloggers WHERE id = %s',
                (blogger_id,)
            )
            # 获取查询结果的第一行数据
            row = cursor.fetchone()

# 对获取数据进行错误响应处理
            if row is None:
                return error(
                    code='BLOGGER_NOT_FOUND',
                    message='博主不存在',
                    details=[],
                    http_status=404
                )

# 游标执行SQL语句操作获取name字段
            cursor.execute(
                """
                SELECT id
                FROM bloggers
                WHERE name = %s AND id <> %s
                LIMIT 1
                """,
                (payload['name'], blogger_id)
            )
            # 收集获取到的重复博主名称
            duplicated_row = cursor.fetchone()

            if duplicated_row is not None:
                return error(
                    code='BLOGGER_NAME_DUPLICATED',
                    message='博主名称已存在',
                    details=[],
                    http_status=409
                )

# 游标执行对已存在名称、所属板块、观察开始日期字段的更新操作
            cursor.execute(
                """
                UPDATE bloggers
                SET name = %s,
                    sector = %s,
                    observe_start_date = %s
                WHERE id = %s
                """,
                (
                    payload['name'],
                    payload['sector'],
                    payload['observe_start_date'],
                    blogger_id
                )
            )
            conn.commit()
            data = fetch_blogger(cursor, blogger_id)
    finally:
        conn.close()

    return success(data=data)

# 定义路由处理DELETE请求，并删除这个博主，同事删除他在操作记录表和初始持仓表里的数据
@bloggers_bp.delete('/api/v1/bloggers/<blogger_id>')
def delete_blogger(blogger_id):
    blogger_id = parse_blogger_id(blogger_id)

    if blogger_id is None:
        return error(
            code='VALIDATION_ERROR',
            message='参数校验失败',
            details=[
                {
                    'field': 'blogger_id',
                    'message': '博主ID必须为正整数'
                }
            ],
            http_status=400
        )

# get_connection函数获取数据库连接
    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                'SELECT id FROM bloggers WHERE id = %s',
                (blogger_id,)
            )
            row = cursor.fetchone()

            if row is None:
                return error(
                    code='BLOGGER_NOT_FOUND',
                    message='博主不存在',
                    details=[],
                    http_status=404
                )

# 游标执行从操作、初始仓、博主表中删除blogger_id字段
            cursor.execute(
                'DELETE FROM operations WHERE blogger_id = %s',
                (blogger_id,)
            )

            cursor.execute(
                'DELETE FROM initial_positions WHERE blogger_id = %s',
                (blogger_id,)
            )
            cursor.execute(
                'DELETE FROM bloggers WHERE id = %s',
                (blogger_id,)
            )
            conn.commit()
    finally:
        conn.close()

    return success(data={})

