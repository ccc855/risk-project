
#作用：读01_prep.py清洗后的数据、选变量、WOE编码、训练LR/GBDT、输出AUC/KS，并存盘给03打分用
import os
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score, roc_curve
import lightgbm as lgb
import joblib

OUT = Path(r"C:\Users\cj\Desktop\risk-project\model\out")
df = pd.read_csv(OUT / "clean.csv", encoding="utf-8-sig")

#自检输出特征表形状和坏客户率
print(df.shape, df["label"].mean().round(4))

#变量清单：7个数值变量 + 1个类别变量
NUM = ["util_rate", "dti", "current_debt", "age",
       "monthly_income", "credit_limit", "family_size"]
CAT = ["income_bin"]
FEATS = NUM + CAT

#把标签统一成整型，再输入到下面的sklearn分类器里
y = df["label"].astype(int)

#数据划分成训练集和测试集：7:3，按坏账率分层，保证两边坏账比例一致
idx_tr, idx_te = train_test_split(
    df.index, test_size=0.3, random_state=42, stratify=y
)

tr, te = df.loc[idx_tr], df.loc[idx_te]

#WOE编码：把所有特征归一化到一个维度
#先给每个特征分箱，然后算每箱的WOE，用WOE代替原特征值
def fit_woe(s, target, bins=5):
    v = s.dropna()

    #按分位数找每箱的边界
    edges = np.unique(np.quantile(v, np.linspace(0, 1, bins + 1)))

    #左右边界设为正负无穷，避免测试集上的数据在分箱边界外
    edges[0], edges[-1] = -np.inf, np.inf

    #按照刚才找到的分箱边界来分箱
    b = pd.cut(s, bins=edges).astype(str)

    tmp = pd.DataFrame({"bin": b, "y": target})
    #按分箱分组，算出每箱的坏人数和总人数
    g = tmp.groupby("bin")["y"].agg(bad="sum", cnt="count")
    #算出每箱的好人数
    g["good"] = g["cnt"] - g["bad"]

    n = len(g)
    #算每箱坏人数占总坏人的比例（+0.5 是拉普拉斯平滑，防止某箱0坏人时取对数报错）
    bad_pct = (g["bad"] + 0.5) / (g["bad"].sum() + 0.5 * n)
    good_pct = (g["good"] + 0.5) / (g["good"].sum() + 0.5 * n)
    woe = np.log(bad_pct / good_pct)

    #每箱的坏人数/总人数/坏账率，03写报告时做"阈值判断"用
    stats = {str(k): {"bad": int(b), "cnt": int(c2), "rate": round(b / c2 * 100, 2)}
             for k, b, c2 in zip(g.index, g["bad"], g["cnt"])}
    return edges, woe.to_dict(), stats

#返回每箱对应的WOE值
def transform_woe(s, edges, woe_map):
    return pd.cut(s, bins=edges).astype(str).map(woe_map).fillna(0.0)

#对每个变量跑一遍数值转换
Xtr = pd.DataFrame(index=tr.index)
Xte = pd.DataFrame(index=te.index)

#★关键改动：把每个特征的分箱边界和WOE对照表收进字典永久保管
#  否则 edges / mp 会被下一轮循环覆盖，03给新客户打分时就没有原始口径了
EDGES, WOEMAP = {}, {}
BINSTAT = {}                             #每箱的坏账率，报告里做阈值判断用
for c in NUM:
    edges, mp, st = fit_woe(tr[c], tr["label"]) #只用训练集分箱和求WOE
    EDGES[c], WOEMAP[c], BINSTAT[c] = edges, mp, st
    Xtr[c] = transform_woe(tr[c], edges, mp)
    Xte[c] = transform_woe(te[c], edges, mp)

#类别变量income_bin单独一层，因为它没法切分位
t = pd.DataFrame({"v": tr["income_bin"].astype(str), "y": tr["label"]})
g = t.groupby("v")["y"].agg(bad="sum", cnt="count")
g["good"] = g["cnt"] - g["bad"]
n = len(g)
bad_pct  = (g["bad"]  + 0.5) / (g["bad"].sum()  + 0.5 * n)
good_pct = (g["good"] + 0.5) / (g["good"].sum() + 0.5 * n)
mp = np.log(bad_pct / good_pct).to_dict()
WOEMAP["income_bin"] = mp          #★同样要存，03要用
BINSTAT["income_bin"] = {str(k): {"bad": int(b), "cnt": int(c2), "rate": round(b / c2 * 100, 2)}
                         for k, b, c2 in zip(g.index, g["bad"], g["cnt"])}

Xtr["income_bin"] = tr["income_bin"].astype(str).map(mp).fillna(0.0)
Xte["income_bin"] = te["income_bin"].astype(str).map(mp).fillna(0.0)

#两个模型：逻辑回归和lightGBM
#先把标签值转成整型
ytr, yte = tr["label"].astype(int), te["label"].astype(int)

#Pipeline就是把下面两步操作串成一条流水线
lr = Pipeline([
    ("sc", StandardScaler()), #标准化：每个数减均值再除以标准差
    ("m", LogisticRegression(max_iter=1000)),
])

lr.fit(Xtr, ytr)
#返回两列（好/坏的概率），[:,1]表示取第二列，也就是坏客户的概率
p_lr = lr.predict_proba(Xte)[:, 1]
p_lr_tr = lr.predict_proba(Xtr)[:, 1]   #训练集的分数，算PSI要用

lgbm = lgb.LGBMClassifier(
    n_estimators=300,        #300棵树接力
    learning_rate=0.05,      #每棵只执行5%的修正量，小步慢走防过拟合
    num_leaves=31,           #一棵树最多31个叶子
    min_child_samples=50,    #一个叶子至少50人支撑，防止背样本
    subsample=0.8,           #每棵树随机看80%的样本
    colsample_bytree=0.8,    #每棵树随机看80%的特征
    random_state=42,
    verbose=-1,
)
lgbm.fit(Xtr, ytr)
p_lgb = lgbm.predict_proba(Xte)[:, 1]

#评估
def ks_score(y_true, p):
    fpr, tpr, _ = roc_curve(y_true, p)
    return float(np.max(tpr - fpr))

rows = []
for name, p in [("LR", p_lr), ("LGB", p_lgb)]:
    auc = roc_auc_score(yte, p)
    ks = ks_score(yte, p)
    print(f"{name}: AUC={auc:.4f} KS={ks:.4f} Gini={2*auc-1:.4f}")
    rows.append({"指标": name, "AUC": round(auc, 4), "KS": round(ks, 4),
                 "Gini": round(2 * auc - 1, 4), "PSI": None})

#十分位表：验排序能力，坏账率应该从低到高一路爬
d = pd.DataFrame({"p": p_lr, "y": yte.values}, index=te.index)
d["dec"] = pd.qcut(d["p"], 10, labels=False, duplicates="drop")
print(d.groupby("dec")["y"].agg(人数="count", 坏="sum",
                                坏账率=lambda s: round(s.mean()*100, 2)))

def psi(base, new, bins=10):
    qs = np.quantile(base, np.linspace(0, 1, bins + 1))
    qs[0], qs[-1] = -np.inf, np.inf
    a = np.histogram(base, bins=qs)[0] / len(base)
    b = np.histogram(new, bins=qs)[0] / len(new)
    a, b = np.clip(a, 1e-6, None), np.clip(b, 1e-6, None)
    return float(np.sum((a - b) * np.log(a / b)))

#PSI：训练集和测试集的分布差多少，<0.1 说明模型稳定
PSI = psi(p_lr_tr, p_lr)
print(f"PSI(训练 vs 测试) = {PSI:.4f}")
rows.append({"指标": "PSI", "AUC": None, "KS": None, "Gini": None, "PSI": round(PSI, 4)})

#----------- 评分刻度：把概率翻成人话分数 -----------
#规矩：好坏各占一半(50%)时给500分；坏账率每减半，加50分
A, B = 500.0, 50.0 / np.log(2)

def to_score(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)   #夹一下，防止 log(0) 炸掉
    return A - B * np.log(p / (1 - p))

score_te = to_score(p_lr)

#五档切点：测试集分数的 20/40/60/80 分位，保证每档人数均匀
CUTS = np.quantile(score_te, [0.2, 0.4, 0.6, 0.8])
LVLS = ["E", "D", "C", "B", "A"]   #分数越低越差，所以标签顺序要反着写

d["score"] = score_te
d["lvl"] = pd.cut(score_te, [-np.inf] + list(CUTS) + [np.inf], labels=LVLS)

#每一档回头算真实违约率，这是报告里最有说服力的一张表
lvl_table = d.groupby("lvl", observed=False)["y"].agg(
    人数="count", 坏="sum", 逾期率=lambda s: round(s.mean() * 100, 2))
print("\n五档违约率表：")
print(lvl_table)
print("档位切点：", np.round(CUTS, 1))

#把测试集每个人的成绩落盘，03 直接查表，不用重训
pred = pd.DataFrame({
    "cust_id": te["cust_id"].values,
    "p_lr": np.round(p_lr, 6),
    "p_lgb": np.round(p_lgb, 6),
    "score": np.round(score_te, 1),
    "lvl": np.asarray(d["lvl"]),
    "label": yte.values,
})
pred.to_csv(OUT / "test_pred.csv", index=False, encoding="utf-8-sig")

pd.DataFrame(rows).to_csv(OUT / "metrics.csv", index=False, encoding="utf-8-sig")

#----------- 全部打包装盘，03 只需要 load 这一个文件 -----------
joblib.dump({
    "lr": lr,                     #逻辑回归（含标准化器）
    "lgbm": lgbm,                 #LightGBM
    "edges": EDGES,               #每个特征的分箱边界
    "woe": WOEMAP,                #每箱对应的WOE值
    "binstat": BINSTAT,           #每箱的坏账率（阈值判断用）
    "feats": FEATS,
    "num": NUM,
    "cat": CAT,
    "score_A": A,
    "score_B": B,
    "cuts": [float(x) for x in CUTS],
    "levels": LVLS,
    "lvl_table": lvl_table.reset_index().rename(columns={"lvl": "等级"}).to_dict("records"),
}, OUT / "model.pkl")

print("\n已存盘：model.pkl / test_pred.csv / metrics.csv")
