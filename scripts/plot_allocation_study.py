"""Plot the public development summaries."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scripts.allocation_study import OUT


def main():
    x = pd.read_csv(OUT / "comparison.csv").query("window == 252 and bps == 5").set_index("method")
    intervals = pd.read_csv(OUT / "paired_intervals.csv", index_col=0)
    navy, teal, gray = "#163553", "#08766C", "#D4E3EC"
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 5.8))
    fig.subplots_adjust(left=0.17, right=0.96, top=0.73, bottom=0.22, wspace=0.22)
    fig.text(
        0.04,
        0.89,
        "Minimum variance matched a fixed 90/10 mix every day",
        weight="bold",
        size=20,
        color=navy,
    )
    fig.text(
        0.04,
        0.81,
        "2017–2020 development   /   252-session estimates   /   Monthly resets   /   5 bp plus impact and borrow",
        color=navy,
        size=12,
    )
    y = np.arange(len(x))
    a.barh(y, 100, color=gray, height=0.55)
    a.barh(y, x.risk_trend * 100, color=teal, height=0.55)
    for i, val in enumerate(x.risk_trend):
        a.text(val * 50, i, f"{val:.0%}", ha="center", va="center", color="white", weight="bold")
    a.set_yticks(y, x.index)
    a.set_xlim(0, 100)
    a.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    a.set_title("Trend share of portfolio variance", loc="left", color=navy, weight="bold")
    b.axvline(0, ls="--", lw=1, color=navy)
    b.hlines(y, intervals.lower, intervals.upper, color=teal, lw=3)
    b.scatter(x.sharpe - x.sharpe.iloc[0], y, color=navy, zorder=3)
    b.set_yticks([])
    b.set_xlim(-0.4, 0.6)
    b.set_title("Sharpe change vs. equal weights · 95% CI", loc="left", color=navy, weight="bold")
    for ax in [a, b]:
        ax.spines[:].set_visible(False)
        ax.set_ylim(len(x) - 0.45, -0.55)
        ax.tick_params(length=0, colors=navy, pad=7)
    fig.text(
        0.04,
        0.07,
        "Paired 21-session block bootstrap, 5,000 draws. The fixed 90/10 control was added after inspecting the allocation cap.",
        size=10,
        color=navy,
    )
    fig.savefig(OUT / "allocation.png", dpi=160)


if __name__ == "__main__":
    main()
