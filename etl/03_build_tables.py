import os
import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from urllib.parse import quote_plus   # 把密码里的特殊字符转成 URL 编码

SAMPLE = r"C:\Users\cj\Desktop\risk-project\data\sample_20k.csv"
DB_USER = "root"
DB_HOST = "127.0.0.1"
DB_PORT = 3306
DB_NAME = "risk_project"
SEED = 42

#从环境变量读密码
password = os.environ["MYSQL_PWD"]
# 对密码做 URL 编码：@ -> %40，避免和连接串里的 @ 分隔符冲突
pwd_encoded = quote_plus(password)

#建连接引擎
# 连接串里用编码后的密码
engine = create_engine(
    f"mysql+pymysql://{DB_USER}:{pwd_encoded}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
)

#独立随机数生成器，传入固定种子
rng = np.random.default_rng(SEED)

#1.读入样本并编客户号
df = pd.read_csv(SAMPLE)
df = df.reset_index(drop=True)
df["cust_id"] = np.arange(1, len(df) + 1)

#2.组装cust_info客户基础信息（一人一行）
regions = ["华东", "华北", "华南", "西部"]

cust_info = pd.DataFrame({
    "cust_id": df["cust_id"],
    "age": df["age"],
    "monthly_income": df["MonthlyIncome"],
    "family_size": df["NumberOfDependents"],
    #编号除以4取余数映射到四个地区；用取模而非随机数，重跑结果不变
    "region": [regions[i % 4] for i in df["cust_id"]],
    "label": df["SeriousDlqin2yrs"],
})

#3.组装loan_acct授信账户
#收入缺失时，仅在“算额度”这个内部环节用样本中位数补上；客户表里的收入仍保留NULL
income_median = df["MonthlyIncome"].median()
income_imputed = df["MonthlyIncome"].fillna(income_median)

#收入倍数12~36个月，按种子随机
multiplier = rng.integers(12, 37, size=len(df))
#授信额度=月收入×收入倍数，保留两位小数
credit_limit = (income_imputed * multiplier).round(2)

#额度使用率截断到[0,1.5]，避免极端值把负债撑成负数或超大值
util = df["RevolvingUtilizationOfUnsecuredLines"].clip(0, 1.5)
#当前负债=额度*使用率
current_debt = (credit_limit * util).clip(lower=0).round(2)

#开户回溯6~60个月
months_back = rng.integers(6, 61, size=len(df))
#逐户算开户日期：今天减去对应月数
open_date = [pd.Timestamp("2026-11-26") - pd.DateOffset(months=int(m)) for m in months_back]

#期限从12/24/36/48/60中随机抽取
term_choices = np.array([12, 24, 36, 48, 60])
term_months = rng.choice(term_choices, size=len(df))

loan_acct = pd.DataFrame({
    "acct_id": np.arange(1, len(df) + 1),  # 账户编号从 1 递增
    "cust_id": df["cust_id"],               # 外键，挂到客户表
    "credit_limit": credit_limit,
    "current_debt": current_debt,
    "open_date": open_date,
    "term_months": term_months,
})

#4.组装repay_rec还款记录（每户12期，模拟生成）
repay_rows = [] #先用列表收集每期记录，最后一次性转DataFrame
rec_id = 1 #还款记录编号，全局递增

for _, row in df.iterrows(): #逐户遍历
    cid = row["cust_id"]
    debt = current_debt[row.name]
    term = term_months[row.name]
    due_amt = round(debt / term, 2) #每期应还

    #三档逾期次数相加，结合标签得到逾期期数，最多12期
    late_cnt = (row["NumberOfTime30-59DaysPastDueNotWorse"]
                + row["NumberOfTime60-89DaysPastDueNotWorse"]
                + row["NumberOfTimes90DaysLate"])
    overdue_periods = min(12, int(row["SeriousDlqin2yrs"]) + late_cnt)

    for period in range(1, 13):              # 一户固定 12 期
        is_overdue = period <= overdue_periods
        if is_overdue:
            # 按逾期档次给逾期天数：90+ 天 -> 90~120；60~89 -> 60~89；30~59 -> 30~59；其余 1~29
            if row["NumberOfTimes90DaysLate"] > 0:
                overdue_days = int(rng.integers(90, 121))
            elif row["NumberOfTime60-89DaysPastDueNotWorse"] > 0:
                overdue_days = int(rng.integers(60, 90))
            elif row["NumberOfTime30-59DaysPastDueNotWorse"] > 0:
                overdue_days = int(rng.integers(30, 60))
            else:
                overdue_days = int(rng.integers(1, 30))
            # 逾期越久，实还比例越低
            paid_amt = round(due_amt * (1 - overdue_days / 300), 2)
        else:
            overdue_days = 0
            paid_amt = due_amt                # 未逾期：全额还清

        repay_rows.append({
            "rec_id": rec_id,
            "cust_id": cid,
            "period_no": period,
            "due_amt": due_amt,
            "paid_amt": paid_amt,
            "overdue_days": overdue_days,
            "due_date": pd.Timestamp("2026-11-26") - pd.DateOffset(months=13 - period),
            "overdue_flag": 1 if overdue_days > 0 else 0,  # 逾期标记由天数派生，不手工编
        })
        rec_id += 1

repay_rec = pd.DataFrame(repay_rows)

#5.组装txn_flow交易流水（近90天，模拟生成）
txn_rows = []
txn_id = 1
txn_types = ["消费", "还款", "转账", "提现"]
channels = ["APP", "快捷支付", "网银", "线下"]

for _, row in df.iterrows():
    cid = row["cust_id"]
    n = int(rng.integers(5, 26))                              # 每户 5~25 笔
    days_ago = rng.integers(0, 90, size=n)                    # 距今 0~89 天内随机日期
    # 类型按权重抽：消费 50%、还款 20%、转账 20%、提现 10%
    types = rng.choice(txn_types, size=n, p=[0.5, 0.2, 0.2, 0.1])
    # 渠道按权重抽：APP 50%、快捷支付 30%、网银 15%、线下 5%
    chs = rng.choice(channels, size=n, p=[0.5, 0.3, 0.15, 0.05])

    for i in range(n):
        t = types[i]
        # 不同类型给不同金额区间
        if t in ("消费", "提现"):
            amt = round(rng.uniform(50, 3000), 2)
        elif t == "还款":
            amt = round(rng.uniform(500, 20000), 2)
        else:
            amt = round(rng.uniform(100, 10000), 2)
        txn_rows.append({
            "txn_id": txn_id,
            "cust_id": cid,
            "txn_date": pd.Timestamp("2026-11-26") - pd.Timedelta(days=int(days_ago[i])),
            "txn_amt": amt,
            "txn_type": t,
            "channel": chs[i],
        })
        txn_id += 1

txn_flow = pd.DataFrame(txn_rows)

#6.按外键顺序写入MySQL
#入库顺序必须先父表后子表：cust_info是父表，其余三张是子表
cust_info.to_sql("cust_info", engine, if_exists="append", index=False, chunksize=10000)
loan_acct.to_sql("loan_acct", engine, if_exists="append", index=False, chunksize=10000)
repay_rec.to_sql("repay_rec", engine, if_exists="append", index=False, chunksize=10000)
txn_flow.to_sql("txn_flow", engine, if_exists="append", index=False, chunksize=10000)

#7.行数核对
print("cust_info:", len(cust_info))
print("loan_acct:", len(loan_acct))
print("repay_rec:", len(repay_rec))
print("txn_flow:", len(txn_flow))