# 此工厂函数的核心目的是完成Flask应用实例的初始化、全局扩展的配置，以及各业务模块蓝图的集中注册
# 最终可返回一个可悲WSGI服务器调用的应用对象

from flask import Flask 
from flask_cors import CORS
from app.utils.error_handlers import register_error_handlers

from app.routes.health import health_bp
from app.routes.bloggers import bloggers_bp
from app.routes.funds import funds_bp
from app.routes.initial_positions import initial_positions_bp
from app.routes.operations import operations_bp
from app.routes.nav_history import nav_history_bp
from app.routes.position_snapshots import position_snapshots_bp
from app.routes.returns import returns_bp
from app.routes.dashboards import dashboard_bp

def create_app() -> Flask:
    # 为什么不写在文件开头？
    # 测试友好：单元测试时候，可以传入不同的配置参数，创建多个独立的app实例，互不干扰
    # 避免循环导入
    app = Flask(__name__)
    # 全局异常拦截：不要把底层真实的错误堆栈直接抛给前端，如果设为True，用户传错参数，前端会看到
    # 红色的python代码，这是暴漏了代码路径术语安全泄露
    app.config["PROPAGATE_EXCEPTIONS"] = False

    CORS(
        app,
        resources={r"/*": {"origins": "http://localhost:5173"}},
        methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
        supports_credentials=False,
    )
# 注册全局异常处理器 接管函数return error(code....)
    register_error_handlers(app)

    app.register_blueprint(health_bp)
    app.register_blueprint(bloggers_bp)
    app.register_blueprint(funds_bp)
    app.register_blueprint(initial_positions_bp)
    app.register_blueprint(operations_bp)
    app.register_blueprint(nav_history_bp)
    app.register_blueprint(position_snapshots_bp)
    app.register_blueprint(returns_bp)
    app.register_blueprint(dashboard_bp)

    return app