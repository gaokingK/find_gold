# 全局异常处理器的注册中心，目的是为了利用Flask的拦截机制，将HTTP协议级别的标准错误如 400、500..
# 拦截下来，重写为项目自定义的标准化JSON响应格式，统一前端解析规范，避免泄露底层代码堆栈
# 为了不让前端看到报错，也就是上一句说的泄露信息
# 全局异常拦截，在app/__init__.py里面出现的全局异常拦截器 register_error_handlers(app)
# 关键字：拦截、触发、重写错误、包装处理
# 所以可以理解成接受Flask框架跑来的错误，决定怎么向外界输出

from flask import Flask 
# 调用此模块的目的是为了返回app下工具层响应的统一返回格式，如果不这样做的话，会造成返回格式错乱
# 以防前端看到各种各样或者格式不一样导致的错误码
from app.utils.responses import error


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(400)
    def handle_bad_request(e):
        return error(
            code="INVALID_JSON",
            message="请求体不是合法的JSON",
            http_status=400,
        )

    @app.errorhandler(404)
    def handle_not_found(e):
        return error(
            code="ENDPOINT_NOT_FOUND",
            message="请求路劲不存在",
            http_status=404,
        )

    @app.errorhandler(405)
    def handle_method_not_allowed(e):
        return error(
            code="METHOD_NOT_ALLOWED",
            message="请求方法不被允许",
            http_status=405,
        )

    @app.errorhandler(415)
    def handle_unsuppported_media_type(e):
        return error(
            code="INVALID_JSON",
            message="请求头 Content-Type 必须是 application/json",
            http_status=400,
        )

    @app.errorhandler(500)
    def handle_internal_error(e):
        return error(
            code="INTERNAL_ERROR",
            message="服务器内部错误",
            http_status=500,
        )

# 该模块实现了应用的全局异常兜底机制
# 采用Flask的@app.errorhandler装饰器模式，集中注册了针对HTTP协议层常见错误的拦截器
# 核心作用：安全防御，防止服务器底层堆栈信息泄露给客户端
# 契约规范：将框架原生的HTML错误页强制重写为标准的JSON结构，通过error()方法封装，极大降低了前端
# 处理不同错误格式的复杂度
# 统一溯源：利用自定义的code字段，方便开发和运维日志中快速定位错误类型