#作用：从特征宽表取数、泄露体检、缺失/异常处理、分箱算IV、输出IV表
#和清洗后数据
import os
from pathlib import Path
from urllib.parse import quote_plus

import numpy as np
import pandas as pd
from sqlalchemy import create_engine

pwd = os.environ.get("MYSQL_PWD")
if not pwd:
    raise SystemExit("请现在终端设置MYSQL_PWD")

engine = create_engine(
    f"mysql+pymysql://root:{quote_plus(pwd)}@127.0.0.1:3306/risk_project?charset=utf8mb4")

OUT = Path(r"C:\Users\cj\Desktop\risk-project\model\out")
OUT.mkdir(parents=True, exist_ok=True)

#1.取数+第一道体检
df = pd.read_sql("SELECT * FROM feature_wide", engine)

print("形状：", df.shape)
print(df["label"].value_counts().sort_index())

#2.泄露体检：先找到和标签含义一样的特征，把它们剔除，
#否则训练的时候会出现标签泄露
print(pd.crosstab(df["label"], df["od_cnt"] > 0, margins=True))

#3.特征分组
#申请/账务类，建模时点可得，审批时就能拿到的特征
FEAT_APP = ["credit_limit","current_debt","util_rate","dti","acct_age_months",
            "age","monthly_income","family_size"]

#观察期内行为，可用
FEAT_TXN = ["txn_cnt_3m", "txn_amt_3m", "txn_amt_std",
            "days_since_last_txn", "txn_cnt_per_month"]

#还款行为，泄露，只做对照
FEAT_REPAY = ["od_cnt", "first_od_month", "max_consecutive_od",
              "od_amt_ratio", "od_flag_3m"]

#列表‘+’是拼接，得到18个变量
FEAT_ALL = FEAT_APP + FEAT_TXN + FEAT_REPAY

#4.缺失率盘查
#输出上面18个特征每个对应的缺失率，按值倒序输出
miss = df[FEAT_ALL].isna().mean().sort_values(ascending=False)
print((miss * 100).round(2).to_string())

#5.异常值处理
# 1) 不可能的年龄：只有 1 条 age=0，置为缺失，不编造数值
n_bad = int((df["age"] < 18).sum())
df.loc[df["age"] < 18, "age"] = np.nan
print(f"age<18 置为缺失：{n_bad} 条")

# 2) 只对明显右偏的比率型变量封上界
hi = df["dti"].quantile(0.99)
n_cap = int((df["dti"] > hi).sum())
df["dti"] = df["dti"].clip(upper=hi)
print(f"dti 封上界 {hi:.2f}，影响 {n_cap} 条")

#6.分箱+IV函数
def calc_iv(d, col, target="label", bins=5):
    t = d[[col, target]].copy()

    if pd.api.types.is_numeric_dtype(t[col]) and t[col].nunique() > bins:
        t["bin"] = pd.qcut(t[col], q=bins, duplicates="drop")
    else:
        t["bin"] = t[col]

    t["bin"] = t["bin"].astype(str)

    #按箱分组，对标签列做两个聚合，算一下每箱的坏人数和总人数
    g = t.groupby("bin")[target].agg(bad="sum", cnt="count")
    #求好人数=总人数-坏人数
    g["good"] = g["cnt"] - g["bad"]

    n=len(g) #箱数
    #分子+0.5是防止某箱坏人数为0，一旦是0，下一行log(0)就是负无穷，整个IV没法算
    #分子+0.5，分母对应也得加
    bad_pct = (g["bad"] + 0.5) / (g["bad"].sum() + 0.5 * n)
    good_pct = (g["good"] + 0.5) / (g["good"].sum() + 0.5 * n)

    woe = np.log(bad_pct / good_pct)

    iv = ((bad_pct - good_pct) * woe).sum()

    g["woe"] = woe.round(4)
    g["bad_rate"] = (g["bad"] / g["cnt"] * 100).round(2)

    return round(iv, 4), g.reset_index()

#跑全量特征+存盘
rows = []
for c in FEAT_ALL:
    iv, _ = calc_iv(df, c)
    rows.append((c, iv))

iv_df = pd.DataFrame(rows, columns=["feature", "iv"]).sort_values("iv",ascending=False)
print(iv_df.to_string(index=False))

iv_df.to_csv(OUT / "iv_table.csv", index=False, encoding="utf-8-sig")
df.to_csv(OUT / "clean.csv", index=False, encoding="utf-8-sig")