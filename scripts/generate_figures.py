#!/usr/bin/env python3
"""
Generate publication-grade 300-DPI figure for Study 2:
  - figures/fig1_tunnel_confounder_and_audit.png
"""
import json
import os
from collections import Counter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG_DIR = os.path.join(ROOT, "figures")
os.makedirs(FIG_DIR, exist_ok=True)

tc = json.load(open(os.path.join(ROOT, "data", "processed", "translation_confounder_audit.json")))
agy = json.load(open(os.path.join(ROOT, "data", "processed", "tunnel_antigravity_audit.json")))
grk = json.load(open(os.path.join(ROOT, "data", "processed", "tunnel_grok_hostile_review.json")))

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
})

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=300)

# Panel A: Translation-Era Confounder Audit (Size-matched N=750)
cats = [
    "50% Null\nBaseline",
    "Modern-Only\nLate Midrash\nvs Classical B\n(N=750 vs 750)",
    "Victorian PD\nLate Midrash\nvs Classical B\n(N=750 vs 750)",
]
vals = [
    50.0,
    100.0 * tc["frac_A_closer_to_C_modern_than_B"],
    100.0 * tc["frac_A_closer_to_C_victorian_than_B"],
]
cols = ["#95A5A6", "#2471A3", "#C0392B"]
bars = ax1.bar(np.arange(len(cats)), vals, color=cols, width=0.52)
ax1.axhline(50.0, linestyle="--", color="#555555", lw=1.1)
for bar, v in zip(bars, vals):
    ax1.text(bar.get_x() + bar.get_width() / 2, v + 1.2, f"{v:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold")

ax1.annotate("+10.0 pts real\nlate-midrash signal\n(p = 6.6e-12)", xy=(0.82, 59.5), xytext=(0.05, 72.5),
             arrowprops=dict(arrowstyle="->", color="#1B4F72", lw=1.3), fontsize=8.5, color="#1B4F72", fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#2471A3", alpha=0.9))
ax1.annotate("+11.3 pts Victorian\ntranslation confounder\n(Charles/Friedlander/Gaster)", xy=(1.82, 70.8), xytext=(0.98, 82.0),
             arrowprops=dict(arrowstyle="->", color="#922B21", lw=1.3), fontsize=8.5, color="#922B21", fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#C0392B", alpha=0.9))

ax1.set_xticks(np.arange(len(cats)))
ax1.set_xticklabels(cats, fontsize=8.5)
ax1.set_ylabel("% of Second Temple Passages (n=1,189) Closer to Late C")
ax1.set_ylim(0, 95)
ax1.set_title("A. Translation-Era Confounder Audit\n(Isolating Real Signal vs. 19th-c. Diction Bias)", fontsize=10.5, fontweight="bold")

# Panel B: Dual-Model Adversarial Audit of Top 60 Unsupervised Surface Candidates
ca = Counter(x["verdict"] for x in agy)
cg = Counter(x["verdict"] for x in grk)
order = [
    ("TRIVIAL_OR_COINCIDENTAL", "Trivial / Lexical\nFalse Friend"),
    ("FOOTNOTE_CONTAMINATION", "Footnote / Apparatus\nContamination"),
    ("KNOWN_DIRECT_RECEPTION", "Known Direct\nMedieval Reception"),
    ("CLASSICAL_ATTESTED_FALSE_GAP", "Classical-Attested\nFalse Gap"),
    ("SURVIVING_GHOST_PARALLEL", "Disputed / Borderline\nGhost Parallel"),
]
x = np.arange(len(order))
w = 0.36
va = [ca[k] for k, _ in order]
vg = [cg[k] for k, _ in order]
b1 = ax2.bar(x - w / 2, va, width=w, color="#2E86C1", label="Antigravity (Gemini 4 Neon)")
b2 = ax2.bar(x + w / 2, vg, width=w, color="#D35400", label="Grok (Hostile Peer Reviewer)")
for bar in list(b1) + list(b2):
    h = bar.get_height()
    ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.8, f"{int(h)}", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

ax2.set_xticks(x)
ax2.set_xticklabels([lbl for _, lbl in order], fontsize=8.2)
ax2.set_ylabel("Count of Candidate Pairs (out of Top 60)")
ax2.set_ylim(0, 58)
ax2.set_title("B. Experiment 2A Adversarial Audit (n=60)\n(88.3% Agreement, Cohen's kappa = 0.680)", fontsize=10.5, fontweight="bold")
ax2.legend(frameon=False, loc="upper right")

plt.tight_layout()
plt.savefig(os.path.join(FIG_DIR, "fig1_tunnel_confounder_and_audit.png"), dpi=300)
plt.close()
print("Saved Study 2 figure.")
