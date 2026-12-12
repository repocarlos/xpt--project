# Prediction-market analytics dashboard: information architecture

**Status:** updated to the product lead's three-tab MVP direction on 2026-12-10.
**Audience:** retail investors who want to understand what prediction markets are pricing and how to interpret the evidence.

## Reader questions

1. What kind of market or sector am I looking at?
2. What does a market in this sector resolve on, and which source/rule determines the outcome?
3. What does the quoted price mean, and how fresh/liquid is that quote?
4. What independent evidence or model is being compared with the market?
5. How strong is the evidence, what is uncertain, and what does this study not establish?

## Landing page and navigation

```text
Landing page
├── Weather tab
├── Polymarket vs Kalshi tab
└── Options tab
```

The landing page gives a short explanation of the platform and direct navigation to the three independent studies. The tabs are research views, not an exhaustive catalog of markets or a ranking by a common performance score. Weather is a sector study; Polymarket vs Kalshi is a cross-venue comparison; Options is a selected SPY feasibility study.

## MVP navigation labels and study scope

| Navigation tab | First-release entry | Scope label shown in UI |
|---|---|---|
| **Weather** | Daily temperature-bucket markets and the weather probability comparison | “Pilot study: selected daily temperature markets, stations, and dates.” |
| **Polymarket vs Kalshi** | Conditional December 2026 Core CPI pair, rendered with synthetic quote fixtures | “Conditional pair · synthetic demonstration only.” This is a cross-cutting study, not a market sector. |
| **Options** | Exploratory SPY daily terminal-threshold smoothing diagnostics | “Exploratory diagnostic: one daily expiry slice at a time; not a matched listed-IV comparison.” |

The data sources and rights for all market tabs remain subject to approval. A navigation entry must not imply that a source is live or authorized when the study uses a frozen, synthetic, or unavailable dataset.

## Page content by level

### Landing page

- Describe the platform's purpose in plain language.
- Link directly to each of the three study tabs.
- Show each study's status and whether it is a frozen analysis, local educational example, or unavailable.
- Explain that the studies use different evidence and should not be combined into a common score.

### Study page

- State the research question, pilot universe, sample dates, source coverage, and method.
- Keep observed prices separate from model estimates and comparisons; label units and quote side/basis.
- Show study-specific charts and tables, uncertainty, data freshness, limitations, and evidence status.
- Link to the study's sources, settlement rules, code revision, and permitted underlying artifacts.
- Avoid one cross-study “edge” score: weather calibration, venue price gaps, and options-derived risk-neutral quantities measure different things.

### Optional contract example

Only include when it makes the study easier to understand. State venue, exact market/event identifier, outcome orientation, settlement rule and source, relevant timestamp/timezone, displayed price basis, and liquidity/freshness context. Show raw fields only when the relevant rights permit display.

## Product decisions and remaining scope

- **Market detail:** individual contract pages are not in the three-tab MVP; keep contract examples inside each study unless the catalog grows.
- **Options display:** use the exploratory daily SPY price curve, smoothing sensitivity, candidate IV diagnostics, and explicit data-quality limitations. Keep listed-IV context separate; do not show a direct IV gap without a matched benchmark.
- **Scope of price display:** the current options view is a frozen local historical analysis, not live quotes. The cross-venue tab uses synthetic fixtures only and explicitly separates price-gap arithmetic from evidence of an observed discrepancy or execution opportunity. Weather remains a placeholder until its reviewed handoff is integrated.

## Review

This is a product structure, not a claim that the research is validated. The dashboard has three study tabs; each must show its own scope, evidence level, provenance, and limitations.
