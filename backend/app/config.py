# 实现基础设施与业务逻辑的解耦，基础设施防御，藏密码、连数据库等
import os

# DictCursor游标类，提升了读取代码的安全性和可维护性
from pymysql.cursors import DictCursor

DB_CONFIG = {
    'host': os.environ.get('DB_HOST', "127.0.0.1"),
    'port': int(os.environ.get('DB_PORT', 3306)),
    'user': os.environ.get('DB_USER', 'root'),
    # 避免了密码写在代码里面，如果Git的时候以防万一造成mysql密码的泄露
    'password': os.environ.get('DB_PASSWORD', ''),
    'database': os.environ.get('DB_NAME', 'fund_db'),
    'charset': 'utf8mb4',
    'cursorclass': DictCursor
}