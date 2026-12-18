#!/usr/bin/env python3
"""Figure for the workshop paper: full argument graph minus the direct question, per run, with 95% intervals.
Reads results/pooled_graph_vs_direct.json and results/wu_graph_qwen35_scotus/results.json.
  python scripts/make_srw_figure.py   ->  paper/naacl27_srw/fig_graph_vs_direct.pdf"""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
P = json.loads((ROOT / "results" / "pooled_graph_vs_direct.json").read_text())
S = json.loads((ROOT / "results" / "wu_graph_qwen35_scotus" / "results.json").read_text())
names = {"Terra arguments, Jev scores": "Terra / Jev", "GLM-5.3 arguments, Jev scores": "GLM-5.3 / Jev",
         "Haiku arguments, Jev scores": "Haiku / Jev", "Haiku arguments, Haiku scores": "Haiku / Haiku", "Qwen arguments, Qwen scores": "Qwen / Qwen"}
rows = []
for k, v in P["runs"].items():
    rows.append((names.get(k, k), v["vs_direct"]["points"], v["vs_direct"]["snippet_bootstrap_95"], "run"))
pool = P["pooled_vs_writer"]
rows.append(("Average of 5", pool["points"], pool["snippet_bootstrap_95"], "pool"))
full = S["Wu graph, all relations (Qwen 3.5 4B)"]["minus_direct_points"]
rows.append(("Qwen / Qwen", full["mean"], full["case_bootstrap_95"], "scotus"))

INK, MUTED, GRID, BLUE = "#1f1f1f", "#6b6b6b", "#e7e7e7", "#257de0"
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"], "font.size": 8})
fig, ax = plt.subplots(figsize=(3.1, 2.25))
ys = [7.4, 6.4, 5.4, 4.4, 3.4, 2.2, 0.6]
for y, (lab, m, (lo, hi), kind) in zip(ys, rows):
    ax.plot([lo, hi], [y, y], color=BLUE, lw=2, solid_capstyle="round", zorder=2)
    ax.plot(m, y, marker="D" if kind == "pool" else "o", ms=6 if kind == "pool" else 5, color=BLUE, mec="white", mew=1.2, zorder=3)
    T = ax.get_yaxis_transform()
    ax.text(-0.03, y, lab, transform=T, ha="right", va="center", color=INK, fontweight="bold" if kind == "pool" else "normal")
    ax.text(1.03, y, "0.0" if m == 0 else f"{m:+.1f}", transform=T, ha="left", va="center", color=MUTED)
ax.axvline(0, color=MUTED, lw=0.8, zorder=1)
for x in (-10, -5, 5, 10): ax.axvline(x, color=GRID, lw=0.6, zorder=0)
ax.text(-0.03, 8.25, "ICSI, 150 excerpts", transform=ax.get_yaxis_transform(), ha="right", va="center", color=MUTED, fontsize=7)
ax.text(-0.03, 1.4, "Supreme Court, 333", transform=ax.get_yaxis_transform(), ha="right", va="center", color=MUTED, fontsize=7)
ax.axhline(1.85, color=GRID, lw=0.8, xmin=-0.4, clip_on=False)
ax.set_xlim(-13.5, 11.5); ax.set_ylim(0, 8.7); ax.set_yticks([])
ax.set_xticks([-10, -5, 0, 5, 10]); ax.tick_params(axis="x", colors=MUTED, length=0)
ax.set_xlabel("Full graph minus direct question (points)", color=INK)
for s in ax.spines.values(): s.set_visible(False)
fig.subplots_adjust(left=0.30, right=0.88, top=0.98, bottom=0.17)
out = ROOT / "paper" / "naacl27_srw" / "fig_graph_vs_direct.pdf"; fig.savefig(out); fig.savefig(out.with_suffix(".png"), dpi=200)
print("wrote", out)
