#作用：执行SQL文件+核对行数，不做任何特征计算
import os
from pathlib import Path
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text

pwd = os.environ["MYSQL_PWD"]
url = f"mysql+pymysql://root:{quote_plus(pwd)}@127.0.0.1:3306/risk_project?charset=utf8mb4"
engine = create_engine(url, pool_pre_ping=True)

sql_file = Path(r"C:\Users\cj\Desktop\risk-project\sql\03_feature_wide.sql")
script = sql_file.read_text(encoding="utf-8")     # 读整个文件

# 按分号切成一条条语句；本项目 SQL 的字符串里没有分号，这样切足够安全
stmts = [s.strip() for s in script.split(";") if s.strip()]

with engine.begin() as conn:        # begin() 一起提交，中途报错整体回滚，不留半截表
    for i, s in enumerate(stmts, 1):
        conn.execute(text(s))
        print(f"[{i}/{len(stmts)}] 已执行：{s.splitlines()[0][:40]}")
    # 注意：SET @obs 和 INSERT 在同一个连接里按顺序执行，会话变量才生效

checks = [
    ("宽表行数",              "SELECT COUNT(*) FROM feature_wide", 20000),
    ("去重客户数",            "SELECT COUNT(DISTINCT cust_id) FROM feature_wide", 20000),
    ("逾期期次合计",          "SELECT SUM(od_cnt) FROM feature_wide", 9629),
    ("有逾期的客户数",        "SELECT COUNT(*) FROM feature_wide WHERE od_cnt > 0", 4431),
    ("额度为0导致的NULL使用率", "SELECT COUNT(*) FROM feature_wide WHERE util_rate IS NULL", 223),
]
# 每一条都把"预期值"写死：数字不对立刻报出来，不用肉眼看

with engine.connect() as conn:
    for name, sql, expect in checks:
        got = conn.execute(text(sql)).scalar()
        flag = "OK " if got == expect else "!! "
        print(f"{flag}{name}：实际 {got} / 预期 {expect}")