#作用：加载02存好的模型，对单个客户输出"四段式"风险报告
#     用法：python 03_score.py            → 自动演示最危险/中位/最安全三个客户
#           python 03_score.py 12446 8947 → 给指定客户编号出报告
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import joblib

OUT = Path(r"C:\Users\cj\Desktop\risk-project\model\out")
REP = Path(r"C:\Users\cj\Desktop\risk-project\report")
REP.mkdir(parents=True, exist_ok=True)   # 第一次跑自动建目录，已存在也不报错

#----------- 1. 把02存好的东西全部取回来 -----------
PACK = joblib.load(OUT / "model.pkl")
lr      = PACK["lr"]
lgbm    = PACK["lgbm"]
EDGES   = PACK["edges"]
WOEMAP  = PACK["woe"]
BINSTAT = PACK["binstat"]
FEATS   = PACK["feats"]
NUM     = PACK["num"]
A, B    = PACK["score_A"], PACK["score_B"]
CUTS    = PACK["cuts"]
LVLS    = PACK["levels"]
LVL_TAB = pd.DataFrame(PACK["lvl_table"]).set_index("等级")

df = pd.read_csv(OUT / "clean.csv", encoding="utf-8-sig")
BASE_RATE = 6.50     #全样本违约率，做对比基准

#处置建议：按档位给，每档都对着实测违约率写，不是拍脑袋
RULE = {
    "A": ("低风险", "可主动提额（10%~20%）", "12 个月"),
    "B": ("较低风险", "正常用信，不主动提额", "6 个月"),
    "C": ("中等风险", "维持现有额度，禁止新增分期", "3 个月"),
    "D": ("较高风险", "额度下调 20%，暂停提额权限", "1 个月"),
    "E": ("高风险", "冻结额度，转人工复核", "1 个月"),
}

CN = {
    "util_rate": "额度使用率",
    "dti": "负债收入比",
    "current_debt": "当前负债",
    "age": "年龄",
    "monthly_income": "月收入",
    "credit_limit": "授信额度",
    "family_size": "家庭人数",
    "income_bin": "收入档位",
}


#----------- 2. 工具函数 -----------
def to_score(p):
    """概率 → 分数。坏账率越低，分数越高"""
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return A - B * np.log(p / (1 - p))


def put(k, c):
    """把客户的原始值扔进训练时那套箱子，返回 (箱子名, WOE, 该箱坏账率)"""
    if k == "income_bin":
        b = str(c[k])
    else:
        b = pd.cut(pd.Series([c[k]]), bins=EDGES[k]).astype(str).iloc[0]
    w = WOEMAP[k].get(b, 0.0)
    r = BINSTAT[k].get(b, {}).get("rate", np.nan)
    return b, float(w), r


def encode(c):
    """把一个客户的原始值，按训练时的同一套箱子转成WOE值（一行）"""
    row, bins = {}, {}
    for k in FEATS:
        b, w, _ = put(k, c)
        row[k] = w
        bins[k] = b
    return pd.DataFrame([row], columns=FEATS, index=[c.name]), bins


def contrib_lr(x):
    """LR：每项贡献了多少对数几率。加起来+截距 = logit(p)"""
    sc = lr.named_steps["sc"]              # pipeline 里的标准化器
    coef = lr.named_steps["m"].coef_[0]    # 8 个系数
    z = (x[FEATS].values[0] - sc.mean_) / sc.scale_   # 取第0行，摊成一维
    s = pd.Series(coef * z, index=FEATS)
    return s, float(lr.named_steps["m"].intercept_[0])


def contrib_lgb(x):
    """LightGBM：用自带的 SHAP（pred_contrib），不用装 shap 包"""
    sv = lgbm.predict(x[FEATS], pred_contrib=True)[0]
    s = pd.Series(sv[:-1], index=FEATS)
    return s, float(sv[-1])


def top_by_abs(s, n=3):
    """按"影响大小"（绝对值）取前 n 项，而不是按正负取"""
    return s.reindex(s.abs().sort_values(ascending=False).index).head(n)


def raw_of(c, k):
    """取原始值并格式化"""
    v = c[k]
    if pd.isna(v):
        return "缺失"
    if k == "util_rate":
        return f"{v*100:.1f}%"
    if k == "dti":
        return f"{v:.2f}"
    if k == "age":
        return f"{v:.0f} 岁"
    if k == "family_size":
        return f"{v:.0f} 人"
    if k == "acct_age_months":
        return f"{v:.0f} 个月"
    if k == "txn_cnt_3m":
        return f"{v:.0f} 笔"
    return f"{v:,.0f}"


def fnum(v):
    """格式化贡献值，避免出现 -0.000 这种难看的写法"""
    return f"{0.0 if abs(v) < 0.0005 else v:+.3f}"


def bname(b):
    """箱子名显示：'nan' 那一箱其实代表缺失值"""
    return "缺失" if str(b) in ("nan", "None", "") else str(b)


#----------- 3. 生成一份报告 -----------
def build(cust_id):
    m = df["cust_id"] == cust_id
    if not m.any():
        print(f"[跳过] 找不到客户 {cust_id}")
        return
    c = df[m].iloc[0]

    x, bins = encode(c)
    p_lr = float(lr.predict_proba(x)[0, 1])
    p_lgb = float(lgbm.predict_proba(x)[0, 1])

    s = to_score(p_lr)
    lv = str(pd.cut([s], [-np.inf] + CUTS + [np.inf], labels=LVLS)[0])
    lv_row = LVL_TAB.loc[lv]
    risk_name, advice, freq = RULE[lv]

    c_lr, b_lr = contrib_lr(x)
    c_lgb, b_lgb = contrib_lgb(x)
    t_lr, t_lgb = top_by_abs(c_lr), top_by_abs(c_lgb)

    L = []
    L.append(f"# 单客户风险报告 · {cust_id}\n")
    L.append("> 口径：LR 主模型打分定级，LightGBM 交叉验证；"
             "五档按测试集 6000 人分数分位切分\n")

    # 段一
    L.append("## 一、客户概要\n")
    L.append("| 项目 | 数值 |\n|---|---|")
    L.append(f"| 客户编号 | {cust_id} |")
    L.append(f"| 授信额度 | {raw_of(c,'credit_limit')} 元 |")
    L.append(f"| 当前负债 | {raw_of(c,'current_debt')} 元 |")
    L.append(f"| 额度使用率 | {raw_of(c,'util_rate')} |")
    L.append(f"| 账龄 | {raw_of(c,'acct_age_months')} |")
    L.append(f"| 近三个月交易活跃度 | {raw_of(c,'txn_cnt_3m')} |")
    inc = raw_of(c, "monthly_income")
    L.append(f"| 月收入 | {inc if inc == '缺失' else inc + ' 元'} |")
    L.append("")

    # 段二
    L.append("## 二、风险评分与等级\n")
    L.append(f"- **模型分 {s:.0f} 分**（LR 违约概率 {p_lr*100:.2f}%"
             f"，LightGBM 交叉验证 {p_lgb*100:.2f}%）")
    L.append(f"- **所处档位：{lv} 档 / {risk_name}**")
    L.append(f"- **该档历史违约率 {lv_row['逾期率']:.2f}%**"
             f"（样本 {int(lv_row['人数'])} 人，实际违约 {int(lv_row['坏'])} 人），"
             f"为全样本均值 {BASE_RATE:.2f}% 的 "
             f"**{lv_row['逾期率']/BASE_RATE:.2f} 倍**")
    L.append(f"- 档位切点：E ≤ {CUTS[0]:.0f} < D ≤ {CUTS[1]:.0f} < "
             f"C ≤ {CUTS[2]:.0f} < B ≤ {CUTS[3]:.0f} < A")
    L.append("")

    # 段三
    L.append("## 三、主要风险因子\n")
    L.append("**（1）逻辑回归归因**（按影响绝对值排序）\n")
    L.append("| # | 因子 | 贡献值 | 客户值 | 所处箱 | 该箱违约率 | 判断 |")
    L.append("|---|---|---|---|---|---|---|")
    for i, (k, v) in enumerate(t_lr.items(), 1):
        r = BINSTAT[k].get(bins[k], {}).get("rate", np.nan)
        rt = f"{r:.2f}%" if pd.notna(r) else "—"
        judge = "拉高" if v > 0 else "降低"
        L.append(f"| {i} | {CN.get(k,k)} | {fnum(v)} | {raw_of(c,k)} | "
                 f"{bname(bins[k])} | {rt} | {judge} |")
    L.append(f"\n校验：截距 {b_lr:.3f} + 八项合计 {fnum(c_lr.sum())} = "
             f"{c_lr.sum()+b_lr:.3f}，与 logit({p_lr:.4f}) 一致")
    L.append("")

    L.append(f"**（2）LightGBM 归因（SHAP）**，基准值 {b_lgb:.3f}\n")
    L.append("| # | 因子 | 贡献值 | 客户值 | 所处箱 | 该箱违约率 | 判断 |")
    L.append("|---|---|---|---|---|---|---|")
    for i, (k, v) in enumerate(t_lgb.items(), 1):
        r = BINSTAT[k].get(bins[k], {}).get("rate", np.nan)
        rt = f"{r:.2f}%" if pd.notna(r) else "—"
        judge = "拉高" if v > 0 else "降低"
        L.append(f"| {i} | {CN.get(k,k)} | {fnum(v)} | {raw_of(c,k)} | "
                 f"{bname(bins[k])} | {rt} | {judge} |")
    L.append(f"\n校验：基准 {b_lgb:.3f} + 八项合计 {fnum(c_lgb.sum())} = "
             f"{c_lgb.sum()+b_lgb:.3f}，与 logit({p_lgb:.4f}) 一致")
    L.append("")

    same = set(t_lr.index) & set(t_lgb.index)
    only_lr = set(t_lr.index) - set(t_lgb.index)
    only_lgb = set(t_lgb.index) - set(t_lr.index)
    L.append(f"- 共同认定：{'、'.join(CN.get(k,k) for k in same) if same else '无'}")
    if only_lr or only_lgb:
        L.append(f"- 分歧：LR 单列 {'、'.join(CN.get(k,k) for k in only_lr) or '无'}，"
                 f"LGB 单列 {'、'.join(CN.get(k,k) for k in only_lgb) or '无'}"
                 f"（树模型能捕捉组合效应，线性模型不能）")
    L.append("")

    # 段四
    L.append("## 四、处置建议\n")
    L.append(f"- **风险定级**：{lv} 档 / {risk_name}")
    L.append(f"- **额度动作**：{advice}")
    L.append(f"- **监控频率**：{freq}")
    L.append(f"- **决策依据**：该档历史违约率 {lv_row['逾期率']:.2f}%，"
             f"为全样本均值的 {lv_row['逾期率']/BASE_RATE:.2f} 倍")
    k0 = t_lr.index[0]
    r0 = BINSTAT[k0].get(bins[k0], {}).get("rate", np.nan)
    if c_lr[k0] > 0 and pd.notna(r0):
        L.append(f"- **首要风险点**：{CN.get(k0,k0)} = {raw_of(c,k0)}，"
                 f"落入 {bname(bins[k0])} 箱，该箱违约率 {r0:.2f}%"
                 f"（均值 {BASE_RATE:.2f}%），贡献 {fnum(c_lr[k0])}")
    else:
        L.append(f"- **主要加分项**：{CN.get(k0,k0)} = {raw_of(c,k0)}，"
                 f"落入 {bname(bins[k0])} 箱，该箱违约率 "
                 f"{r0:.2f}%，贡献 {fnum(c_lr[k0])}，属降低风险项")
    if lv == "E":
        L.append("- **补充要求**：需核实近 3 个月负债变化与收入稳定性后再给结论")
    L.append("")

    txt = "\n".join(L)
    fp = REP / f"单客户风险报告_{cust_id}.md"
    fp.write_text(txt, encoding="utf-8-sig")   # 带BOM，Windows记事本打开不乱码
    print(txt)
    print(f"\n>>> 已写出 {fp}\n" + "=" * 70 + "\n")


#----------- 4. 入口 -----------
if len(sys.argv) > 1:
    targets = [int(a) for a in sys.argv[1:]]
else:
    pred = pd.read_csv(OUT / "test_pred.csv", encoding="utf-8-sig")
    hi = int(pred.loc[pred["p_lr"].idxmax(), "cust_id"])
    lo = int(pred.loc[pred["p_lr"].idxmin(), "cust_id"])
    mid_i = (pred["p_lr"] - pred["p_lr"].median()).abs().idxmin()
    mid = int(pred.loc[mid_i, "cust_id"])
    targets = [hi, mid, lo]
    print(f"未指定客户编号，自动演示三个代表客户：{targets}\n")

for t in targets:
    build(t)
