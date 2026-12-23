"""bench/results/locomo-*.json → README 용 막대그림 (PNG).

    uv run --with matplotlib python bench/scripts/chart.py bench/results/locomo-2026-12-21.json docs/assets/benchmark-locomo.png

Folio 줄은 파란색, 나머지는 회색 (강조 하나 + 회색). 세 칸이 같은 순서(정답률 높은 순)를 쓴다.
"""

from __future__ import annotations

import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
from matplotlib import font_manager

ACCENT, MUTED = "#257de0", "#b4b4b4"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

LABELS = {  # summarize.py 이름 → 그림 이름
    "Hindsight (오픈소스)": "Hindsight",
    "Folio (드림+원문 근거)": "Folio 페이지 + 원문 근거",
    "Folio (원문 검색)": "Folio 원문만",
    "mem0 (오픈소스)": "mem0",
    "Folio (드림 페이지만)": "Folio 페이지만",
}


def main(src: str, out: str) -> None:
    for path in ("/System/Library/Fonts/AppleSDGothicNeo.ttc",):
        font_manager.fontManager.addfont(path)
    plt.rcParams.update({"font.family": "Apple SD Gothic Neo", "font.size": 11, "text.color": INK})
    data = json.load(open(src))
    rows = sorted(data.items(), key=lambda kv: kv[1]["overall"])  # 위에서부터 높은 순 (barh 는 아래부터 그림)
    names = [LABELS.get(k, k) for k, _ in rows]
    colors = [ACCENT if k.startswith("Folio") else MUTED for k, _ in rows]
    panels = [
        ("정답률 (%)", "높을수록 좋음", [r["overall"] for _, r in rows], lambda v: f"{v:.1f}", 100),
        ("질문당 넘긴 기억 (토큰)", "적을수록 싸고 빠름", [r["context_tokens"] for _, r in rows], lambda v: f"{v:,.0f}", None),
        ("검색 시간 중앙값 (초)", "짧을수록 좋음", [r["search_p50_ms"] / 1000 for _, r in rows], lambda v: f"{v:.1f}", None),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 3.9), dpi=200, gridspec_kw={"wspace": 0.08})
    for i, (ax, (title, sub, vals, fmt, xmax)) in enumerate(zip(axes, panels, strict=True)):
        ax.barh(range(len(vals)), vals, color=colors, height=0.62, edgecolor="white", linewidth=2)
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
    fig.text(0.005, -0.04, "LoCoMo 질문 1,540개 · 답변·채점 claude-haiku-5-5 · mem0·Hindsight 오픈소스판 · 같은 맥에서 측정 (2026-12-21)",
             fontsize=9, color=INK2)
    fig.savefig(out, bbox_inches="tight", facecolor="white", pad_inches=0.25)


if __name__ == "__main__":
    main(*sys.argv[1:3])
