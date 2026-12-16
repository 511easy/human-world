#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
16-政治与税收:各国「中央 / 地方」税收划分与财政余缺

生成两张图:
  06 税收归属:中央 / 州省 / 地方 / 社保基金 各拿多少
  07 两级财政余缺:中央与地方各自的赤字(占 GDP %)

口径说明(重要):
  · 美/英/德/法/日/韩/芬 用 OECD Revenue Statistics 2025 的 2023 年
    "Attribution of tax revenues to sub-sectors of general government"
    (Table 1.3 联邦制 / Table 1.4 单一制)
  · 中/印/朝 不在该表内,按本国 2024 决算用同一思路折算:
      - 印度(CGA 2024-25):毛税收 37.96 万亿卢比,给邦 12.87 万亿(33.9%),
        中央净留 25.00 万亿(65.9%);城市地方自有税收约 0.5 万亿(1%),
        社保缴款走准政府基金不进预算,记 0
      - 中国(财政部 2024 决算):中央 9.142 万亿 + 地方 8.359 万亿
        + 社保基金缴费 8.826 万亿,合计 26.33 万亿
  · 朝鲜不存在税收,图中为其国家预算的"中央 / 地方"分成,仅作量级参照
  · 俄罗斯不进堆叠图:其"合并预算"里州级已包含地方、且含联邦转移,
    按层级直接相加会重复计算;俄罗斯在正文单列表并注明口径

用法:
    source .venv/bin/activate
    export MPLCONFIGDIR=/tmp/mplcache
    python 16-政治与税收/assets/make_charts_local.py
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Heiti SC", "Hei",
                                   "Arial Unicode MS", "Hiragino Sans GB"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 100

OUT = os.path.dirname(os.path.abspath(__file__))


def save(fig, name):
    path = os.path.join(OUT, name)
    fig.savefig(path, bbox_inches="tight", facecolor="white", dpi=160)
    plt.close(fig)
    print("saved:", path)


C_CENTRAL = "#34495e"
C_STATE = "#5b8db8"
C_LOCAL = "#1e8449"
C_SSF = "#7d6b91"

# ================================================================
# 06 税收归属
# ================================================================
# 国家: (中央, 州/省, 地方, 社保基金, 年份注)
ATTR = {
    "英国": (76.1, 0.0, 4.8, 19.1, "2023"),
    "芬兰": (59.4, 0.0, 11.2, 29.1, "2023"),
    "法国": (29.9, 0.0, 14.3, 55.3, "2023"),
    "韩国": (53.3, 0.0, 17.4, 29.2, "2023"),
    "日本": (38.6, 0.0, 22.3, 39.1, "2023"),
    "朝鲜": (73.7, 0.0, 26.3, 0.0, "2024 预算案"),
    "中国": (34.7, 0.0, 31.7, 33.5, "2024"),
    "德国": (28.5, 23.7, 8.9, 38.4, "2023"),
    "印度": (41.8, 57.4, 0.8, 0.0, "FY2024-25"),
    "美国": (41.5, 20.5, 14.5, 23.5, "2023"),
}


def chart_attribution():
    order = sorted(ATTR, key=lambda c: ATTR[c][1] + ATTR[c][2])
    n = len(order)
    fig, ax = plt.subplots(figsize=(13.4, 6.9))

    for i, c in enumerate(order):
        y = n - 1 - i
        cen, st, loc, ssf, yr = ATTR[c]
        left = 0.0
        for v, col in ((cen, C_CENTRAL), (st, C_STATE), (loc, C_LOCAL), (ssf, C_SSF)):
            if v <= 0:
                continue
            ax.barh(y, v, left=left, height=0.60, color=col,
                    edgecolor="white", linewidth=0.9, zorder=3)
            if v >= 6:
                ax.text(left + v / 2, y, f"{v:.0f}", ha="center", va="center",
                        fontsize=10, color="white", fontweight="bold", zorder=4)
            left += v

        ax.text(-1.6, y + 0.16, c, ha="right", va="center",
                fontsize=13, fontweight="bold")
        ax.text(-1.6, y - 0.20, yr, ha="right", va="center",
                fontsize=8.2, color="#999")
        share = st + loc
        ax.text(101.8, y, f"{share:.0f}%", ha="left", va="center",
                fontsize=11.5, fontweight="bold",
                color=("#1e8449" if share >= 25 else "#9a9a9a"))

    ax.set_yticks([])
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xticklabels(["0", "20%", "40%", "60%", "80%", "100%"], fontsize=10)
    ax.set_ylim(-0.66, n - 0.28)
    ax.set_xlabel("占全部税收收入的比重(社会保障缴款计为税)", fontsize=11)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#eeeeee", lw=0.9, zorder=0)
    ax.set_axisbelow(True)
    ax.text(101.8, n - 0.44, "下放比例", ha="left", va="center",
            fontsize=9, color="#666", fontweight="bold")

    handles = [Patch(facecolor=C_CENTRAL, label="中央 / 联邦"),
               Patch(facecolor=C_STATE, label="州 / 省(联邦制才有)"),
               Patch(facecolor=C_LOCAL, label="地方(市镇 / 县 / 学区)"),
               Patch(facecolor=C_SSF, label="社会保障基金(单独记账)")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.085),
              ncol=4, frameon=False, fontsize=10.3, handlelength=1.4,
              columnspacing=1.7)

    ax.set_title("税收在政府层级间的归属:英国地方只拿 5%,印度各邦拿走 58%",
                 fontsize=16.5, fontweight="bold", pad=30)
    fig.text(0.5, 0.948,
             "含社会保障缴款。美英德法日韩芬为 OECD 2023 年口径;中印朝按本国 2024 年决算折算。"
             "俄罗斯因合并预算含转移、层级相加会重复,见正文单表。",
             ha="center", fontsize=9.3, color="#666")

    fig.text(0.5, -0.055,
             "三个反直觉的地方:\n"
             "① 英国地方只拿 5% —— 不是「地方不重要」,而是它近一半的钱由中央拨款下来,"
             "税率还被中央设上限(涨 5% 以上须全民公投):「谁花钱」与「谁收钱」彻底脱钩。\n"
             "② 印度各邦拿 57% —— 这是八国里下放最彻底的,但它不是靠自己的税:"
             "宪法要求把「可分池」的 41% 直接划给邦(折成毛税收约 34%),"
             "再加上邦自有税收(邦消费税、印花税、酒税),合计才到 57%。"
             "中央只留 42%,却仍握着 GST 税率的决定权 —— 典型的「钱下放、权没下放」。\n"
             "③ 紫色那段:法国 55%、日本 39%、德国 38% 的税一收上来就归社保基金,根本不进财政预算 —— "
             "「法国税负 44%」里有一大半是看不见的保险费。",
             ha="center", fontsize=10.2, color="#444", linespacing=1.85)

    save(fig, "06-税收归属.png")


# ================================================================
# 07 两级财政余缺
# ================================================================
# 国家: (中央赤字占 GDP %, 地方赤字占 GDP %, 年份注)  负数 = 赤字
BAL = {
    "美国": (-6.4, -0.6, "FY2024"),
    "英国": (-5.6, -0.4, "2024-25"),
    "法国": (-5.2, -0.6, "2024"),
    "印度": (-4.8, -3.3, "FY2024-25"),
    "芬兰": (-4.4, 0.0, "2024"),
    "韩国": (-4.1, -0.7, "2024"),
    "中国": (-2.5, -0.5, "2024"),
    "俄罗斯": (-1.7, -0.1, "2024"),
    "日本": (-1.5, 0.4, "FY2024"),
    "德国": (-1.4, -1.1, "2024"),
}


def chart_balance():
    order = sorted(BAL, key=lambda c: BAL[c][0])
    n = len(order)
    fig, ax = plt.subplots(figsize=(12.8, 6.2))

    for i, c in enumerate(order):
        y = n - 1 - i
        ce, lo, yr = BAL[c]
        ax.plot([ce, lo], [y, y], color="#d5dbe1", lw=2.8, zorder=2,
                solid_capstyle="round")
        ax.scatter([ce], [y], s=165, color=C_CENTRAL, zorder=5,
                   edgecolor="white", linewidth=1.4)
        ax.scatter([lo], [y], s=165, color=C_LOCAL, zorder=5,
                   edgecolor="white", linewidth=1.4)
        ax.text(-8.5, y + 0.13, c, ha="left", va="center", fontsize=12.5,
                fontweight="bold")
        ax.text(-8.5, y - 0.20, yr, ha="left", va="center", fontsize=8,
                color="#aaa")
        ax.text(ce, y + 0.26, f"{ce:.1f}", ha="center", va="bottom",
                fontsize=9.2, color=C_CENTRAL, fontweight="bold")
        ax.text(lo, y - 0.32, f"{lo:+.1f}", ha="center", va="top",
                fontsize=9.2, color=C_LOCAL, fontweight="bold")

    ax.axvline(0, color="#333", lw=1.2, zorder=1)
    ax.text(0.10, n - 0.40, "平衡线", fontsize=9.5, color="#333")
    ax.set_yticks([])
    ax.set_xlim(-8.8, 1.5)
    ax.set_ylim(-0.70, n - 0.24)
    ax.set_xticks([-8, -7, -6, -5, -4, -3, -2, -1, 0, 1])
    ax.set_xticklabels(["−8", "−7", "−6", "−5", "−4", "−3", "−2", "−1",
                        "0", "+1"], fontsize=10)
    ax.set_xlabel("财政收支差额(占 GDP %,负数为赤字)", fontsize=11)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#eeeeee", lw=0.9, zorder=0)
    ax.set_axisbelow(True)

    handles = [Line2D([], [], marker="o", ls="", markersize=11,
                      markerfacecolor=C_CENTRAL, markeredgecolor="white",
                      label="中央 / 联邦政府"),
               Line2D([], [], marker="o", ls="", markersize=11,
                      markerfacecolor=C_LOCAL, markeredgecolor="white",
                      label="州省 + 地方合计")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.11),
              ncol=2, frameon=False, fontsize=10.5, columnspacing=2.6)

    ax.set_title("谁在借钱:赤字几乎全部落在中央,地方只剩零头",
                 fontsize=17, fontweight="bold", pad=30)
    fig.text(0.5, 0.948,
             "2024 年(英国 2024-25 财年;印度 FY2024-25、各邦按 GSDP)。"
             "法国「中央」为除社会保障外的中央账户;日本为一般会计基础财政收支。",
             ha="center", fontsize=9.4, color="#666")

    fig.text(0.5, -0.055,
             "三个端点值得盯:\n"
             "· 日本:中央基础财政收支赤字 9.1 万亿日元,地方却是 +2.8 万亿的黑字 —— "
             "因为「地方交付税」先把地方的洞填平,再让中央替它借。风险彻底上收,地方连破产的资格都没有。\n"
             "· 德国:联邦只 −1.4%,地方合计 −1.1%,而市镇一家 2024 年就亏出统一以来最高纪录"
             "(−248 亿欧元),2025 年还要扩到 −310 亿。「上层守规则、下层先破产」是联邦制最常见的错配。\n"
             "· 印度与美国正相反:美国各州自己借钱、自己违约(底特律 2013 年破产),"
             "印度各邦借款须中央批准,邦赤字被管在 3% 附近 —— 但 2024-25 已升到 3.3%。\n"
             "朝鲜官方口径为「收支平衡」,无可核查数据,未列入。",
             ha="center", fontsize=10.1, color="#444", linespacing=1.85)

    save(fig, "07-两级财政余缺.png")


if __name__ == "__main__":
    chart_attribution()
    chart_balance()
