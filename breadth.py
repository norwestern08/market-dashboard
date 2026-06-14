"""
Main entry point. Run this daily after market close.

Usage:
    python main.py

Outputs:
    output/dashboard_data.json  -- full structured data for the dashboard artifact
    output/report.md            -- human-readable daily report (for email)
"""

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from config import (
    SECTOR_ETFS, EQUITY_RISK, BOND_MARKET, MAG7, THEME_BASKETS, BENCHMARK,
)
from data_fetch import fetch_price_history, resolve_dollar_index
from breadth import fetch_breadth_history, compute_breadth_metrics
from analytics import (
    equity_risk_table, bond_market_table, credit_spreads_table,
    dollar_and_commodities, sector_rs_table, rrg_data, mag7_table,
    theme_baskets_table, compute_allocation_model, suggested_allocation,
    compute_regime_score,
)


def _clean(obj):
    """Recursively convert numpy types and NaN/inf to JSON-safe Python types."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    return obj


def build_dashboard_data() -> dict:
    print("Fetching price history...")
    price_df = fetch_price_history()
    print(f"  Got {price_df.shape[0]} days x {price_df.shape[1]} tickers")

    print("Fetching breadth proxy universe...")
    breadth_df = fetch_breadth_history()
    breadth_metrics = compute_breadth_metrics(breadth_df)
    print(f"  Breadth universe size: {breadth_metrics['breadth_universe_size']}")

    print("Resolving dollar index...")
    dxy_series = resolve_dollar_index(price_df)

    print("Computing regime tables...")
    equity_rows = equity_risk_table(price_df)
    bond_info = bond_market_table(price_df)
    credit_rows = credit_spreads_table(price_df)
    dxc = dollar_and_commodities(price_df, dxy_series)

    print("Computing sector relative strength and RRG...")
    sector_rows = sector_rs_table(price_df)
    rrg = rrg_data(price_df)

    print("Computing leadership tables...")
    mag7_rows = mag7_table(price_df)
    theme_rows = theme_baskets_table(price_df)

    print("Computing tactical allocation model...")
    tlt_chg_5d = bond_info["rows"][0]["chg_5d_pct"] if bond_info["rows"] else 0.0
    allocation_model = compute_allocation_model(
        price_df, sector_rows, credit_rows, dxc["dxy_chg_5d_pct"] or 0.0, tlt_chg_5d or 0.0
    )
    allocation_weights = suggested_allocation(allocation_model, SECTOR_ETFS)

    print("Computing regime score...")
    regime = compute_regime_score(equity_rows, bond_info, credit_rows, dxc["dxy_chg_5d_pct"] or 0.0, breadth_metrics)

    # Own / Avoid lists from top/bottom ranked sectors
    ranked = allocation_model["ranked"]
    own = [SECTOR_ETFS[t] for t, _ in ranked[:3]]
    avoid = [SECTOR_ETFS[t] for t, _ in ranked[-3:]]

    last_date = price_df.index[-1]

    data = {
        "as_of": last_date.strftime("%Y-%m-%d"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "decision": {
            "regime": regime,
            "own": own,
            "avoid": avoid,
        },
        "equity_risk": equity_rows,
        "bond_market": bond_info,
        "credit_spreads": credit_rows,
        "macro": dxc,
        "sector_rs": sector_rows,
        "rrg": rrg,
        "breadth": breadth_metrics,
        "mag7": mag7_rows,
        "theme_baskets": theme_rows,
        "allocation": {
            "scores": allocation_model["scores"],
            "ranked": allocation_model["ranked"],
            "components": allocation_model["components"],
            "suggested_weights": allocation_weights,
        },
    }

    return _clean(data)


def render_markdown_report(data: dict) -> str:
    d = data["decision"]
    regime = d["regime"]

    lines = []
    lines.append(f"# Capital flow & market regime report — {data['as_of']}\n")

    lines.append("## Daily decision\n")
    lines.append(f"- **Trend:** {regime['trend']}")
    lines.append(f"- **Breadth:** {regime['breadth_label']}")
    lines.append(f"- **Credit:** {regime['credit_label']}")
    lines.append(f"- **Dollar:** {regime['dollar_label']}")
    lines.append(f"- **Regime score:** {regime['regime_score']}/100")
    lines.append(f"- **1-5 day bias:** {regime['bias_1_5_day']}")
    lines.append(f"- **1-4 week bias:** {regime['bias_1_4_week']}")
    lines.append(f"- **Own:** {', '.join(d['own'])}")
    lines.append(f"- **Avoid:** {', '.join(d['avoid'])}\n")

    lines.append("## Sector relative strength (vs SPY)\n")
    lines.append("| Rank | Sector | 5d | 20d | 60d |")
    lines.append("|---|---|---|---|---|")
    for row in data["sector_rs"]:
        lines.append(
            f"| {row['rank']} | {row['label']} | {row['rs_5d']} | {row['rs_20d']} | {row['rs_60d']} |"
        )
    lines.append("")

    lines.append("## RRG quadrants\n")
    for ticker, info in data["rrg"].items():
        lines.append(f"- **{info['label']} ({ticker}):** {info['quadrant']}")
    lines.append("")

    lines.append("## Tactical allocation\n")
    lines.append("| Sector | Score | Suggested weight |")
    lines.append("|---|---|---|")
    for w in data["allocation"]["suggested_weights"]:
        score_str = w["score"] if w["score"] is not None else "—"
        lines.append(f"| {w['label']} | {score_str} | {w['weight_pct']}% |")
    lines.append("")

    lines.append("## Market breadth\n")
    b = data["breadth"]
    lines.append(f"- % above 20DMA: {b['pct_above_20dma']}%")
    lines.append(f"- % above 50DMA: {b['pct_above_50dma']}%")
    lines.append(f"- % above 200DMA: {b['pct_above_200dma']}%")
    lines.append(f"- New highs / lows (proxy basket): {b['new_highs']} / {b['new_lows']}")
    lines.append("")

    lines.append("## Credit spreads\n")
    for row in data["credit_spreads"]:
        arrow = "↑" if row["rising"] else "↓"
        lines.append(f"- {row['pair']}: {row['ratio']} ({arrow} {row['chg_5d_pct']}% over 5d) — {row['signal']}")
    lines.append("")

    lines.append("## Macro\n")
    m = data["macro"]
    lines.append(f"- DXY: {m['dxy_level']} ({m['dxy_chg_5d_pct']}% 5d) — {m['dxy_signal']}")
    if m["gold_copper_ratio"]:
        lines.append(f"- Gold/Copper ratio: {m['gold_copper_ratio']} — {m['gold_copper_signal']}")
    lines.append("")

    lines.append("## Magnificent 7\n")
    lines.append("| Stock | Price | RS 5d vs SPY | vs 50DMA | vs 200DMA |")
    lines.append("|---|---|---|---|---|")
    for row in data["mag7"]:
        lines.append(
            f"| {row['name']} | {row['price']} | {row['rs_5d_vs_spy']} | {row['vs_50dma_pct']} | {row['vs_200dma_pct']} |"
        )
    lines.append("")

    return "\n".join(lines)


def main():
    out_dir = Path(__file__).parent / "output"
    out_dir.mkdir(exist_ok=True)

    data = build_dashboard_data()

    json_path = out_dir / "dashboard_data.json"
    with open(json_path, "w") as f:
        json.dump(data, f, indent=2)
    print(f"Wrote {json_path}")

    report = render_markdown_report(data)
    report_path = out_dir / "report.md"
    with open(report_path, "w") as f:
        f.write(report)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
