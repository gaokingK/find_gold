# 此文件的目的： 分页参数和排序参数的契约解析与入参校验，是入口参数案件，防脏数据、防攻击
# 如果不写此文件会造成返回前端的数据出现某些空字符串或者是None、Null、0等的情况的混乱
# 不写此文件封装的话，会导致前后端数据交互契约不一致。后端直接会把这些脏数据拼接到SQL中，引发SQL异常
# 如果因为没有做边界限制导致数据库全表扫描，进而引发服务雪崩

# 导入request模块的目的是为了执行请求命令
# request全局上下文对象，用于获取HTTP请求的参数
from flask import request

# 定义最大分页大小常量为100，安全防线。防止DoS攻击和防内存溢出
MAX_PAGE_SIZE = 100


def parse_list_query_params(
        # 依赖注入的参数体现，没有死写在函数里，使得函数具备极高的复用性
        default_sort_by=None,
        allowed_sort_fields=None,
        default_order="desc"
):
    # 初始化容器，备忘录模式变体，不直接抛异常，收集所有错误一次性返回给前端。
    details = [] # 校验错误明细
    # 标准化参数字典
    params = {}

# 异常处理和数据清洗
# 先尝试获取并类型转换，如果转换失败则捕获异常，赋默认值，并将错误信息写入details然后进行业务边界校验
# 如果违规再次写入details
    try:
        # 获取的页数必须是Int类型，如果没传URl的page参数，默认给1
        page = int(request.args.get("page", 1))
        page_size = int(request.args.get("page_size", 20))
    # 异常元组，精准异常捕获
    # 防御非法输入、遵循代码规范、实现优雅降级
    except (TypeError, ValueError):
        # details 是代码里的变量名也就是列表容器，将校验失败的异常明细或错误上下文
        # 追加到错误收集列表中
        details.append(
            {
                "field": "page",
                "message": "page和page_size必须是整数"
            }
        )
        # 对传入的页数是否为0或者大于小于0的情况进行判断，如果不进行这一步会造成用户传入不存在或者
        # 过大过小页数的处理错误
        page = 0
        page_size = 0

# 边界校验防御，防止SQL注入和逻辑错误。如果没有这层校验，会导致计算偏移量时候出现负数，生成非法SQL
# 引起数据库报错
    if page <= 0:
        details.append(
            {
                "field": "page",
                "message": "page必须大于0"
            }
        )

# 函数的复合判断？
    if page_size <= 0 or page_size > MAX_PAGE_SIZE:
        details.append(
            {
                "field": "page_size",
                "message": f"page_size必须在1到{MAX_PAGE_SIZE}之间"
            }
        )

# 字典键获取关键字
    params["page"] = page
    params["page_size"] = page_size
    # 翻页计算
    params["offset"] = (page - 1) * page_size if page > 0 else 0 # 三元运算符

# 短路逻辑
    if allowed_sort_fields is None:
        return params, details

# SQl注入防御机制，参数映射与防注入校验
    sort_by = request.args.get("sort_by", default_sort_by)
    order = request.args.get("order", default_order)

    if sort_by in allowed_sort_fields:
        sort_column = allowed_sort_fields[sort_by]
    else:
        sort_column = None

# API容错设计，把允许的字段用顿号拼起来返回给前端，如果不这样写，前端字能看到排除错误，并不知道传什么
        allowed_text = "、 ".join(allowed_sort_fields.keys())
        details.append(
            {
                "field": "sort_by",
                "message": f"sort_by只允许 {allowed_text}"
            }
        )

    if order not in ("asc", "desc"):
        details.append(
            {
                "field": "order",
                "message": "order只允许asc或desc"
            }
        )

# 封装返回，将解析好的参数放入字典，将错误列表统一返回
    params["sort_by"] = sort_by
    params["sort_column"] = sort_column
    params["order"] = order

    return params, details


# 此文件的目的是为了对分页参数和排序参数的契约与参数校验为目的写的文件。此文件的逻辑我可以理解为：
# 首先引入Web上下文依赖以获取HTTP请求载荷，并定义全局配置常量作为系统的防御性边界
# 这是一个通用查询参数解析工具。它的设计初衷是为了收敛所有列表查询接口的入参处理逻辑，完成了从原始
# HTTP字符串到标准化SQL查询条件的桥接
# 为什么存在？
# 安全防御，通过MAX_PAGE_SIZE防止大结果集拖垮数据库；通过allowed_sort_fields白名单机制防止恶意的
# ORDER BY SQL 注入
# 契约统一，所有的接口报错格式和成功返回的参数字段高度一致
# 代码解耦，软件工程中经典的DRY原则
