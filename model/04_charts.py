#作用：画阶段五的三张配图（分数分布 / 分箱违约率 / 客户与全体对比）
#     用法：python 04_charts.py            默认取测试集里分数最低（最危险）的客户
#           python 04_charts.py 8947      指定客户
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import joblib
import matplotlib
matplotlib.use("Agg")          # 不弹窗口，直接存 PNG，服务器/无界面环境也能跑
import matplotlib.pyplot as plt

#中文字体：先用微软雅黑，找不到退回黑体；负号要用西文字体显示
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUT = Path(r"C:\Users\cj\Desktop\risk-project\model\out")
FIG = Path(r"C:\Users\cj\Desktop\risk-project\report\figs")
FIG.mkdir(parents=True, exist_ok=True)

PACK = joblib.load(OUT / "model.pkl")
CUTS = PACK["cuts"]
BASE = 6.50

pred = pd.read_csv(OUT / "test_pred.csv", encoding="utf-8-sig")
df = pd.read_csv(OUT / "clean.csv", encoding="utf-8-sig")

FEATS = ["util_rate", "dti", "current_debt", "age",
         "monthly_income", "credit_limit", "family_size"]
CN = {"util_rate": "额度使用率", "dti": "负债收入比", "current_debt": "当前负债",
      "age": "年龄", "monthly_income": "月收入", "credit_limit": "授信额度",
      "family_size": "家庭人数"}


# ---------------- 图1：分数分布直方图 ----------------
def fig1():
    s = pred["score"]
    lo, hi = s.min() - 5, s.max() + 5

    fig, ax = plt.subplots(figsize=(9.5, 4.8), dpi=150)
    ax.hist(s, bins=40, range=(lo, hi), color="#5B8FF9",
            edgecolor="white", linewidth=0.6)

    for c in CUTS:
        ax.axvline(c, color="#F4664A", ls="--", lw=1.3, zorder=3)

    # 五档名称摆在顶部
    edges = [lo] + list(CUTS) + [hi]
    for i, lv in enumerate(["E", "D", "C", "B", "A"]):
        ax.text((edges[i] + edges[i + 1]) / 2, ax.get_ylim()[1] * 0.94,
                f"{lv} 档", ha="center", va="top", fontsize=11,
                color="#D93026", fontweight="bold")

    ax.set_xlabel("模型分（分越高越安全）")
    ax.set_ylabel("客户人数")
    ax.set_title(f"测试集 6000 人模型分分布（全样本违约率 {BASE:.2f}%）", fontsize=12)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fp = FIG / "图1_分数分布直方图.png"
    fig.savefig(fp)
    plt.close(fig)
    print("已输出", fp)


# ---------------- 图2：分箱违约率曲线 ----------------
def fig2():
    d = pred.copy()
    d["dec"] = pd.qcut(d["score"], 10, labels=False, duplicates="drop")
    g = d.groupby("dec").agg(人数=("label", "count"), 违约=("label", "sum"),
                             平均分=("score", "mean"))
    g["违约率"] = g["违约"] / g["人数"] * 100

    fig, ax = plt.subplots(figsize=(9.5, 4.8), dpi=150)
    ax.plot(g["平均分"], g["违约率"], "o-", color="#F4664A", lw=2,
            markersize=7, label="各分数段实际违约率")
    ax.axhline(BASE, color="#5B8FF9", ls=":", lw=1.6,
               label=f"全样本均值 {BASE:.2f}%")

    for x, y in zip(g["平均分"], g["违约率"]):
        ax.annotate(f"{y:.1f}%", (x, y), textcoords="offset points",
                    xytext=(0, 9), ha="center", fontsize=9, color="#B33")

    ax.set_xlabel("模型分（每 10% 客户为一段）")
    ax.set_ylabel("实际违约率（%）")
    ax.set_title("分箱违约率曲线：分数越高，违约率越低", fontsize=12)
    ax.legend(loc="upper right")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fp = FIG / "图2_分箱违约率曲线.png"
    fig.savefig(fp)
    plt.close(fig)

    print("\n分档明细：")
    print(g[["人数", "违约", "违约率", "平均分"]].round(2).to_string())
    print("已输出", fp)


# ---------------- 图3：该客户 vs 全体均值 ----------------
def fig3(cust_id):
    m = df["cust_id"] == cust_id
    if not m.any():
        print(f"找不到客户 {cust_id}")
        return
    c = df[m].iloc[0]

    names, pcts, raws = [], [], []
    for k in FEATS:
        v = c[k]
        if pd.isna(v):
            continue
        names.append(CN[k])
        pcts.append((df[k] < v).mean() * 100)     # 该客户超过百分之多少的人
        if k == "util_rate":
            raws.append(f"{v*100:.1f}%")
        elif k == "dti":
            raws.append(f"{v:.2f}")
        elif k == "age":
            raws.append(f"{v:.0f}岁")
        elif k == "family_size":
            raws.append(f"{v:.0f}人")
        else:
            raws.append(f"{v:,.0f}")

    fig, ax = plt.subplots(figsize=(9.5, 4.8), dpi=150)
    y = np.arange(len(names))[::-1]
    colors = ["#F4664A" if p > 50 else "#5B8FF9" for p in pcts]
    ax.barh(y, pcts, color=colors, height=0.6)
    ax.axvline(50, color="#666", ls="--", lw=1.3)

    for yi, p, r in zip(y, pcts, raws):
        ax.text(p + 1.5, yi, f"{p:.0f}% 位（{r}）", va="center", fontsize=9)

    ax.set_yticks(y)
    ax.set_yticklabels(names)
    ax.set_xlim(0, 118)
    ax.set_xlabel("该客户在全体客户中的百分位（50% = 中位数水平）")
    ax.set_title(f"客户 {cust_id} 各特征在人群中的位置", fontsize=12)
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fp = FIG / f"图3_客户{cust_id}_特征对比.png"
    fig.savefig(fp)
    plt.close(fig)
    print("已输出", fp)


if __name__ == "__main__":
    fig1()
    fig2()
    if len(sys.argv) > 1:
        cid = int(sys.argv[1])
    else:
        cid = int(pred.loc[pred["p_lr"].idxmax(), "cust_id"])
    fig3(cid)
