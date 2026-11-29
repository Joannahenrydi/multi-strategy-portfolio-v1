"""Create deterministic diagnostic figures from frozen v1 result artifacts."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

DEVELOPMENT = (pd.Timestamp("2017-01-03"), pd.Timestamp("2020-12-31"))
COLORS = {
    "TSMOM v33 T1": "#2563eb",
    "Dual Momentum v1": "#dc2626",
    "Multi 50/50 (5 bps)": "#059669",
    "Multi 50/50 (10 bps)": "#d97706",
    "Multi 50/50 (20 bps)": "#7c3aed",
}


def equity_curve(returns: pd.DataFrame) -> pd.DataFrame:
    return (1 + returns.fillna(0)).cumprod()


def drawdown(returns: pd.DataFrame) -> pd.DataFrame:
    equity = equity_curve(returns)
    return equity.div(equity.cummax()).sub(1)


def style(axis: plt.Axes, title: str, ylabel: str = "") -> None:
    axis.set_title(title, loc="left", fontsize=13, weight="bold")
    axis.set_ylabel(ylabel)
    axis.grid(axis="y", alpha=0.2)
    axis.spines[["top", "right"]].set_visible(False)


def main(report_dir: Path) -> None:
    figures = report_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    returns = pd.read_csv(report_dir / "strategy_returns_daily.csv", index_col=0, parse_dates=True)
    returns = returns.loc[DEVELOPMENT[0]:DEVELOPMENT[1], [
        "tsmom_v33_t1", "dual_momentum_v1", "multi_50_50_5bps",
        "multi_50_50_10bps", "multi_50_50_20bps",
    ]]
    returns.columns = list(COLORS)

    figure, axes = plt.subplots(2, 1, figsize=(11, 8), sharex=True)
    equity_curve(returns).plot(ax=axes[0], color=[COLORS[column] for column in returns])
    drawdown(returns).plot(ax=axes[1], color=[COLORS[column] for column in returns])
    style(axes[0], "Reused development: growth of $1", "NAV")
    style(axes[1], "Drawdown", "Drawdown")
    axes[1].yaxis.set_major_formatter(lambda value, _: f"{value:.0%}")
    axes[0].legend(ncol=2, frameon=False)
    axes[1].legend().remove()
    figure.tight_layout()
    figure.savefig(figures / "development_equity_and_drawdown.png", dpi=180)
    plt.close(figure)

    daily = pd.read_csv(
        report_dir / "multi_50_50_5bps_daily.csv", index_col="session", parse_dates=True
    ).loc[DEVELOPMENT[0]:DEVELOPMENT[1]]
    risk = pd.read_csv(report_dir / "risk_contribution_and_ces.csv")
    risk = risk.loc[risk.period.eq("reused_development")].set_index("component")

    figure, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    risk.loc[["tsmom", "dual"], [
        "variance_contribution_share", "component_es_share",
    ]].rename(columns={
        "variance_contribution_share": "Variance contribution",
        "component_es_share": "Expected-shortfall contribution",
    }).plot.bar(ax=axes[0], color=["#60a5fa", "#f87171"], rot=0)
    style(axes[0], "50/50 capital is not 50/50 risk", "Share")
    axes[0].yaxis.set_major_formatter(lambda value, _: f"{value:.0%}")
    axes[0].legend(frameon=False)

    worst_dual = daily.dual_contribution.le(daily.dual_contribution.quantile(0.05))
    axes[1].scatter(
        daily.dual_contribution.loc[~worst_dual],
        daily.tsmom_contribution.loc[~worst_dual],
        s=12, alpha=0.35, color="#64748b", label="Other sessions",
    )
    axes[1].scatter(
        daily.dual_contribution.loc[worst_dual],
        daily.tsmom_contribution.loc[worst_dual],
        s=24, alpha=0.8, color="#dc2626", label="Dual worst 5%",
    )
    axes[1].axhline(0, color="black", linewidth=0.7)
    axes[1].axvline(0, color="black", linewidth=0.7)
    style(axes[1], "Common left-tail exposure", "TSMOM daily contribution")
    axes[1].set_xlabel("Dual Momentum daily contribution")
    axes[1].legend(frameon=False)
    figure.tight_layout()
    figure.savefig(figures / "development_risk_and_tail.png", dpi=180)
    plt.close(figure)

    figure, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    daily[["tsmom_capital_weight", "dual_capital_weight"]].plot(
        ax=axes[0], color=["#2563eb", "#dc2626"]
    )
    style(axes[0], "Capital weights drift and reset monthly", "Capital share")
    axes[0].yaxis.set_major_formatter(lambda value, _: f"{value:.0%}")
    axes[0].legend(["TSMOM", "Dual Momentum"], frameon=False)
    rolling = (
        daily.tsmom_contribution.rolling(63).corr(daily.dual_contribution)
    )
    rolling.plot(ax=axes[1], color="#7c3aed")
    axes[1].axhline(0, color="black", linewidth=0.7)
    style(axes[1], "63-session rolling contribution correlation", "Correlation")
    figure.tight_layout()
    figure.savefig(figures / "development_capital_and_correlation.png", dpi=180)
    plt.close(figure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--report-dir", type=Path, default=Path("reports/multi_strategy_v1")
    )
    main(parser.parse_args().report_dir)
