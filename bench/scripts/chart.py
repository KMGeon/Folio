"""bench/results/locomo-*.json → README 용 막대그림 (PNG).

    uv run --with matplotlib python bench/scripts/chart.py bench/results/locomo-2026-12-28.json docs/assets/benchmark-locomo.png [ko|en|ja|zh-CN]

첫 화면의 벤치마크 구간과 같은 저녁 숲 색이다: Folio 줄은 올리브 연두, 나머지는 흐린 이끼색. 세 칸이 같은 순서(정답률 높은 순)를 쓴다.
"""

from __future__ import annotations

import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
from matplotlib import font_manager

ACCENT, MUTED = "#82dc28", "#7fa896"
GROUND, INK, INK2, GRID, AXIS = "#0f2a30", "#fbf5e2", "#c5d6cb", "#1f4e49", "#3a6a58"

FOLIO_ROWS = ("Folio (드림+원문 근거)", "Folio (원문 검색)", "Folio (드림 페이지만)")  # summarize.py 이름
OTHERS = {"Hindsight (오픈소스)": "Hindsight", "mem0 (오픈소스)": "mem0"}
FONTS = "/System/Library/Fonts/"
TEXT = {  # 말마다: 글꼴, Folio 줄 이름 셋(FOLIO_ROWS 순서), 칸 제목·설명 셋, 아래 설명
    "ko": {
        "font": "AppleSDGothicNeo.ttc",
        "rows": ("Folio 페이지 + 원문 근거", "Folio 원문만", "Folio 페이지만"),
        "panels": (
            ("정답률 (%)", "높을수록 좋음"),
            ("질문당 넘긴 기억 (토큰)", "적을수록 싸고 빠름"),
            ("검색 시간 중앙값 (초)", "짧을수록 좋음"),
        ),
        "note": "LoCoMo 질문 1,540개 · 답변·채점 claude-haiku-5-5 · mem0·Hindsight 오픈소스판 · 같은 맥에서 측정 (Folio 0.13.0 2026-12-28, 나머지 2026-12-21)",
    },
    "en": {
        "font": "HelveticaNeue.ttc",
        "rows": ("Folio pages + source notes", "Folio source notes only", "Folio pages only"),
        "panels": (
            ("Accuracy (%)", "higher is better"),
            ("Memory per question (tokens)", "lower is cheaper"),
            ("Median search time (s)", "lower is better"),
        ),
        "note": "LoCoMo, 1,540 questions · answered and graded by claude-haiku-5-5 · open-source mem0 and Hindsight · same Mac (Folio 0.13.0 2026-12-28, others 2026-12-21)",
    },
    "ja": {
        "font": "ヒラギノ角ゴシック W3.ttc",
        "rows": ("Folio ページ + 原文の根拠", "Folio 原文のみ", "Folio ページのみ"),
        "panels": (
            ("正答率 (%)", "高いほど良い"),
            ("質問ごとの記憶量 (トークン)", "少ないほど安く速い"),
            ("検索時間の中央値 (秒)", "短いほど良い"),
        ),
        "note": "LoCoMo 1,540問 · 回答と採点は claude-haiku-5-5 · mem0・Hindsight はオープンソース版 · 同じ Mac で測定 (Folio 0.13.0 2026-12-28、ほか 2026-12-21)",
    },
    "zh-CN": {
        "font": "Hiragino Sans GB.ttc",
        "rows": ("Folio 页面 + 原文依据", "Folio 仅原文", "Folio 仅页面"),
        "panels": (("正确率 (%)", "越高越好"), ("每个问题的记忆量 (token)", "越少越省"), ("搜索时间中位数 (秒)", "越短越好")),
        "note": "LoCoMo 1,540 个问题 · 由 claude-haiku-5-5 回答和评分 · mem0、Hindsight 为开源版 · 同一台 Mac 测量 (Folio 0.13.0 2026-12-28，其余 2026-12-21)",
    },
}


def main(src: str, out: str, lang: str = "ko") -> None:
    text = TEXT[lang]
    labels = OTHERS | dict(zip(FOLIO_ROWS, text["rows"], strict=True))
    font_manager.fontManager.addfont(FONTS + text["font"])
    family = font_manager.FontProperties(fname=FONTS + text["font"]).get_name()
    plt.rcParams.update({"font.family": family, "font.size": 11, "text.color": INK, "axes.facecolor": GROUND, "ytick.labelcolor": INK})
    data = json.load(open(src))
    rows = sorted(data.items(), key=lambda kv: kv[1]["overall"])  # 위에서부터 높은 순 (barh 는 아래부터 그림)
    names = [labels.get(k, k) for k, _ in rows]
    colors = [ACCENT if k.startswith("Folio") else MUTED for k, _ in rows]
    accuracy, tokens, seconds = text["panels"]
    panels = [
        (*accuracy, [r["overall"] for _, r in rows], lambda v: f"{v:.1f}", 100),
        (*tokens, [r["context_tokens"] for _, r in rows], lambda v: f"{v:,.0f}", None),
        (*seconds, [r["search_p50_ms"] / 1000 for _, r in rows], lambda v: f"{v:.1f}", None),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 3.9), dpi=200, gridspec_kw={"wspace": 0.08})
    for i, (ax, (title, sub, vals, fmt, xmax)) in enumerate(zip(axes, panels, strict=True)):
        ax.barh(range(len(vals)), vals, color=colors, height=0.62, edgecolor=GROUND, linewidth=2)
        top = xmax or max(vals) * 1.22
        ax.set_xlim(0, top)
        for y, v in enumerate(vals):
            ax.text(v + top * 0.015, y, fmt(v), va="center", fontsize=10.5, color=INK)
        ax.set_title(title, loc="left", fontsize=12.5, fontweight="bold", pad=18)
        ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=9.5, color=INK2)
        ax.set_yticks(range(len(vals)))
        ax.set_yticklabels(names if i == 0 else [""] * len(vals))
        ax.tick_params(axis="y", length=0, labelsize=11)
        ax.tick_params(axis="x", colors=INK2, labelsize=9, length=0)
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.grid(axis="x", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right", "bottom"):
            ax.spines[side].set_visible(False)
        ax.spines["left"].set_color(AXIS)
    for lbl, (k, _) in zip(axes[0].get_yticklabels(), rows, strict=True):
        if k.startswith("Folio"):
            lbl.set_fontweight("bold")
    fig.text(0.005, -0.04, text["note"], fontsize=9, color=INK2)
    fig.savefig(out, bbox_inches="tight", facecolor=GROUND, pad_inches=0.3)


if __name__ == "__main__":
    main(*sys.argv[1:4])
