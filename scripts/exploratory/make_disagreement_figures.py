#!/usr/bin/env python3
"""Figures for the exploratory disagreement analysis, from results/disagreement_analysis.json (matplotlib).

  report/fig_quiet_professor.pdf   accuracy of every method on quiet and on talkative professors
  report/fig_quiet_context.pdf     the same split as context grows, for the two models run at all three lengths

Usage: python3 scripts/exploratory/make_disagreement_figures.py   (run disagreement_analysis.py first)
"""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent.parent
O = json.loads((ROOT / "results" / "disagreement_analysis.json").read_text())
BLUE, ORANGE, INK, SOFT, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e3e3e3"
plt.rcParams.update({"font.family": "serif", "font.size": 8, "pdf.fonttype": 42, "ps.fonttype": 42, "axes.edgecolor": GRID,
                     "xtick.color": SOFT, "ytick.color": INK, "axes.labelcolor": SOFT, "text.color": INK})


def fig_methods():
    q, t = O["by_word_share"]["quiet"], O["by_word_share"]["talkative"]
    groups = [("Asking directly", ["direct: Sonnet", "direct: GLM", "direct: Terra", "direct: Haiku", "direct: Jev"]),
              ("Factor graph of Wu et al.", ["Wu graph: Terra", "Wu graph: GLM", "Wu graph: Haiku"]),
              ("Ours: grounded extension", ["ours, grounded: Terra", "ours, grounded: GLM", "ours, grounded: Haiku"]),
              ("Ours: QBAF", ["ours, QBAF: Terra", "ours, QBAF: GLM", "ours, QBAF: Haiku"])]
    fig, ax = plt.subplots(figsize=(3.35, 4.3)); y = 0; ticks, labels = [], []
    for title, ms in groups:
        ax.text(0, y - 0.15, title, fontsize=7.6, fontweight="bold", va="center", ha="left"); y += 1
        for m in ms:
            ax.plot([q[m], t[m]], [y, y], color=GRID, lw=2, zorder=1, solid_capstyle="round")
            ax.scatter(q[m], y, s=26, color=ORANGE, zorder=3, edgecolor="white", linewidth=0.8)
            ax.scatter(t[m], y, s=26, color=BLUE, zorder=3, edgecolor="white", linewidth=0.8, marker="s")
            name = m.split(": ")[1]
            ticks.append(y); labels.append(name + (" arguments" if not m.startswith("direct") else "")); y += 1
        y += 0.5
    ax.axvline(50, color=SOFT, lw=0.8, ls=(0, (2, 2)), zorder=0); ax.text(51.5, -0.55, "chance", fontsize=6.8, color=SOFT, ha="left", va="center")
    ax.set_yticks(ticks); ax.set_yticklabels(labels, fontsize=7.4); ax.set_ylim(y - 0.3, -0.9); ax.set_xlim(0, 100)
    ax.set_xlabel("Accuracy (%)"); ax.xaxis.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.scatter([], [], s=26, color=ORANGE, label=f"Professor has under 40% of the words (n={q['n']})")
    ax.scatter([], [], s=26, color=BLUE, marker="s", label=f"Professor has 40% or more (n={t['n']})")
    ax.legend(loc="upper center", bbox_to_anchor=(0.42, 1.11), frameon=False, fontsize=7, handletextpad=0.2, borderaxespad=0)
    fig.savefig(ROOT / "report" / "fig_quiet_professor.pdf", bbox_inches="tight"); fig.savefig("/tmp/fig_quiet_professor.png", dpi=220, bbox_inches="tight"); plt.close(fig)


def fig_context():
    C = O["context"]; xs = [0, 1, 2]; xl = ["6 turns", "+15", "+60"]
    fig, axes = plt.subplots(1, 2, figsize=(3.35, 1.9), sharey=True)
    for ax, (key, name) in zip(axes, (("jev", "Jev direct"), ("glm", "GLM-5.3 direct"))):
        qv = [C[k][key]["quiet"] for k in C]; tv = [C[k][key]["talkative"] for k in C]
        ax.plot(xs, tv, color=BLUE, lw=2, marker="s", ms=4.5, mec="white", mew=0.8); ax.plot(xs, qv, color=ORANGE, lw=2, marker="o", ms=5, mec="white", mew=0.8)
        for x, v in zip(xs, tv): ax.text(x, v + 3.5, f"{v:.0f}", ha="center", fontsize=6.8)
        for x, v in zip(xs, qv): ax.text(x, v - 9.5, f"{v:.0f}", ha="center", fontsize=6.8, zorder=5, bbox=dict(facecolor="white", edgecolor="none", pad=0.8))
        ax.axhline(50, color=SOFT, lw=0.8, ls=(0, (2, 2)), zorder=0)
        ax.set_title(name, fontsize=8, loc="left"); ax.set_xticks(xs); ax.set_xticklabels(xl, fontsize=7); ax.set_xlim(-0.3, 2.3); ax.set_ylim(38, 102)
        ax.yaxis.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True)
        for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
        ax.tick_params(axis="y", length=0, labelcolor=SOFT)
    axes[0].set_ylabel("Accuracy (%)")
    fig.supxlabel("Context (extra segments per side)", fontsize=7, color=SOFT, y=-0.08)
    axes[0].plot([], [], color=ORANGE, lw=2, marker="o", ms=5, label="Quiet at 6 turns (n=41)"); axes[0].plot([], [], color=BLUE, lw=2, marker="s", ms=4.5, label="Talkative (n=109)")
    fig.legend(loc="upper center", ncol=2, frameon=False, fontsize=7, bbox_to_anchor=(0.54, 1.09), handlelength=1.6, columnspacing=1.2)
    fig.subplots_adjust(wspace=0.12)
    fig.savefig(ROOT / "report" / "fig_quiet_context.pdf", bbox_inches="tight"); fig.savefig("/tmp/fig_quiet_context.png", dpi=220, bbox_inches="tight"); plt.close(fig)


if __name__ == "__main__":
    fig_methods(); fig_context(); print("wrote report/fig_quiet_professor.pdf and report/fig_quiet_context.pdf")
