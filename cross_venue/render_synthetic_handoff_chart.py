"""Render the explicitly synthetic quote-context figure used in study_handoff.md."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt

from cross_venue.gaps import compute_gap_metrics
from cross_venue.normalize import normalize_quotes


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "cross_venue" / "fixtures" / "paired_quotes.synthetic.jsonl"
OUTPUT = ROOT / "cross_venue" / "figures" / "synthetic_quote_context.png"
PAIR = {
    "match_status": "matched",
    "market_ids": {"polymarket": "fixture-poly-001", "kalshi": "fixture-kalshi-001"},
    "rule_versions": {"polymarket": "synthetic-v1", "kalshi": "synthetic-v1"},
    "target_outcome": {"polymarket": "yes", "kalshi": "yes"},
}


def main() -> None:
    rows = [json.loads(line) for line in FIXTURE.read_text().splitlines() if line.strip()]
    normalized = normalize_quotes(rows, {"fixture-pair-001": PAIR}, max_skew_seconds=5)
    pairs = sorted(normalized["pairs"], key=lambda row: row["event_ts_utc"])
    metrics = [compute_gap_metrics(pair) for pair in pairs]
    observation_times = [
        datetime.fromisoformat(row["polymarket_observed_at_utc"].replace("Z", "+00:00"))
        + (datetime.fromisoformat(row["kalshi_observed_at_utc"].replace("Z", "+00:00"))
           - datetime.fromisoformat(row["polymarket_observed_at_utc"].replace("Z", "+00:00"))) / 2
        for row in pairs
    ]
    x = list(range(len(pairs)))

    fig, ax = plt.subplots(figsize=(10, 5.2), constrained_layout=True)
    for venue, color in (("polymarket", "#6b4eff"), ("kalshi", "#159c83")):
        mids = [item[f"{venue}_mid"] for item in metrics]
        bids = [row[f"{venue}_bid"] for row in pairs]
        asks = [row[f"{venue}_ask"] for row in pairs]
        ax.plot(x, mids, marker="o", linewidth=2, color=color, label=f"{venue.title()} midpoint")
        ax.fill_between(x, bids, asks, color=color, alpha=0.16, label=f"{venue.title()} bid–ask")

    for xi, item, pair in zip(x, metrics, pairs):
        ax.text(
            xi, 0.96,
            f"signed gap {item['signed_mid_gap']:+.1%}\nskew {pair['time_skew_seconds']:.0f}s",
            transform=ax.get_xaxis_transform(), ha="center", va="top", fontsize=8,
        )

    ax.set_ylim(0.44, 0.58)
    ax.set_ylabel("Probability for the shared synthetic outcome")
    ax.set_xlabel("Synthetic observation time (UTC)")
    ax.set_xticks(x, [value.strftime("%H:%M:%S UTC") for value in observation_times])
    ax.grid(axis="y", alpha=0.25)
    ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize=8)
    ax.set_title("Synthetic demonstration only — not venue data or a trade signal", fontsize=12, weight="bold")
    fig.text(
        0.5, -0.015,
        "Hand-authored fixture • staleness unassessed • displayed sizes are illustrative • fees/depth/access not validated",
        ha="center", fontsize=8, color="#555555",
    )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT, dpi=160, bbox_inches="tight")
    plt.close(fig)
    print(OUTPUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
