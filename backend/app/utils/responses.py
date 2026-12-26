# 此文件是有关于funds框架的前后端数据交互契约的统一，定义并强制执行前后端数据交互契约
# 防止数据响应格式错乱
# 关键字：契约统一、前后端数据交互契约的统一、简化调用接口、信封模式、默认参数陷阱防御

# 导入所需要的响应格式模块
from flask import jsonify
# jsonify将python字典转换为JSON字符串，自动设置HTTP响应头，如果是纯python，标准库用json.dumps()

# 定义一个关于成功响应的函数，返回包含一个关于code,message,data的JSON对象
def success(data=None):
    # 因为success永远代表成功HTTP 200，所以code写死为０，message写死为ok,不需要让调用者每次调success
    # 的时候还要去传一遍code/message，极大地减少了代码的冗余，这是简化调用接口
    return jsonify(
        {
            'code': 0,
            'message': 'ok',
            # 保持数据结构的稳定性。强制返回{}或[]，能保证前后端拿到的一定是对象类型
            'data': data if data is not None else {}
        }
    )

# 定义一个关于错误响应的函数，返回包含一个关于code,message,details的JSON对象
# 默认参数陷阱防御，这是python中经典的可变默认参数陷阱
# 会引发极难的脏数据BUg，因为list在python中是可变的，当新数据传入的时候会残留上次的数据。
# 必须赋值为None，之后在函数内部将其转为[],确保每次调用都是全新的、干净的list
def error(code, message, details=None, http_status=400):
    if details is None:
        details = []

# 信封模式：前端拿到统一的信封后,先看邮戳code，如果是0，就拆开data；如果是别的就看details/message
    return jsonify(
        {
            'code': code,
            'message': message,
            'details': details
        }
        # 此处写http_status是为了后端返回HTTP码的时候根据实际情况定义 防止硬编码的情况出现
        # 参数化配置
    ), http_status