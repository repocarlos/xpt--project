"""Create a clearly synthetic Weather study record and static dashboard preview."""

from __future__ import annotations

from html import escape
from typing import Any, Mapping, Sequence


FAMILY_COLORS = {
    "daily_temperature": "#2563eb",
    "precipitation_threshold": "#059669",
    "tropical_cyclone_landfall": "#d97706",
}


def build_dashboard_record(
    study: Mapping[str, Any],
    markets: Sequence[Mapping[str, Any]],
    forecasts: Sequence[Mapping[str, Any]],
    contracts: Sequence[Mapping[str, Any]],
    *,
    seed: int,
    events_per_family: int,
) -> dict[str, Any]:
    """Map the fixture into shared study-record v1.0.0 without empirical claims."""
    families = study.get("families", [])
    first = min(market["valid_from"] for market in contracts)
    last = max(market["valid_to"] for market in contracts)
    metrics = []
    for family in families:
        calibration = family.get("calibration") or {}
        for field, label in (("brier_score", "Brier score"), ("log_loss", "Log loss")):
            value = calibration.get(field)
            if isinstance(value, (int, float)):
                metrics.append({
                    "name": f"{family['family']} synthetic holdout {label.lower()}",
                    "value": value,
                    "unit": "score",
                    "definition": (
        f"Synthetic generated fixture only; chronological event holdout, "
                        f"{calibration.get('event_count', 0)} events. Not evidence of real forecast skill."
                    ),
                })

    family_names = [family["family"] for family in families]
    record = {
        "schema_version": "1.0.0",
        "study_id": "weather-synthetic-preview",
        "study_type": "weather_probability_comparison",
        "sector": "weather",
        "title": "Weather market and forecast comparison — synthetic preview",
        "research_question": "Can the shared dashboard display aligned market quotes and forecast probabilities by weather family?",
        "example_notice": (
            "SYNTHETIC PREVIEW ONLY. Events, quotes, forecasts, outcomes, permissions, and reviewer references "
            "are generated fixtures. This record is not an empirical result or a source approval."
        ),
        "contract_scope": {
            "description": "Generated daily event fixtures across multiple weather families; no real venue or cohort is selected.",
            "markets": list(contracts),
        },
        "data_coverage": {
            "start": first,
            "end": last,
            "sample_count": len(markets),
            "coverage_summary": (
                f"Synthetic fixture only: {len(markets)} generated event quotes and "
                f"{len(forecasts)} generated forecast-model rows across {len(family_names)} families."
            ),
            "known_gaps": [
                "No provider history, source coverage, or real settlement evidence is represented.",
                "Family rows are generated examples and do not validate forecast skill or tradeability.",
                "Real source permissions, cohort selection, and qualified review remain pending.",
            ],
        },
        "method": {
            "summary": "Join each generated market quote to two generated forecasts issued before the decision time; keep families separate.",
            "benchmark": "Generated forecast-model probabilities compared with generated Yes midpoint and bid/ask context.",
            "analysis_version": "weather-synthetic-demo-v1",
            "evaluation_split": "Chronological, event-level 80/20 split within each family; synthetic outcomes only.",
        },
        "findings": {
            "summary": "The fixture demonstrates the dashboard record and chart path; no weather-market finding is claimed.",
            "metrics": metrics,
        },
        "uncertainty": {
            "summary": "All quantities are produced from seeded simulated inputs.",
            "items": [
                "Randomized fixture outcomes and probabilities do not represent observed weather or market behavior.",
                "Small synthetic holdouts are included to exercise rendering only; calibration metrics are not empirical.",
            ],
        },
        "limitations": [
            "Synthetic fixture only; not a current market snapshot, source-coverage report, or validated study.",
            "No raw provider data was collected or inspected, and no external source-use permission is asserted.",
            "The dashboard preview does not imply an executable or profitable opportunity.",
        ],
        "evidence_status": "descriptive",
        "updated_at": "2026-12-10T00:00:00Z",
        "sources": [
            {
                "name": f"Generated {family} fixture",
                "uri": f"synthetic://weather/{family}",
                "role": "simulated quote, forecast, and event data",
                "usage_terms": "Generated for software demonstration; no external source rights are implied.",
            }
            for family in family_names
        ],
        "reproducibility": {
            "repository_uri": "https://github.com/repocarlos/xpt--project",
            "code_path": "weather/research/synthetic_demo.py",
            "code_commit": "recorded-by-build-system",
            "data_manifest_uri": f"synthetic://weather/manifest/seed-{seed}",
            "settlement_rules_uri": "synthetic://weather/fixture-settlement-rules",
        },
        "domain": {
            "kind": "weather",
            "market_probabilities": list(markets),
            "forecast_probabilities": list(forecasts),
            "calibration": [
                {
                    "metric": "brier_score" if "brier" in metric["name"] else "log_loss",
                    "value": metric["value"],
                    "sample_count": next(
                        family["calibration"]["event_count"]
                        for family in families
                        if metric["name"].startswith(family["family"])
                    ),
                    "split": "synthetic chronological event-level holdout",
                }
                for metric in metrics
            ],
        },
    }
    # `events_per_family` is recorded in coverage metadata for quick fixture review.
    record["data_coverage"]["coverage_summary"] += f" Fixture seed={seed}; events_per_family={events_per_family}."
    return record


def build_chart_rows(markets: Sequence[Mapping[str, Any]], forecasts: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Join market and forecast rows on the generated event/outcome identifiers."""
    market_by_outcome = {row["outcome"]: row for row in markets}
    rows = []
    for forecast in forecasts:
        market = market_by_outcome.get(forecast["outcome"])
        if market is None:
            raise ValueError(f"forecast has no matching quote/outcome: {forecast.get('outcome')}")
        event_id = str(market["market_id"])
        family = event_id.removeprefix("SYN-").rsplit("-", 1)[0]
        rows.append({
            "family": family,
            "event_id": event_id,
            "model": forecast["model"],
            "quote_time": market["quote_time"],
            "issued_at": forecast["issued_at"],
            "valid_time": forecast["valid_time"],
            "yes_bid": market["yes_bid"],
            "yes_ask": market["yes_ask"],
            "market_midpoint": market["midpoint"],
            "forecast_probability": forecast["probability"],
            "evidence_class": "model_estimate",
            "claim_status": "synthetic",
            "fixture_status": "synthetic",
        })
    return rows


def render_dashboard_preview(chart_rows: Sequence[Mapping[str, Any]], record: Mapping[str, Any]) -> str:
    """Render a self-contained SVG scatter preview with bid/ask quote ranges."""
    left, top, width, height = 78, 42, 520, 390
    right, bottom = left + width, top + height

    def x(value: float) -> float:
        return left + max(0.0, min(1.0, float(value))) * width

    def y(value: float) -> float:
        return bottom - max(0.0, min(1.0, float(value))) * height

    svg = [
        f'<svg viewBox="0 0 760 {bottom + 90}" role="img" aria-labelledby="chart-title chart-desc">',
        '<title id="chart-title">Synthetic market quote and forecast comparison</title>',
        '<desc id="chart-desc">Each generated forecast probability is plotted against its market Yes midpoint; horizontal bars show the generated bid to ask spread.</desc>',
    ]
    for tick in range(0, 11, 2):
        value = tick / 10
        px, py = x(value), y(value)
        svg.append(f'<line x1="{px:.1f}" y1="{top}" x2="{px:.1f}" y2="{bottom}" class="grid"/>')
        svg.append(f'<line x1="{left}" y1="{py:.1f}" x2="{right}" y2="{py:.1f}" class="grid"/>')
        svg.append(f'<text x="{px:.1f}" y="{bottom + 22}" text-anchor="middle">{tick * 10}%</text>')
        svg.append(f'<text x="{left - 12}" y="{py + 4:.1f}" text-anchor="end">{tick * 10}%</text>')
    svg.append(f'<line x1="{x(0)}" y1="{y(0)}" x2="{x(1)}" y2="{y(1)}" class="reference"/>')
    for row in chart_rows:
        px, py = x(row["market_midpoint"]), y(row["forecast_probability"])
        color = FAMILY_COLORS.get(str(row["family"]), "#64748b")
        svg.append(f'<line x1="{x(row["yes_bid"]):.1f}" y1="{py:.1f}" x2="{x(row["yes_ask"]):.1f}" y2="{py:.1f}" stroke="{color}" stroke-opacity=".52"/>')
        tooltip = escape(
            f"SYNTHETIC · {row['family']} · {row['event_id']} · {row['model']} · "
            f"bid {row['yes_bid']:.3f}, ask {row['yes_ask']:.3f}, midpoint {row['market_midpoint']:.3f}, "
            f"forecast {row['forecast_probability']:.3f}"
        )
        svg.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.5" fill="{color}"><title>{tooltip}</title></circle>')
    svg.extend([
        f'<text x="{left + width / 2}" y="{bottom + 54}" text-anchor="middle">Market Yes midpoint (bar = bid–ask)</text>',
        f'<text transform="translate(20 {top + height / 2}) rotate(-90)" text-anchor="middle">Forecast probability</text>',
        f'<text x="{left}" y="{bottom + 78}" class="legend">45° reference: equal probabilities</text>',
    ])
    legend_x = left + 240
    for index, family in enumerate(FAMILY_COLORS):
        svg.append(f'<circle cx="{legend_x + index * 132}" cy="{bottom + 73}" r="5" fill="{FAMILY_COLORS[family]}"/>')
        svg.append(f'<text x="{legend_x + 10 + index * 132}" y="{bottom + 77}" class="legend">{escape(family.replace("_", " "))}</text>')
    svg.append('</svg>')
    chart = "\n".join(svg)
    notice = escape(str(record["example_notice"]))
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weather dashboard preview — synthetic</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;margin:2rem auto;padding:0 1rem;max-width:900px;color:#172033;background:#f8fafc}}
.notice{{background:#fff4d6;border:2px solid #d97706;border-radius:8px;padding:1rem;font-weight:700;color:#713f12}}
main{{background:white;border:1px solid #cbd5e1;border-radius:10px;padding:1.25rem;margin-top:1rem;overflow-x:auto}}
svg{{max-width:100%;height:auto}} text{{font:12px system-ui,sans-serif;fill:#334155}} .grid{{stroke:#e2e8f0}} .reference{{stroke:#64748b;stroke-dasharray:6 5}} .legend{{font-size:11px}}
a{{color:#1d4ed8}} .meta{{color:#475569}}
</style></head><body>
<h1>Weather market and forecast comparison</h1>
<p class="notice">{notice}</p>
<main><h2>Generated quote context and time-aligned forecast probabilities</h2>
<p class="meta">{len(chart_rows)} synthetic event–model comparisons. Bars show generated Yes bid–ask ranges; dots show forecast probabilities. The diagonal is a visual reference, not a benchmark result.</p>
{chart}
<p class="meta">No source coverage, predictive skill, settlement validity, or tradeability is established by this preview.</p>
<p><a href="weather-dashboard-record.json">Shared study record</a> · <a href="weather-dashboard-chart.json">Chart data</a></p>
</main></body></html>'''
