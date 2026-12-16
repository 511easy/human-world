#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
16-政治与税收:八国税收结构对照 + 三条制度转折线

生成四张图:
  ① 八国税收结构堆叠条形图(含社会保障缴款,按个人所得税降序)
  ② 三条制度转折线(三联图):美国企业所得税 / 中国分税制 / 俄罗斯单一税
  ③ 结构矩阵热力图(8 国 × 8 税类,数值标注)—— 兼作对照总表
  ④ 美国联邦与州地两级政府的税收分工

口径说明:
  · 美/英/德/法/日 用 OECD Revenue Statistics 2025 的 2023 年结构
    (同一张表、同一年、同一方法,可比性最好)
  · 中/印/俄 不在该表内,用本国财政决算 2024 年数据折算
  · 社会保障缴款按 OECD 口径视为税
  · 印度社保缴费不进预算口径,故为 0,图中单独标注

用法:
    source .venv/bin/activate
    export MPLCONFIGDIR=/tmp/mplcache
    python 16-政治与税收/assets/make_charts.py
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

# ---------------------------------------------------------------- 字体
plt.rcParams["font.sans-serif"] = ["PingFang SC", "Heiti SC", "Hei",
                                   "Arial Unicode MS", "Hiragino Sans GB"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 100

OUT = os.path.dirname(os.path.abspath(__file__))
os.makedirs(OUT, exist_ok=True)


def save(fig, name):
    path = os.path.join(OUT, name)
    fig.savefig(path, bbox_inches="tight", facecolor="white", dpi=160)
    plt.close(fig)
    print("saved:", path)


# ================================================================
# 数据
# ================================================================
CATS = ["个人所得税", "企业所得税", "社会保障缴款", "增值税/GST",
        "其他商品服务税", "财产税", "资源开采税", "其他"]

CAT_COLOR = {
    "个人所得税": "#a93226",
    "企业所得税": "#d68910",
    "社会保障缴款": "#7d6b91",
    "增值税/GST": "#1f618d",
    "其他商品服务税": "#5dade2",
    "财产税": "#1e8449",
    "资源开采税": "#7e5109",
    "其他": "#aab7b8",
}

# 单位:占全部税收(含社会保障缴款)的 %
TAX_MIX = {
    "美国":   [40.0,  8.6, 23.5,  0.0, 16.6, 11.3,  0.0, 0.1],
    "印度":   [32.5, 26.0,  0.0, 27.1, 14.0,  0.0,  0.0, 0.4],
    "英国":   [30.2,  9.7, 19.1, 20.6,  9.6, 10.5,  0.0, 0.4],
    "德国":   [26.4,  6.0, 38.4, 18.5,  8.2,  2.5,  0.0, 0.0],
    "法国":   [21.5,  5.4, 33.2, 16.6,  9.2,  7.9,  0.0, 6.4],
    "日本":   [18.3, 13.9, 39.1, 14.7,  5.6,  8.2,  0.0, 0.2],
    "俄罗斯": [14.9, 14.4, 22.7, 15.5,  6.9,  3.3, 22.4, 0.0],
    "中国":   [ 5.5, 15.5, 33.5, 25.0, 12.3,  7.0,  1.1, 0.1],
}

YEAR_NOTE = {"美国": "2023", "英国": "2023", "德国": "2023",
             "法国": "2023", "日本": "2023",
             "中国": "2024", "印度": "FY24-25", "俄罗斯": "2024"}

TAX_GDP = {"美国": 25.6, "中国": 19.5, "英国": 34.4, "日本": 33.7,
           "印度": 11.5, "德国": 38.0, "法国": 43.5, "俄罗斯": 28.0}


# ================================================================
# ① 八国税收结构
# ================================================================
def chart_mix():
    order = list(TAX_MIX.keys())
    n_c = len(order)
    fig, ax = plt.subplots(figsize=(13.0, 6.8))

    for i, country in enumerate(order):
        y = n_c - 1 - i
        left = 0.0
        for cat, v in zip(CATS, TAX_MIX[country]):
            if v <= 0:
                continue
            ax.barh(y, v, left=left, height=0.62, color=CAT_COLOR[cat],
                    edgecolor="white", linewidth=0.8, zorder=3)
            if v >= 6.0:
                ax.text(left + v / 2, y, f"{v:.1f}", ha="center", va="center",
                        fontsize=9.5, color="white", fontweight="bold", zorder=4)
            left += v

        ax.text(-1.5, y + 0.17, country, ha="right", va="center",
                fontsize=13.5, fontweight="bold")
        ax.text(-1.5, y - 0.20, YEAR_NOTE[country], ha="right", va="center",
                fontsize=8.5, color="#999")
        ax.text(101.5, y, f"税负 {TAX_GDP[country]:.0f}%", ha="left", va="center",
                fontsize=10, color="#666")

    # 印度无社保缴款的说明
    ind_y = n_c - 1 - order.index("印度")
    ax.annotate("印度社保缴费\n不进预算口径", xy=(32.6, ind_y),
                xytext=(46, ind_y - 0.02), fontsize=9, color="#7d6b91",
                va="center", linespacing=1.4,
                arrowprops=dict(arrowstyle="->", color="#7d6b91", lw=1.1,
                                connectionstyle="arc3,rad=0.15"))

    ax.set_yticks([])
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xticklabels(["0", "20%", "40%", "60%", "80%", "100%"], fontsize=10)
    ax.set_xlabel("占全部税收收入的比重(社会保障缴款计为税)", fontsize=11)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#eeeeee", lw=0.9, zorder=0)
    ax.set_axisbelow(True)

    handles = [Patch(facecolor=CAT_COLOR[c], label=c) for c in CATS]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.10),
              ncol=4, frameon=False, fontsize=10.5, handlelength=1.4,
              columnspacing=1.8)

    ax.set_title("八国的税从哪里来:按「个人所得税依赖度」排序",
                 fontsize=17, fontweight="bold", pad=32)
    fig.text(0.5, 0.943,
             "美/英/德/法/日为 OECD 2023 年结构(同表同方法);中/印/俄按本国 2024 年决算折算。"
             "右上角为该口径下的税收/GDP。",
             ha="center", fontsize=9.8, color="#666")

    fig.text(0.5, -0.035,
             "读法:从上往下,个人所得税从 40% 一路降到 5.5%,"
             "「社会保障缴款(紫)+ 增值税(深蓝)」这两块同步变粗 —— 这就是两种收税模型的分界。\n"
             "中国是唯一的极端:个税 5.5% 为八国最低,而社保 33.5% 已接近德国水平;"
             "剩下的分量全压在增值税 25% 与消费税 12.3% 上,即「不向个人所得收,向交易与用工收」。",
             ha="center", fontsize=10.3, color="#444", linespacing=1.75)

    save(fig, "01-八国税收结构.png")


# ================================================================
# ② 三条制度转折线
# ================================================================
US_YEARS = list(range(1934, 1993))
US_CIT = [12.32, 14.66, 18.33, 19.27, 19.06, 17.90, 18.28, 24.38, 32.25, 39.82,
          33.92, 35.40, 30.24, 22.37, 23.29, 28.40, 26.49, 27.32, 32.08, 30.51,
          30.27, 27.29, 27.99, 26.46, 25.21, 21.84, 23.24, 22.20, 20.59, 20.25,
          20.86, 21.80, 22.99, 22.83, 18.74, 19.63, 17.03, 14.31, 15.52, 15.66,
          14.67, 14.55, 13.89, 15.44, 15.00, 14.18, 12.49, 10.20, 7.97, 6.16,
          8.54, 8.36, 8.21, 9.82, 10.39, 10.42, 9.06, 9.30, 9.19]
US_TAIL_X = [2000, 2010, 2020, 2024, 2025]
US_TAIL_Y = [10.24, 8.85, 6.19, 10.77, 8.60]

CN_YEARS = list(range(1978, 2002))
CN_CENTRAL = [15.52, 20.20, 24.52, 26.50, 28.60, 35.80, 40.50, 38.39, 36.70, 33.50,
              32.90, 30.90, 33.79, 29.79, 28.12, 22.02, 55.70, 52.17, 49.42, 48.90,
              49.50, 51.10, 52.20, 52.40]

RU_YEARS = [1995, 1996, 1997, 1998, 1999, 2000, 2001, 2002, 2003, 2004, 2005,
            2021, 2025]
RU_TOP = [30, 35, 35, 35, 45, 30, 13, 13, 13, 13, 13, 15, 22]
RU_SHARE_Y = [1995, 1996, 1997, 1998, 1999, 2000, 2001, 2002, 2003, 2004, 2005]
RU_SHARE = [10.4, 12.2, 12.7, 13.8, 13.1, 11.8, 13.1, 15.3, 17.0, 17.4, 15.3]


def chart_history():
    fig, axes = plt.subplots(3, 1, figsize=(12.4, 15.2))
    txt_kw = dict(fontsize=10, color="#555", linespacing=1.65)

    # ---------- (a) 美国企业所得税 ----------
    ax = axes[0]
    ax.plot(US_YEARS, US_CIT, color="#d68910", lw=2.4, zorder=3,
            label="企业所得税占联邦财政收入(年度)")
    ax.plot([US_YEARS[-1]] + US_TAIL_X, [US_CIT[-1]] + US_TAIL_Y,
            color="#d68910", lw=2.0, ls="--", alpha=0.8, zorder=2,
            label="1993 年后(仅取有据年份,虚线连接)")
    ax.scatter(US_TAIL_X, US_TAIL_Y, s=44, color="#d68910", zorder=4,
               edgecolor="white", linewidth=1.2)

    for x, y, txt, dy in [(1943, 39.82, "1943\n39.8%", 6),
                          (1952, 32.08, "1952\n32.1%", 6),
                          (1983, 6.16, "1983\n6.2%", -16),
                          (2020, 6.19, "2020\n6.2%", -16),
                          (2025, 8.60, "FY2025\n8.6%", -16)]:
        ax.annotate(txt, (x, y), xytext=(0, dy), textcoords="offset points",
                    ha="center", fontsize=9, color="#8a5b0a", fontweight="bold",
                    linespacing=1.35)

    ax.set_ylim(0, 46)
    ax.set_xlim(1932, 2030)
    ax.set_ylabel("占联邦财政收入 %", fontsize=11)
    ax.grid(color="#f0f0f0", lw=0.9)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(loc="upper right", frameon=True, framealpha=0.92,
              edgecolor="none", fontsize=9.5)

    ax.set_title("① 美国:企业所得税从「三成」掉到「一成」",
                 fontsize=14.5, fontweight="bold", loc="left", pad=12)
    ax.text(0.015, 0.05,
            "1942 年为给二战筹钱,企业所得税占联邦收入推到 40% 上下,个人所得税最高边际推到 88% 以上(1944 年 94%)。\n"
            "战后个人所得税留了下来,企业所得税却在 1970–80 年代持续下滑:名义税率没怎么变,而加速折旧与投资抵免把税基削薄了。\n"
            "1986 年税改把名义税率从 46% 降到 34%,2018 年再降到 21%。今天联邦每收 100 美元,只有 11 美元来自企业利润。",
            transform=ax.transAxes, va="bottom", **txt_kw)

    # ---------- (b) 中国分税制 ----------
    ax = axes[1]
    ax.plot(CN_YEARS, CN_CENTRAL, color="#a93226", lw=2.6, marker="o",
            markersize=4.0, zorder=3)
    ax.axvline(1994, color="#333", lw=1.4, ls=":", zorder=2)
    ax.annotate("1994 年 1 月 1 日\n分税制", (1994, 62), xytext=(-6, 0),
                textcoords="offset points", ha="right", va="center",
                fontsize=10.5, fontweight="bold", color="#333", linespacing=1.4)
    ax.annotate("22.0%", (1993, 22.02), xytext=(-10, -6), textcoords="offset points",
                ha="right", fontsize=11.5, fontweight="bold", color="#a93226")
    ax.annotate("55.7%", (1994, 55.70), xytext=(10, 6), textcoords="offset points",
                ha="left", fontsize=11.5, fontweight="bold", color="#a93226")
    ax.annotate("一年之内 +33.7 个百分点", (1994, 39), xytext=(34, -10),
                textcoords="offset points", fontsize=10, color="#7b2418",
                arrowprops=dict(arrowstyle="->", color="#7b2418", lw=1.2,
                                connectionstyle="arc3,rad=-0.25"))

    ax.set_ylim(0, 68)
    ax.set_xlim(1977, 2003)
    ax.set_ylabel("中央财政收入占全国 %", fontsize=11)
    ax.grid(color="#f0f0f0", lw=0.9)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    ax.set_title("② 中国:1994 年分税制把「财权」一次性收归中央",
                 fontsize=14.5, fontweight="bold", loc="left", pad=12)
    ax.text(0.015, 0.07,
            "1993 年地方占 78%、中央只占 22%,中央本级收入不足以覆盖本级支出,要靠地方上解才转得动。\n"
            "1994 年按税种切分:消费税全归中央,增值税中央 75% / 地方 25%,个人所得税当时划给地方。\n"
            "结果中央一年从 22% 跳到 55.7%;但事权几乎没动 —— 地方收入占比降到约 45%,"
            "支出责任却始终在七成以上(2011 年后达 85%),缺口靠中央转移支付与土地出让金填。",
            transform=ax.transAxes, va="bottom", **txt_kw)

    # ---------- (c) 俄罗斯单一税 ----------
    ax = axes[2]
    ax.step(RU_YEARS, RU_TOP, where="post", color="#7d6b91", lw=2.6, zorder=3,
            label="个人所得税最高边际税率")
    ax.scatter(RU_YEARS, RU_TOP, s=40, color="#7d6b91", zorder=4,
               edgecolor="white", linewidth=1.1)
    ax.set_ylim(0, 52)
    ax.set_ylabel("最高边际税率 %", fontsize=11, color="#6a5a7d")
    ax.tick_params(axis="y", colors="#6a5a7d")
    ax.set_xlim(1994, 2027)

    ax2 = ax.twinx()
    ax2.plot(RU_SHARE_Y, RU_SHARE, color="#1e8449", lw=2.2, marker="s",
             markersize=5, zorder=3, label="个税占税收收入比重")
    ax2.scatter([2024], [19.3], s=62, color="#1e8449", marker="s", zorder=4,
                edgecolor="white", linewidth=1.3)
    ax2.annotate("2024\n19.3%", (2024, 19.3), xytext=(8, -24),
                 textcoords="offset points", fontsize=9.5, color="#166038",
                 fontweight="bold", linespacing=1.35)
    ax2.set_ylim(0, 26)
    ax2.set_ylabel("个税占税收收入 %", fontsize=11, color="#166038")
    ax2.tick_params(axis="y", colors="#166038")

    ax.annotate("2001: 12 / 20 / 30 三档\n→ 13% 单一税率",
                (2001, 13), xytext=(-10, 26), textcoords="offset points",
                ha="right", fontsize=10.5, fontweight="bold", color="#5b4a6e",
                linespacing=1.45,
                arrowprops=dict(arrowstyle="->", color="#5b4a6e", lw=1.2))
    ax.annotate("2021 起对高收入加征 15%\n2025 改为 13–22% 五档",
                (2025, 22), xytext=(-16, -40), textcoords="offset points",
                ha="right", fontsize=10, color="#5b4a6e", linespacing=1.45)

    ax.grid(color="#f0f0f0", lw=0.9)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)

    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper center", frameon=True,
              framealpha=0.92, edgecolor="none", fontsize=9.5)

    ax.set_title("③ 俄罗斯:2001 年 13% 单一税,以及它二十年后的回摆",
                 fontsize=14.5, fontweight="bold", loc="left", pad=12)
    ax.text(0.015, 0.07,
            "税率砍到 13% 的次年,个税收入实际增长约 26%(名义 46%),占税收比重从 11.8% 升到 13.1%。\n"
            "但 IMF(2005)与 NBER(2007)的微观研究都指出:这一跳主要来自「源泉扣缴 + 地方分成从 80% 提到近 100%」"
            "带来的遵从度上升 —— 平均税率原本就只有 14%,降税空间并不大。\n"
            "单一税制维持了 20 年:2021 年对高收入恢复 15%,2025 年改为 13–22% 五档。",
            transform=ax.transAxes, va="bottom", **txt_kw)

    fig.suptitle("三条制度转折线:同一年代,三种回答「谁该多交税」的方式",
                 fontsize=18, fontweight="bold", y=0.997)
    fig.tight_layout(rect=[0, 0, 1, 0.977], h_pad=3.6)

    save(fig, "02-三条制度转折线.png")


# ================================================================
# ③ 结构矩阵热力图
# ================================================================
def chart_matrix():
    order = list(TAX_MIX.keys())
    data = np.array([TAX_MIX[c] for c in order])

    fig, ax = plt.subplots(figsize=(12.4, 6.0))
    im = ax.imshow(data, cmap="YlOrRd", vmin=0, vmax=42, aspect="auto")

    ax.set_xticks(np.arange(len(CATS)))
    ax.set_xticklabels([c.replace("/GST", "\n/GST") for c in CATS],
                       fontsize=10.5)
    for tick, cat in zip(ax.get_xticklabels(), CATS):
        tick.set_color(CAT_COLOR[cat])
        tick.set_fontweight("bold")

    ax.set_yticks(np.arange(len(order)))
    labels = [f"{c}  {YEAR_NOTE[c]}" for c in order]
    ax.set_yticklabels(labels, fontsize=12)

    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data[i, j]
            if v == 0:
                ax.text(j, i, "—", ha="center", va="center",
                        fontsize=11, color="#bbb")
                continue
            ax.text(j, i, f"{v:.1f}", ha="center", va="center",
                    fontsize=11, fontweight="bold",
                    color=("white" if v > 24 else "#222"))

    ax.set_xticks(np.arange(-.5, len(CATS), 1), minor=True)
    ax.set_yticks(np.arange(-.5, len(order), 1), minor=True)
    ax.grid(which="minor", color="white", lw=2.0)
    ax.tick_params(which="minor", length=0)
    ax.tick_params(axis="both", length=0)

    cax = fig.colorbar(im, ax=ax, fraction=0.020, pad=0.015)
    cax.set_label("占全部税收 %(含社会保障缴款)", fontsize=9.5)
    cax.set_ticks([0, 10, 20, 30, 40])

    ax.set_title("八国税收结构总表:颜色越深,该项在总税收中越重",
                 fontsize=16, fontweight="bold", pad=34)
    fig.text(0.5, 0.945,
             "每行合计约 100%。对角线读法:找每行最深的格子,就是该国最倚重的那根柱子。",
             ha="center", fontsize=10, color="#666")

    fig.text(0.5, -0.02,
             "横向扫一遍就能看出三个不同类型:美国/印度/英国最深的格子在「个人所得税」;"
             "德/法/日/中在「社会保障缴款」;\n"
             "俄罗斯唯一的最深格子在「资源开采税」—— 八国里只有它把财政押在地下埋的东西上。",
             ha="center", fontsize=10.3, color="#444", linespacing=1.75)

    save(fig, "03-结构矩阵.png")


# ================================================================
# ④ 美国联邦 vs 州与地方
# ================================================================
FED = [("个人所得税", 49.3, "#a93226"),
       ("工资税(社保医保)", 34.7, "#7d6b91"),
       ("企业所得税", 10.8, "#d68910"),
       ("消费税", 2.1, "#5dade2"),
       ("关税", 1.6, "#7e5109"),
       ("其他(遗产赠与+杂项)", 1.5, "#95a5a6")]

SLG = [("财产税", 29.4, "#1e8449"),
       ("一般销售税", 24.7, "#1f618d"),
       ("个人所得税", 21.3, "#a93226"),
       ("选择性销售税", 10.5, "#5dade2"),
       ("企业所得税", 7.2, "#d68910"),
       ("牌照费", 4.1, "#7e5109"),
       ("其他", 2.7, "#95a5a6")]


def chart_us_levels():
    fig, ax = plt.subplots(figsize=(12.8, 5.6))
    rows = [("州与地方政府\n2.45 万亿美元", SLG),
            ("联邦政府\n4.92 万亿美元", FED)]

    for i, (label, items) in enumerate(rows):
        y = i
        left = 0.0
        for name, v, color in items:
            ax.barh(y, v, left=left, height=0.48, color=color,
                    edgecolor="white", linewidth=1.0, zorder=3)
            if v >= 7:
                ax.text(left + v / 2, y, f"{v:.0f}", ha="center", va="center",
                        fontsize=10.5, color="white", fontweight="bold", zorder=4)
            left += v
        ax.text(-1.8, y, label, ha="right", va="center", fontsize=11.5,
                fontweight="bold", linespacing=1.5)

    # 统一税类图例:一套颜色在两行含义一致
    LEGEND = [
        ("个人所得税", "#a93226"),
        ("企业所得税", "#d68910"),
        ("社会保障缴款 / 工资税", "#7d6b91"),
        ("一般销售税 / 增值税(GST)", "#1f618d"),
        ("选择性销售税 / 消费税", "#5dade2"),
        ("财产税", "#1e8449"),
        ("关税 / 牌照费", "#7e5109"),
        ("其他(含遗产赠与税)", "#95a5a6"),
    ]
    handles = [Patch(facecolor=c, label=n) for n, c in LEGEND]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.15),
              ncol=4, frameon=False, fontsize=10, handlelength=1.35,
              columnspacing=1.6, title="同一颜色在两级政府中指同一税类",
              title_fontsize=9.5)

    ax.set_yticks([])
    ax.set_xlim(0, 100)
    ax.set_ylim(-0.55, 1.52)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xticklabels(["0", "20%", "40%", "60%", "80%", "100%"], fontsize=10)
    ax.set_xlabel("各自层级内部的税收构成 %", fontsize=11)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#eeeeee", lw=0.9, zorder=0)
    ax.set_axisbelow(True)

    ax.annotate("财产税 96.7% 由地方政府征收;\n它占地方本级税收约七成",
                xy=(14.7, 0), xytext=(24, 0.58),
                fontsize=10.5, color="#145a32", fontweight="bold", linespacing=1.55,
                arrowprops=dict(arrowstyle="->", color="#145a32", lw=1.3,
                                connectionstyle="arc3,rad=0.2"))
    ax.annotate("联邦不征增值税,也几乎不碰财产税",
                xy=(58, 1.0), xytext=(64, 1.30),
                fontsize=10.5, color="#7b2418", fontweight="bold", linespacing=1.55,
                arrowprops=dict(arrowstyle="->", color="#7b2418", lw=1.3,
                                connectionstyle="arc3,rad=-0.2"))

    ax.set_title("美国:同一笔钱,两级政府各收各的,税基刻意错开",
                 fontsize=17, fontweight="bold", pad=30)
    fig.text(0.5, 0.952,
             "FY2024。联邦拿「所得」,州地拿「财产 + 销售」—— 这是两套独立税制,不是一个税制的上下级。",
             ha="center", fontsize=10, color="#666")

    fig.text(0.5, -0.065,
             "这解释了「美国房产税为什么那么显眼」:它不是全国税制的边角,"
             "而是约 9 万个地方政府(县、市、学区、特区)的头号收入来源 —— 学校、警察、消防、道路全靠它。\n"
             "也解释了美国的税制争论为什么同时出现在两个战场:联邦争所得税税率,地方争房产估值与征税率(millage)。",
             ha="center", fontsize=10.3, color="#444", linespacing=1.75)

    save(fig, "04-美国联邦与州地分工.png")


# ================================================================
# ⑤ 发达/发展中:税基结构的系统性差异
# ================================================================
GDP_PC = {"美国": 86170, "德国": 56104, "英国": 53341, "法国": 46103,
          "日本": 33797, "俄罗斯": 14962, "中国": 13293, "印度": 2592}

GROUP = {"美国": "发达", "德国": "发达", "英国": "发达", "法国": "发达", "日本": "发达",
         "俄罗斯": "转型", "中国": "发展中", "印度": "发展中"}

GROUP_COLOR = {"发达": "#1f618d", "转型": "#7d6b91", "发展中": "#a93226"}


def bucket(v):
    """把一个国家的税类七项归成三桶:个人端 / 企业交易端 / 财产"""
    pit, cit, ssc, vat, other, prop, res = v[0], v[1], v[2], v[3], v[4], v[5], v[6]
    return pit + ssc, cit + vat + other + res, prop


def chart_development():
    order = sorted(TAX_MIX.keys(), key=lambda c: -GDP_PC[c])

    fig, axes = plt.subplots(1, 2, figsize=(15.6, 7.4),
                             gridspec_kw={"width_ratios": [1.35, 1]})

    # ---------- 左:三桶堆叠 ----------
    ax = axes[0]
    for i, c in enumerate(order):
        y = len(order) - 1 - i
        p, b, prop = bucket(TAX_MIX[c])
        ax.barh(y, p, height=0.6, color="#a93226", edgecolor="white", lw=0.8, zorder=3)
        ax.barh(y, b, left=p, height=0.6, color="#d68910", edgecolor="white", lw=0.8, zorder=3)
        ax.barh(y, prop, left=p + b, height=0.6, color="#1e8449",
                edgecolor="white", lw=0.8, zorder=3)

        if p >= 6:
            ax.text(p / 2, y, f"{p:.0f}", ha="center", va="center",
                    fontsize=10, color="white", fontweight="bold", zorder=4)
        if b >= 6:
            ax.text(p + b / 2, y, f"{b:.0f}", ha="center", va="center",
                    fontsize=10, color="white", fontweight="bold", zorder=4)
        if prop >= 6:
            ax.text(p + b + prop / 2, y, f"{prop:.0f}", ha="center", va="center",
                    fontsize=9.5, color="white", fontweight="bold", zorder=4)

        ax.text(-1.6, y + 0.14, c, ha="right", va="center", fontsize=12.5,
                fontweight="bold")
        ax.text(-1.6, y - 0.20, f"{GDP_PC[c]/1000:.0f}k 美元", ha="right", va="center",
                fontsize=8.5, color="#888")

        ratio = p / b
        ax.text(101.5, y, f"个人端 ÷ 企业端 = {ratio:.2f}", ha="left", va="center",
                fontsize=9.5, fontweight="bold",
                color=("#1f618d" if ratio > 1 else "#a93226"))

    ax.set_yticks([])
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xticklabels(["0", "20%", "40%", "60%", "80%", "100%"], fontsize=10)
    ax.set_xlabel("占全部税收 %(社保缴款计为税)", fontsize=11)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#eee", lw=0.9, zorder=0)
    ax.set_axisbelow(True)

    handles = [Patch(facecolor="#a93226", label="个人端:个人所得税 + 社会保障缴款"),
               Patch(facecolor="#d68910", label="企业/交易端:企业所得税 + 增值税 + 消费税 + 资源税"),
               Patch(facecolor="#1e8449", label="财产税")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.45, -0.09),
              ncol=1, frameon=False, fontsize=9.5, handlelength=1.4)
    ax.set_title("按人均 GDP 从高到低:个人端与企业端的此消彼长",
                 fontsize=14, fontweight="bold", loc="left", pad=12)

    # ---------- 右:散点 ----------
    ax2 = axes[1]
    for c in order:
        p, b, prop = bucket(TAX_MIX[c])
        share = p / (p + b)
        ax2.scatter(GDP_PC[c], share * 100, s=210, color=GROUP_COLOR[GROUP[c]],
                    alpha=0.82, edgecolor="white", linewidth=1.8, zorder=3)
        dy = {"美国": -16, "德国": 12, "英国": 12, "法国": -16, "日本": -16,
              "俄罗斯": 12, "中国": -16, "印度": 14}[c]
        ax2.annotate(c, (GDP_PC[c], share * 100), xytext=(0, dy),
                     textcoords="offset points", ha="center", fontsize=10,
                     fontweight="bold")

    # 拟合线(对数)
    xs = np.array([GDP_PC[c] for c in order], dtype=float)
    ys = np.array([bucket(TAX_MIX[c])[0] / sum(bucket(TAX_MIX[c])[:2]) * 100
                   for c in order])
    k, bb = np.polyfit(np.log10(xs), ys, 1)
    xf = np.linspace(2000, 95000, 100)
    ax2.plot(xf, k * np.log10(xf) + bb, color="#888", lw=1.8, ls="--", zorder=2,
             label=f"拟合:每 10 倍人均收入,个人端占比 +{k:.0f} 个百分点")

    ax2.set_xscale("log")
    ax2.set_xlim(1800, 110000)
    ax2.set_ylim(0, 100)
    ax2.set_xticks([2500, 5000, 10000, 20000, 50000, 100000])
    ax2.set_xticklabels(["2.5k", "5k", "10k", "20k", "50k", "100k"], fontsize=10)
    ax2.set_xlabel("人均 GDP(2024,对数刻度,美元)", fontsize=11)
    ax2.set_ylabel("个人端占「个人端 + 企业端」的 %", fontsize=11)
    ax2.grid(color="#f0f0f0", lw=0.9)
    ax2.set_axisbelow(True)
    for s in ("top", "right"):
        ax2.spines[s].set_visible(False)

    gl = [Line2D([0], [0], marker="o", color="none", markerfacecolor=GROUP_COLOR[g],
                 markersize=11, label=g) for g in ("发达", "转型", "发展中")]
    leg1 = ax2.legend(handles=gl, loc="lower right", frameon=False, fontsize=10,
                      title="收入组", title_fontsize=9.5)
    ax2.add_artist(leg1)
    ax2.legend(loc="upper left", frameon=False, fontsize=9)

    ax2.set_title("越穷的国家,越从企业账上收税",
                  fontsize=14, fontweight="bold", loc="left", pad=12)

    fig.suptitle("「发达靠个人所得税、发展中靠企业税」—— 这个说法对了一半",
                 fontsize=18, fontweight="bold", y=0.985)
    fig.text(0.5, 0.925,
             "八个国家的规律很强:人均 GDP 每涨 10 倍,个人端占比升约 27 个百分点"
             "(相关系数 r=0.91,R²=0.84)。但分成两组看比一条直线更准:\n"
             "五个发达国家全部落在 55–72% 区间,中/俄/印全部落在 33–42% 区间 ——"
             "两组之间空出 13 个百分点,没有一个例外。",
             ha="center", fontsize=10.2, color="#555", linespacing=1.7)

    fig.text(0.5, 0.012,
             "为什么?因为穷国的征管能力有限:大量交易走现金、不进银行系统,个人的真实收入根本看不见。\n"
             "政府于是退而求其次 —— 在生产环节(增值税、消费税)、出口环节(关税)和少数大企业账上收税。"
             "这些环节有发票、有报关单、有固定场所,跑不掉。\n"
             "代价是:税负更隐蔽地落在消费者身上,收入再分配功能几乎为零 —— 这正是 Gordon & Li(2009) 的解释。",
             ha="center", fontsize=10.2, color="#444", linespacing=1.75)

    fig.tight_layout(rect=[0, 0.075, 1, 0.915], w_pad=3.0)

    save(fig, "05-发达与发展的税基差异.png")


# ================================================================
# ⑥ 税负率的长期曲线(1870–2024)
# ================================================================
TAXGDP_LONG = {
    "英国": ([1870, 1880, 1890, 1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020, 2024],
             [8, 9, 8, 10, 11, 21, 21, 30, 36, 35, 38, 41, 38, 40, 40, 32.1, 35.0]),
    "美国": ([1870, 1880, 1890, 1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020, 2024],
             [7, 6, 7, 6, 7, 11, 17, 24, 27, 28, 30, 31, 31, 30, 31, 25.8, 25.6]),
    "法国": ([1870, 1880, 1890, 1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020, 2024],
             [8, 8, 9, 9, 8, 14, 19, 21, 31, 35, 39, 46, 48, 49, 49, 45.3, 43.5]),
    "瑞典": ([1870, 1880, 1890, 1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020],
             [8, 8, 10, 9, 11, 13, 15, 21, 28, 37, 47, 54, 55, 55, 54, 42.3]),
    "德国": ([1965, 1980, 1990, 2000, 2010, 2020, 2024],
             [31.7, 37.4, 34.8, 36.4, 35.5, 37.9, 38.0]),
}

LONG_STYLE = {"英国": "#1f618d", "美国": "#a93226", "法国": "#7d6b91",
              "瑞典": "#1e8449", "德国": "#d68910"}


def chart_longrun():
    fig, ax = plt.subplots(figsize=(13.2, 7.2))

    # 端点标签:按最终值排序后手工错开,避免重叠
    END_OFFSET = {"法国": 6, "瑞典": -14, "德国": 0, "英国": 2, "美国": 0}
    for c, (xs, ys) in TAXGDP_LONG.items():
        ax.plot(xs, ys, color=LONG_STYLE[c], lw=2.4, marker="o", markersize=4.5,
                label=c, zorder=3, alpha=0.92)
        ax.annotate(f"{c} {ys[-1]:.0f}%", (xs[-1], ys[-1]),
                    xytext=(12, END_OFFSET[c]), textcoords="offset points",
                    va="center", fontsize=10.5,
                    color=LONG_STYLE[c], fontweight="bold")

    # 三次跃升的阴影区
    for x0, x1, lab, col in [(1914, 1918, "一战", "#a93226"),
                             (1939, 1945, "二战", "#a93226"),
                             (1960, 1975, "福利国家\n扩张", "#1e8449")]:
        ax.axvspan(x0, x1, color=col, alpha=0.08, zorder=0)
        ax.text((x0 + x1) / 2, 58.5, lab, ha="center", va="top", fontsize=9.5,
                color=col, fontweight="bold", linespacing=1.4)

    ax.axhline(25.6, color="#999", lw=1.0, ls=":", zorder=1)
    ax.text(1872, 26.5, "美国 2024:25.6%", fontsize=9, color="#777")

    ax.set_xlim(1865, 2042)
    ax.set_ylim(0, 62)
    ax.set_xlabel("年份", fontsize=11)
    ax.set_ylabel("税收总额占 GDP %(含社会保障缴款)", fontsize=11)
    ax.grid(color="#f0f0f0", lw=0.9, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(loc="upper left", frameon=False, fontsize=11, ncol=2)

    ax.set_title("一百五十年,税负翻了四到五倍——但几乎全部发生在两次大战之后",
                 fontsize=17, fontweight="bold", pad=34)
    fig.text(0.5, 0.945,
             "1870 年,这四个国家几乎一模一样:税收都只占 GDP 的 7–8%,因为都靠关税与消费税,没有所得税、没有社保、没有增值税。",
             ha="center", fontsize=10.2, color="#666")

    fig.text(0.5, 0.015,
             "读法:1870→1913 年几乎是一条平线(8% → 8–11%)。真正的跃升只有三次:一战、二战、1960–75 年的福利国家扩张。\n"
             "瑞典从 8% 冲到 54%(7 倍),法国到 49%,英国到 41%,美国只到 31% —— 差距不在「会不会收税」,而在「要不要办福利」。\n"
             "美国那条线最平,正是因为它始终没有走「社保 + 增值税」这条路;1980 年后各国普遍见顶回落,是高福利的成本开始显形。",
             ha="center", fontsize=10.3, color="#444", linespacing=1.75)

    save(fig, "10-税负率一百五十年.png")


# ================================================================
# ⑦ 三种现代税的开端与扩散
# ================================================================
# (税种, 国家, 年份, 说明)
INVENTIONS = {
    "所得税": [
        ("英国", 1799, "皮特为对法战争开征,\n战后废止,1842 年皮尔复征"),
        ("英属印度", 1860, "威尔逊为弥补 1857 年起义损失"),
        ("日本", 1887, "明治 20 年,参照英德税制"),
        ("德国(普鲁士)", 1891, "一般所得税,此前各邦零散"),
        ("美国", 1913, "宪法第十六修正案"),
        ("法国", 1914, "一战后才建立,\n比英国晚 115 年"),
    ],
    "社会保障缴款": [
        ("德国", 1883, "俾斯麦疾病保险,\n首个强制社保"),
        ("德国", 1889, "老年与伤残保险"),
        ("英国", 1911, "国民保险法,\n覆盖约 1/3 人口"),
        ("美国", 1935, "社会保障法"),
        ("法国", 1946, "全国社保体系"),
        ("日本", 1961, "全民健康保险"),
        ("中国", 1951, "劳动保险条例;\n1997 年后转向统账结合"),
        ("印度", 1952, "雇员公积金,\n覆盖正规部门"),
    ],
    "增值税": [
        ("法国", 1954, "洛雷发明,先限于批发环节;\n1968 年扩至零售"),
        ("丹麦", 1967, "首个零售环节 VAT"),
        ("德国", 1968, "欧共体指令要求"),
        ("英国", 1973, "加入欧共体的条件"),
        ("韩国", 1977, ""),
        ("日本", 1989, "消费税法,3%"),
        ("俄罗斯", 1991, "转型期建立"),
        ("中国", 1994, "分税制同期,\n17% 标准税率"),
        ("印度", 2017, "GST,取代邦税"),
    ],
}

INV_COLOR = {"所得税": "#a93226", "社会保障缴款": "#7d6b91", "增值税": "#1f618d"}


def chart_inventions():
    fig, ax = plt.subplots(figsize=(13.4, 8.6))

    rows = ["所得税", "社会保障缴款", "增值税"]
    for r, cat in enumerate(rows):
        y = len(rows) - 1 - r
        items = sorted(INVENTIONS[cat], key=lambda t: t[1])
        xs = [t[1] for t in items]
        ax.plot([xs[0], xs[-1]], [y, y], color=INV_COLOR[cat], lw=1.6,
                alpha=0.35, zorder=1)

        # 每类内部的纵向错开,避免标签重叠
        for k, (country, year, note) in enumerate(items):
            ax.scatter(year, y, s=190, color=INV_COLOR[cat], zorder=4,
                       edgecolor="white", linewidth=1.8, alpha=0.9)
            # 交替上下放置
            up = (k % 2 == 0)
            dy = 0.30 if up else -0.30
            va = "bottom" if up else "top"
            ax.annotate(f"{country}\n{year}", (year, y),
                        xytext=(0, dy * 62), textcoords="offset points",
                        ha="center", va=va, fontsize=9.5, fontweight="bold",
                        color=INV_COLOR[cat], linespacing=1.3)

        ax.text(1788, y, cat, ha="right", va="center", fontsize=14,
                fontweight="bold", color=INV_COLOR[cat])

    # 关键注释
    ax.annotate("1799 → 1914:\n等了 115 年才传到法国", xy=(1914, 2.0),
                xytext=(1862, 2.66), fontsize=10, color="#7b2418",
                ha="center", linespacing=1.5, fontweight="bold",
                arrowprops=dict(arrowstyle="->", color="#7b2418", lw=1.1,
                                connectionstyle="arc3,rad=-0.18"))
    ax.annotate("1954 → 2017:\n等了 63 年才覆盖印度", xy=(2017, 0.0),
                xytext=(1955, 0.70), fontsize=10, color="#154360",
                ha="center", linespacing=1.5, fontweight="bold",
                arrowprops=dict(arrowstyle="->", color="#154360", lw=1.1,
                                connectionstyle="arc3,rad=0.22"))
    ax.annotate("美国:至今没有增值税\n(GST/VAT 的全球唯一大空缺)",
                xy=(2020, 0.0), xytext=(1996, 1.62), fontsize=10,
                color="#a93226", ha="center", linespacing=1.5, fontweight="bold",
                arrowprops=dict(arrowstyle="->", color="#a93226", lw=1.3,
                                connectionstyle="arc3,rad=0.2"))

    ax.set_xlim(1785, 2040)
    ax.set_ylim(-0.95, 2.95)
    ax.set_yticks([])
    ax.set_xlabel("年份", fontsize=11)
    ax.set_xticks([1800, 1850, 1900, 1950, 2000])
    ax.grid(axis="x", color="#f0f0f0", lw=0.9, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)

    ax.set_title("三种现代税,三种扩散速度:社保最快,所得税最慢,增值税最晚",
                 fontsize=17, fontweight="bold", pad=34)
    fig.text(0.5, 0.945,
             "三行不是并列的三件事:它们恰好是「向所得收」「向工资收」「向消费收」三条不同的路。一个国家选了哪条,决定了它今天的税制长相。",
             ha="center", fontsize=10.0, color="#666")

    fig.text(0.5, 0.014,
             "所得税扩散慢,是因为它要求政府「看得见个人收入」——需要银行、代扣、申报,只有少数国家先做到。\n"
             "社保扩散快,是因为它的征收方式最简单:雇主代扣,不需要知道你的全部收入,只要知道你的工资。\n"
             "增值税最晚,因为它要求整条供应链都开发票 —— 这是最强的征管能力要求,所以美国至今没做,印度等到 2017 年才做。\n"
             "换句话说:三种税的门槛依次是「看见收入 → 看见工资 → 看见每一笔交易」。",
             ha="center", fontsize=10.2, color="#444", linespacing=1.75)

    save(fig, "11-三种现代税的扩散.png")


# ================================================================
# ⑧ 中国税制四次大改(四联图)
# ================================================================
def chart_china_reforms():
    fig, axes = plt.subplots(2, 2, figsize=(14.6, 10.6))
    GOLD = "#b8860b"
    RED = "#a93226"
    BLUE = "#1f618d"
    GREEN = "#1e8449"

    # ---------- (a) 780 两税法:货币化 ----------
    ax = axes[0][0]
    labels = ["天宝年间\n(约 749)", "建中元年\n(780)"]
    pct = [3.8, 83.5]
    bars = ax.bar(labels, pct, color=[GOLD, RED], width=0.5, zorder=3)
    for b, v in zip(bars, pct):
        ax.text(b.get_x() + b.get_width() / 2, v + 2.5, f"{v:.1f}%",
                ha="center", fontsize=14, fontweight="bold", color="#222")
    ax.set_ylim(0, 100)
    ax.set_ylabel("货币(钱)占岁入的比例 %", fontsize=10.5)
    ax.grid(axis="y", color="#f0f0f0", lw=0.9, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("① 780 两税法:从「收粮收布」到「收钱」", fontsize=13.5,
                 fontweight="bold", loc="left", pad=10)
    ax.text(0.03, 0.90,
            "天宝:岁入 5,220 万(贯石匹屯端),其中钱只约 200 万贯 → 杜佑说「二三十分之一」\n"
            "建中元年:税钱 1,089.8 万缗 + 谷 215.7 万斛 = 1,305.6 万(贯斛),钱成主体",
            transform=ax.transAxes, fontsize=9.2, color="#555", va="top",
            linespacing=1.6)
    ax.text(0.03, 0.03,
            "注意:两列口径不同——前者是实物与钱的混合计数,后者以钱谷两项并列;\n"
            "此图只表达「钱从边缘变成主体」这一方向,不可当作精确比值。",
            transform=ax.transAxes, fontsize=8.5, color="#999", va="bottom",
            linespacing=1.55)

    # ---------- (b) 1581 一条鞭法:白银化 ----------
    ax = axes[0][1]
    labels = ["嘉靖年间\n(1522–66)", "万历年间\n(1573–1620)", "明末赋役\n派银总额"]
    vals = [200, 450, 4000]
    colors = [GOLD, GOLD, "#d68910"]
    bars = ax.bar(labels, vals, color=colors, width=0.5, zorder=3)
    bars[2].set_alpha(0.45)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 100, f"{v:,}",
                ha="center", fontsize=12, fontweight="bold", color="#222")
    ax.set_ylim(0, 4600)
    ax.set_ylabel("万两白银", fontsize=10.5)
    ax.grid(axis="y", color="#f0f0f0", lw=0.9, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("② 1581 一条鞭法:把一切折成银", fontsize=13.5,
                 fontweight="bold", loc="left", pad=10)
    ax.annotate("", xy=(0.62, 4000), xytext=(0.38, 450),
                arrowprops=dict(arrowstyle="->", color="#7e5109", lw=1.6,
                                connectionstyle="arc3,rad=-0.25"))
    ax.text(0.03, 0.93,
            "前两柱是「解入太仓的银」;第三柱(浅色)是全口径赋役派银,\n"
            "含地方存留、差役银、上供物料 —— 两者不可直接相连。",
            transform=ax.transAxes, fontsize=9.2, color="#555", va="top",
            linespacing=1.6)

    # ---------- (c) 1723 摊丁入亩 ----------
    ax = axes[1][0]
    yrs = ["1661\n顺治十八", "1685\n康熙廿四", "1724\n雍正二年", "1766\n乾隆卅一"]
    vals = [2157, 2445, 2636, 2911]
    ax.plot([0, 1, 2, 3], vals, color=GREEN, lw=2.6, marker="o",
            markersize=8, zorder=3)
    for i, v in enumerate(vals):
        ax.annotate(f"{v:,}", (i, v), xytext=(0, 12), textcoords="offset points",
                    ha="center", fontsize=11, fontweight="bold", color="#145a32")
    ax.set_xticks([0, 1, 2, 3])
    ax.set_xticklabels(yrs, fontsize=9.5)
    ax.set_ylim(1900, 3150)
    ax.set_ylabel("田赋(地丁)银,万两", fontsize=10.5)
    ax.grid(color="#f0f0f0", lw=0.9, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("③ 1723 摊丁入亩:人头税并入土地", fontsize=13.5,
                 fontweight="bold", loc="left", pad=10)
    ax.text(0.03, 0.93,
            "总计摊入丁银 300 余万两,约占当时田赋征数(2,600 万两上下)的 12%。\n"
            "数字本身变化不大 —— 但「按人头收」这件事从制度上消失了,\n"
            "这是中国延续两千年的口赋/算赋的终点。",
            transform=ax.transAxes, fontsize=9.2, color="#555", va="top",
            linespacing=1.6)

    # ---------- (d) 1994 分税制 ----------
    ax = axes[1][1]
    yrs2 = list(range(1990, 2001))
    cen = [33.79, 29.79, 28.12, 22.02, 55.70, 52.17, 49.42, 48.90, 49.50, 51.10, 52.20]
    ax.plot(yrs2, cen, color=RED, lw=2.6, marker="o", markersize=6, zorder=3)
    ax.axvline(1994, color="#333", lw=1.3, ls=":", zorder=2)
    ax.annotate("1994\n分税制", (1994, 8), fontsize=10.5, fontweight="bold",
                ha="center", color="#333", va="bottom", linespacing=1.4)
    ax.annotate("22.0%", (1993, 22.02), xytext=(-8, -6), textcoords="offset points",
                ha="right", fontsize=11.5, fontweight="bold", color=RED)
    ax.annotate("55.7%", (1994, 55.70), xytext=(8, 6), textcoords="offset points",
                ha="left", fontsize=11.5, fontweight="bold", color=RED)
    ax.set_ylim(0, 68)
    ax.set_xlim(1989.5, 2000.5)
    ax.set_ylabel("中央财政收入占全国 %", fontsize=10.5)
    ax.grid(color="#f0f0f0", lw=0.9, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("④ 1994 分税制:一年之内 +33.7 个百分点", fontsize=13.5,
                 fontweight="bold", loc="left", pad=10)
    ax.text(0.03, 0.93,
            "与前三次不同:这一次改的不是「税基」,而是「谁拿这笔钱」。\n"
            "1993 年地方为做大返还基数突击征税,把跳跃夸大了几分;\n"
            "但即使扣掉水分,中央占比也实打实升到 50% 以上并维持至今。",
            transform=ax.transAxes, fontsize=9.2, color="#555", va="top",
            linespacing=1.6)

    fig.suptitle("中国税制四次大改:前三次改「税基」,第四次改「分钱」",
                 fontsize=18, fontweight="bold", y=0.995)
    fig.text(0.5, 0.958,
             "同一件事的四次回答:钱从哪里来(土地?人丁?交易?),以及谁有权拿这笔钱。",
             ha="center", fontsize=10.5, color="#666")
    fig.tight_layout(rect=[0, 0, 1, 0.945], h_pad=3.6, w_pad=3.4)

    save(fig, "12-中国税制四次大改.png")


# ================================================================
# ⑨ 中国税种结构 1994–2024
# ================================================================
CN_STRUCT = {
    "国内增值税": ([1994, 2000, 2010, 2020, 2024], [45.02, 36.19, 28.81, 36.80, 38.10], "#1f618d"),
    "企业所得税": ([1994, 2000, 2010, 2020, 2024], [13.82, 7.95, 17.54, 23.61, 23.37], "#d68910"),
    "营业税":     ([1994, 2000, 2010, 2015], [13.07, 14.85, 15.24, 15.46], "#7d6b91"),
    "个人所得税": ([1994, 1999, 2000, 2010, 2020, 2024], [1.42, 3.87, 5.24, 6.61, 7.50, 8.30], "#a93226"),
    "国内消费税": ([1994, 2000, 2010, 2020, 2024], [9.51, 6.82, 8.29, 7.79, 9.45], "#5dade2"),
}


def chart_cn_structure():
    fig, ax = plt.subplots(figsize=(12.8, 7.0))

    for name, (xs, ys, color) in CN_STRUCT.items():
        ax.plot(xs, ys, color=color, lw=2.5, marker="o", markersize=6,
                label=name, zorder=3)

    # 1994 与 2016 两个制度节点
    for x, lab, dy in [(1994, "1994\n分税制\n增值税上线", 0), (2016, "2016\n营改增\n营业税退场", 0)]:
        ax.axvline(x, color="#999", lw=1.2, ls=":", zorder=1)
        ax.text(x, 49, lab, ha="center", va="top", fontsize=9.5,
                color="#666", linespacing=1.5, fontweight="bold")

    ax.annotate("增值税 45.0% → 28.8%\n(营业税分流 + 生产型转消费型)",
                xy=(2010, 28.81), xytext=(2001, 21), fontsize=9.8,
                color="#154360", linespacing=1.55,
                arrowprops=dict(arrowstyle="->", color="#154360", lw=1.2,
                                connectionstyle="arc3,rad=-0.2"))
    ax.annotate("企业所得税 7.95% → 23.6%\n(2001 年起口径含全部所有制企业,\n此处跳跃部分为统计口径变化)",
                xy=(2010, 17.54), xytext=(2003.5, 5.0), fontsize=9.5,
                color="#7e5109", linespacing=1.55,
                arrowprops=dict(arrowstyle="->", color="#7e5109", lw=1.2,
                                connectionstyle="arc3,rad=0.2"))
    ax.annotate("个税 1.42% → 8.30%\n三十年只涨了 6.9 个百分点",
                xy=(2024, 8.30), xytext=(2010.5, 1.6), fontsize=9.8,
                color="#7b2418", linespacing=1.55,
                arrowprops=dict(arrowstyle="->", color="#7b2418", lw=1.2,
                                connectionstyle="arc3,rad=-0.15"))

    ax.set_xlim(1992, 2027)
    ax.set_ylim(0, 52)
    ax.set_xlabel("年份", fontsize=11)
    ax.set_ylabel("占全国税收收入 %", fontsize=11)
    ax.grid(color="#f0f0f0", lw=0.9, zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(loc="upper right", frameon=False, fontsize=10.5, ncol=2)

    ax.set_title("三十年税种结构:直接税在长,但长得很慢",
                 fontsize=17, fontweight="bold", pad=32)
    fig.text(0.5, 0.945,
             "1994–2024,增值税始终是第一大税种;企业所得税从 7.95% 涨到 23.37%;个人所得税从 3.87% 只走到 8.30%。",
             ha="center", fontsize=10.2, color="#666")

    fig.text(0.5, 0.012,
             "读法:三条线加起来就能回答「提高直接税比重」为什么难。\n"
             "增值税占比三十年只降了 7 个百分点(45.0→38.1),因为它承担着地方分成与征管效率的双重角色,动不得;\n"
             "企业所得税涨得最快,但它是「企业端」税,不改善分配;个人所得税 8.3% 的现实说明——\n"
             "税制改革的瓶颈不在税率设计,而在「能不能看见 14 亿人的收入」。",
             ha="center", fontsize=10.2, color="#444", linespacing=1.75)

    save(fig, "13-中国税种结构三十年.png")


if __name__ == "__main__":
    chart_mix()
    chart_history()
    chart_matrix()
    chart_us_levels()
    chart_development()
    chart_longrun()
    chart_inventions()
    chart_china_reforms()
    chart_cn_structure()
