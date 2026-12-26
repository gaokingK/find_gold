# 此文件的目的是核心数据访问层工具集
# 如果没有写该文件的话会造成所有的数据聚集在一个文件里面，比较混乱失去了Flask框架的意义

# 首先导入所需的日期模块
from datetime import date, datetime


# 负责日期的容错降级与解析
def parse_snapshot_date(raw_snapshot_date):
    # 判断所传参数是否存在，如果不存在返回传入的默认值
    if raw_snapshot_date in (None, ""):
        # 返回当天的调用日期
        return date.today()

# 精准拦截TypeError/ValueError防止非法字符串引发500崩溃；使用date()去除时间部分，确保与数据库
# DATA类型严格对齐
    try:
        # 对日期进行类型转换，调用datetime的模块进行解析字符串，将日期转换为程序能计算的时间
        return datetime.strptime(
            raw_snapshot_date,
            "%Y-%m-%d"
            # 调用date()方法就是从完整的datetime对象中剥离掉时间部分，只保留日期部分，返回一个纯粹
    # 的date对象,为了确保后续传给数据库的参数类型和数据库字段类型绝对精准匹配，避免因多出个00:00:00
    # 导致时区或比较逻辑出错
        ).date() 
    # 精准异常捕获，对数据进行异常兜底处理，防御非法输入
    except (TypeError, ValueError):
        return None


 
def get_initial_positions(cursor, blogger_id, snapshot_date):
    # 触发游标执行SQL语言
    cursor.execute(
        # 此SQL语言是为了将初始持仓和funds以及blogger_id内部添加进快照日期，将他们连接起来
        # 这样传入新数据的时候可以做到统一更新
        """
        SELECT 
            ip.id,
            ip.blogger_id,
            ip.fund_id,
            ip.shares,
            ip.cost_amount,
            ip.record_date,
            f.name AS fund_name,
            f.fund_code
        FROM initial_positions AS ip
        JOIN funds AS f ON f.id = ip.fund_id
        WHERE ip.blogger_id = %s
          AND ip.record_date <= %s
        ORDER BY ip.fund_id, ip.record_date, ip.id
        """,
        # 这样以元组的方式写 我们要想到考虑到元组的不可变性
        (blogger_id, snapshot_date)
    )
    # 通过游标获取所有行处理好的数据，否则回造成处理的数据也找不到的情况
    return cursor.fetchall()


# 和上面的函数一起利用参数化查询构建安全的SQL语句，获取指定博主在快照日期之前的持仓与交易流水
# 确保数据一致性
def get_operations(cursor, blogger_id, snapshot_date):
    cursor.execute(
        """
        SELECT 
            o.id,
            o.blogger_id,
            o.fund_id,
            o.operation_type,
            o.operation_date,
            o.shares,
            o.amount,
            f.name AS fund_name,
            f.fund_code
        FROM operations AS o
        JOIN funds AS f ON f.id = o.fund_id
        WHERE o.blogger_id = %s
          AND o.operation_date <= %s
        ORDER BY o.fund_id, o.operation_date, o.id
        """,
        (blogger_id, snapshot_date)
    )
    return cursor.fetchall()

 
def get_nav_on_date_map(cursor, fund_ids, nav_date):
    # 将fund_ids写成list的类型 属于类型转换，我们要考虑到List的不可变，其原因是数据是动态的
    # 一直更新的情况下，如果写成可变类型会报TypeError类型的错误，不便于代码的维护增加工作量
    fund_id_list = list(fund_ids)

# 快速失败原则。如果传入的时空列表，生成的SQL就会变成IN()，在大多数数据库中都是语法错误。提前拦截
# 省去了数据库一次无用的网络开销，也防止了报错
    if not fund_id_list:
        # 传入的fund_ids可能是一个生成器，集合或者元组。需要把它强制转成List是因为后面代码需要用
        # len(fund_id_list)获取长度和乘以星号解包操作，生成器和集合不支持索引或长度计算，转成
        # list是为了保证数据结构的确定性
        return {}
    
# ？？请详细解释，我知道大概是将逗号添加进每个占位符%s的后面，如果报错的时候后端可以一下看到具体
# 的报错位置，
    placeholders = ",".join(["%s"] * len(fund_id_list))

    cursor.execute(
        # 将SQL格式化 ，但是我不知到具体原因，不过我知道可以考虑格式化的好处
        f"""
        SELECT 
            fund_id,
            nav_date,
            nav
        FROM nav_history
        WHERE fund_id IN ({placeholders})
          AND nav_date = %s
        """,
        # 将fund_id, nav_date，nav这些数据从nav_history里面来，然后使用WHERE子句对fund_id
        # IN(...)SQL语句的动态构造，这种写法在保持参数化查询，方式SQL注入的前提下实现了数量上的动态适配
        # 可迭代对象的解包
        (*fund_id_list, nav_date)
    )

# python字典推导式。把查出来的结果变成一个哈希表。这样设计的目的：后续的业务代码需要根据特定的fund_id
# 去匹配当天的净值。如果是列表，每次匹配都要用for循环遍历；转成字典后，直接dict[fund_id]既可以
# 秒级获取。这叫做空间换时间的性能优化
    return {
        row["fund_id"]: row
        for row in cursor.fetchall()
    }
