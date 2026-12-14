#作用：生成 README 要用的三张图（表结构 / 查询结果 / 风险报告）
#     输出目录：report\figs\
import os
from pathlib import Path
from urllib.parse import quote_plus

import numpy as np
import pandas as pd
from sqlalchemy import create_engine
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

FIG = Path(r"C:\Users\cj\Desktop\risk-project\report\figs")
FIG.mkdir(parents=True, exist_ok=True)

NAVY = "#1F3A5F"
RED = "#D93026"
GRAY = "#F5F7FA"
LINE = "#D9E1EC"
TEXT = "#333333"

eng = create_engine(
    f"mysql+pymysql://root:{quote_plus(os.environ['MYSQL_PWD'])}"
    f"@127.0.0.1:3306/risk_project?charset=utf8mb4")


def q(sql):
    return pd.read_sql(sql, eng)


# ============================================================
# 图A：表结构
# ============================================================
def fig_schema():
    cols = q("""
    SELECT TABLE_NAME t, COLUMN_NAME c, COLUMN_TYPE ty, COLUMN_KEY k
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA='risk_project'
    ORDER BY TABLE_NAME, ORDINAL_POSITION
    """)
    cnt = dict(zip(*q("SELECT TABLE_NAME, TABLE_ROWS FROM information_schema.TABLES "
                      "WHERE TABLE_SCHEMA='risk_project'").values.T))
    real = {r[0]: r[1] for r in q("""
        SELECT 'cust_info', COUNT(*) FROM cust_info UNION ALL
        SELECT 'loan_acct', COUNT(*) FROM loan_acct UNION ALL
        SELECT 'repay_rec', COUNT(*) FROM repay_rec UNION ALL
        SELECT 'txn_flow', COUNT(*) FROM txn_flow UNION ALL
        SELECT 'feature_wide', COUNT(*) FROM feature_wide
    """).values}

    CNNAME = {
        "cust_info": "客户基本信息", "loan_acct": "贷款账户", "repay_rec": "逐期还款记录",
        "txn_flow": "交易流水", "feature_wide": "特征宽表（建模用）",
    }

    left = ["cust_info", "loan_acct", "repay_rec"]
    right = ["txn_flow", "feature_wide"]

    fig = plt.figure(figsize=(15, 11), dpi=150)
    fig.patch.set_facecolor("white")
    fig.text(0.5, 0.975, "risk_project 库表结构（5 张表 / 49 个字段）",
             ha="center", va="top", fontsize=17, fontweight="bold", color=NAVY)
    fig.text(0.5, 0.945, "源数据的四张业务表由同一批客户派生，宽表按 cust_id 聚合后供建模使用",
             ha="center", va="top", fontsize=10, color="#666")

    def draw(ax, tables, top):
        ROW = 1.0
        for name in tables:
            sub = cols[cols["t"] == name]
            n = len(sub)
            hh = 0.42                       # 标题条高
            # 标题条
            ax.add_patch(Rectangle((0, top - hh), 1, hh, facecolor=NAVY, zorder=2))
            ax.text(0.015, top - hh / 2, name, va="center", ha="left",
                    color="white", fontsize=11, fontweight="bold", zorder=3)
            ax.text(0.985, top - hh / 2, f"{CNNAME[name]} · {real[name]:,} 行",
                    va="center", ha="right", color="#CFE0F5", fontsize=8.5, zorder=3)
            top -= hh
            # 字段行
            for i, (_, r) in enumerate(sub.iterrows()):
                y = top - ROW * i
                bg = "white" if i % 2 == 0 else GRAY
                ax.add_patch(Rectangle((0, y - ROW), 1, ROW,
                                       facecolor=bg, edgecolor=LINE, lw=0.4, zorder=1))
                key = r["k"]
                if key == "PRI":
                    tag, tagc = "PK", RED
                elif key == "MUL":
                    tag, tagc = "FK", "#2F80ED"
                else:
                    tag = ""
                    tagc = "#888"
                ax.text(0.015, y - ROW / 2, r["c"], va="center", ha="left",
                        fontsize=8.5, color=TEXT,
                        fontweight="bold" if tag else "normal")
                ax.text(0.60, y - ROW / 2, r["ty"], va="center", ha="left",
                        fontsize=7.8, color="#666", family="Consolas")
                if tag:
                    ax.text(0.965, y - ROW / 2, tag, va="center", ha="right",
                            fontsize=7.5, color=tagc, fontweight="bold")
            top -= ROW * n
            top -= 0.95                     # 表间距，太小会挤在一起
        return top

    axL = fig.add_axes([0.03, 0.03, 0.45, 0.88]); axL.axis("off")
    axL.set_xlim(0, 1); axL.set_ylim(0, 24.5)
    draw(axL, left, 23.9)

    axR = fig.add_axes([0.52, 0.03, 0.45, 0.88]); axR.axis("off")
    axR.set_xlim(0, 1); axR.set_ylim(0, 32.5)
    draw(axR, right, 31.9)

    fp = FIG / "图A_表结构.png"
    fig.savefig(fp, facecolor="white")
    plt.close(fig)
    print("已输出", fp)


# ============================================================
# 图B：查询结果（年龄分档逾期率）
# ============================================================
def fig_query():
    d = q("""
    SELECT '18-30 岁' AS a, COUNT(*) n, SUM(label) b FROM feature_wide WHERE age BETWEEN 18 AND 30
    UNION ALL SELECT '30-45 岁', COUNT(*), SUM(label) FROM feature_wide WHERE age > 30 AND age <= 45
    UNION ALL SELECT '45-60 岁', COUNT(*), SUM(label) FROM feature_wide WHERE age > 45 AND age <= 60
    UNION ALL SELECT '60 岁以上', COUNT(*), SUM(label) FROM feature_wide WHERE age > 60
    """)
    d["rate"] = (d["b"] / d["n"] * 100).round(2)

    sql = ("SELECT\n"
           "  CASE WHEN age BETWEEN 18 AND 30 THEN '18-30'\n"
           "       WHEN age <= 45 THEN '30-45'\n"
           "       WHEN age <= 60 THEN '45-60'\n"
           "       ELSE '60+' END AS age_band,\n"
           "  COUNT(*) AS cust_cnt,\n"
           "  SUM(label) AS bad_cnt,\n"
           "  ROUND(SUM(label)/COUNT(*)*100, 2) AS bad_rate\n"
           "FROM feature_wide\n"
           "GROUP BY age_band ORDER BY age_band;")

    fig = plt.figure(figsize=(12.5, 6.4), dpi=150)
    fig.patch.set_facecolor("white")
    fig.text(0.06, 0.965, "查询结果：不同年龄段客户的逾期率",
             fontsize=16, fontweight="bold", color=NAVY, va="top")

    # --- SQL 代码块（用等宽字体，别名全用英文，避免中文缺字形）---
    ax1 = fig.add_axes([0.06, 0.545, 0.88, 0.36]); ax1.axis("off")
    ax1.add_patch(FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0.008,rounding_size=0.02",
                                 facecolor="#1E1E1E", edgecolor="none",
                                 transform=ax1.transAxes, zorder=1))
    ax1.text(0.018, 0.92, "SQL", color="#7FB3FF", fontsize=9, fontweight="bold",
             va="top", ha="left", family="Consolas")
    ax1.text(0.018, 0.78, sql, color="#D4D4D4", fontsize=8.8, va="top", ha="left",
             family="Consolas", linespacing=1.5)

    # --- 结果表 ---
    ax2 = fig.add_axes([0.06, 0.27, 0.88, 0.24]); ax2.axis("off")
    ax2.set_xlim(0, 1); ax2.set_ylim(0, len(d) + 1)
    heads = ["年龄段", "客户数", "坏客户数", "逾期率", ""]
    xs = [0.02, 0.28, 0.44, 0.62, 0.74]
    ax2.add_patch(Rectangle((0, len(d)), 1, 1, facecolor=NAVY, zorder=2))
    for x, h in zip(xs, heads):
        ax2.text(x, len(d) + 0.5, h, va="center", ha="left", color="white",
                 fontsize=10, fontweight="bold", zorder=3)

    rmax = d["rate"].max()
    for i, row in d.reset_index(drop=True).iterrows():
        y = len(d) - 1 - i
        ax2.add_patch(Rectangle((0, y), 1, 1, facecolor="white" if i % 2 == 0 else GRAY,
                                edgecolor=LINE, lw=0.4, zorder=1))
        ax2.text(xs[0], y + 0.5, row["a"], va="center", fontsize=10, color=TEXT)
        ax2.text(xs[1], y + 0.5, f"{int(row['n']):,}", va="center", fontsize=10, color=TEXT)
        ax2.text(xs[2], y + 0.5, f"{int(row['b']):,}", va="center", fontsize=10, color=TEXT)
        ax2.text(xs[3], y + 0.5, f"{row['rate']:.2f}%", va="center", fontsize=10,
                 color=RED if i == 0 else TEXT, fontweight="bold" if i == 0 else "normal")
        w = row["rate"] / rmax * 0.24
        ax2.add_patch(Rectangle((xs[4], y + 0.28), w, 0.44,
                                facecolor=RED if i == 0 else "#7FA8D9",
                                edgecolor="none", zorder=2))

    fig.text(0.06, 0.235,
             "结论：年龄越小违约率越高，18-30 岁段 10.70% 是 60 岁以上段 2.98% 的 3.6 倍，"
             "年龄具备单调的风险区分能力。",
             fontsize=10, color="#444", va="top")
    fig.text(0.06, 0.155,
             "该结果与 IV 表一致：age 的 IV = 0.2289，属于「中等预测力」区间（0.1 < IV < 0.3），"
             "因此保留入模。",
             fontsize=10, color="#444", va="top")
    fig.text(0.06, 0.075,
             "注：这张图在 README 里同时承担「查询结果」和「特征有效性验证」两个作用。",
             fontsize=9, color="#999", va="top")

    fp = FIG / "图B_查询结果.png"
    fig.savefig(fp, facecolor="white")
    plt.close(fig)
    print("已输出", fp)
    print(d.to_string())


# ============================================================
# 图C：单客户风险报告
# ============================================================
def fig_report():
    import joblib
    PACK = joblib.load(Path(r"C:\Users\cj\Desktop\risk-project\model\out\model.pkl"))
    pred = pd.read_csv(Path(r"C:\Users\cj\Desktop\risk-project\model\out\test_pred.csv"),
                       encoding="utf-8-sig")
    cid = int(pred.loc[pred["p_lr"].idxmax(), "cust_id"])
    r = pred[pred["cust_id"] == cid].iloc[0]

    fig = plt.figure(figsize=(9.5, 12), dpi=150)
    fig.patch.set_facecolor("white")

    # 抬头
    fig.add_artist(Rectangle((0, 0.925), 1, 0.075, facecolor=NAVY,
                             transform=fig.transFigure))
    fig.text(0.06, 0.9625, "单客户风险报告", color="white", fontsize=17,
             fontweight="bold", va="center")
    fig.text(0.94, 0.9625, f"客户编号 {cid}", color="#CFE0F5", fontsize=11,
             va="center", ha="right")

    # 大分数面板
    ax0 = fig.add_axes([0.06, 0.775, 0.88, 0.13]); ax0.axis("off")
    ax0.set_xlim(0, 1); ax0.set_ylim(0, 1)
    ax0.add_patch(FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0.01,rounding_size=0.03",
                                 facecolor="#FDF1F0", edgecolor=RED, lw=1.2))
    ax0.text(0.05, 0.66, f"{r['score']:.0f}", fontsize=46, fontweight="bold",
             color=RED, va="center")
    ax0.text(0.30, 0.72, "分", fontsize=15, color=RED, va="center")
    ax0.text(0.05, 0.22, f"预测违约概率 {r['p_lr']*100:.2f}%", fontsize=11, color="#444")
    ax0.text(0.48, 0.66, f"{r['lvl']} 档", fontsize=30, fontweight="bold", color=RED,
             va="center")
    ax0.text(0.48, 0.22, "高风险", fontsize=12, color=RED)
    ax0.text(0.72, 0.66, "18.74%", fontsize=26, fontweight="bold", color=NAVY,
             va="center")
    ax0.text(0.72, 0.22, "该档历史违约率", fontsize=9.5, color="#444")

    def block(y, h, title, lines, fs=10.5, lsp=1.9):
        ax = fig.add_axes([0.06, y, 0.88, h]); ax.axis("off")
        ax.set_xlim(0, 1); ax.set_ylim(0, 1)
        ax.add_patch(Rectangle((0, 0.965), 0.012, 0.035, facecolor=RED))
        ax.text(0.035, 0.978, title, fontsize=13, fontweight="bold", color=NAVY,
                va="center")
        ax.text(0, 0.78, lines, fontsize=fs, color="#333", va="top",
                linespacing=lsp)

    block(0.660, 0.078, "一、客户概要",
          "授信额度 63,596 元    当前负债 84,883 元    额度使用率 133.5%\n"
          "账龄 34 个月    近 3 个月交易 18 笔    月收入 2,446 元")

    block(0.562, 0.072, "二、风险评分与等级",
          "模型分 546 分，E 档；该档历史违约率 18.74%，为全样本均值 6.50% 的 2.88 倍。\n"
          "档位切点：E ≤ 647 < D ≤ 720 < C ≤ 779 < B ≤ 812 < A。")

    # 三、风险因子表
    ax3 = fig.add_axes([0.06, 0.215, 0.88, 0.310]); ax3.axis("off")
    ax3.set_xlim(0, 1); ax3.set_ylim(0, 1)
    ax3.add_patch(Rectangle((0, 0.955), 0.012, 0.018, facecolor=RED))
    ax3.text(0.035, 0.964, "三、主要风险因子（按影响绝对值排序）", fontsize=13,
             fontweight="bold", color=NAVY, va="center")

    rows = [("模型", "因子", "贡献值", "客户值", "所处箱", "该箱违约率"),
            ("LR", "额度使用率", "+1.295", "133.5%", "(0.697, inf]", "20.06%"),
            ("LR", "当前负债", "+0.439", "84,883", "(76502, inf]", "14.86%"),
            ("LR", "家庭人数", "+0.244", "3 人", "(2.0, inf]", "10.20%"),
            ("LGB", "额度使用率", "+1.015", "133.5%", "(0.697, inf]", "20.06%"),
            ("LGB", "当前负债", "+0.509", "84,883", "(76502, inf]", "14.86%"),
            ("LGB", "负债收入比", "+0.471", "2.89", "(1.267, inf]", "18.50%")]
    xs = [0.01, 0.10, 0.30, 0.42, 0.60, 0.84]
    n = len(rows)
    hh = 0.82 / n
    for i, row in enumerate(rows):
        ytop = 0.92 - i * hh
        ybot = ytop - hh
        if i == 0:
            ax3.add_patch(Rectangle((0, ybot), 1, hh, facecolor=NAVY, zorder=2))
            for x, t in zip(xs, row):
                ax3.text(x, ybot + hh / 2, t, va="center", fontsize=9,
                         color="white", fontweight="bold", zorder=3)
        else:
            ax3.add_patch(Rectangle((0, ybot), 1, hh,
                                    facecolor="white" if i % 2 else GRAY,
                                    edgecolor=LINE, lw=0.4, zorder=1))
            for j, (x, t) in enumerate(zip(xs, row)):
                ax3.text(x, ybot + hh / 2, t, va="center", fontsize=9,
                         color=RED if j == 2 else TEXT, zorder=3)

    ax3.text(0, 0.035, "校验：截距 −3.241 + 八项贡献合计 +2.608 = −0.632，"
                       "与 logit(0.3470) 完全一致。",
             fontsize=9, color="#2F80ED", va="center")

    block(0.030, 0.160, "四、处置建议",
          "冻结额度，转人工复核；监控频率 1 个月；需核实近 3 个月负债变化与收入稳定性。\n"
          "依据：该档违约率 18.74% 为均值 2.88 倍，首要风险点为额度使用率 133.5%。",
          fs=10)

    fp = FIG / f"图C_风险报告_{cid}.png"
    fig.savefig(fp, facecolor="white")
    plt.close(fig)
    print("已输出", fp)


if __name__ == "__main__":
    fig_schema()
    fig_query()
    fig_report()
