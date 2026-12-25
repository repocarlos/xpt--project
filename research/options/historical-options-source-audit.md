# Historical SPY options source audit

**Reviewed:** 2026-12-02  
**Purpose:** feasibility evidence for the rolling daily SPY terminal-threshold study. This is not a data-use legal determination or a trading recommendation.

## Decision

- **PM-only price-history study: conditional technical go.** The Aug–Nov 2026 daily SPY history has complete scheduled session/strike coverage and fresh selected price points. It can support descriptive, indicative price curves. It cannot support historical bid/ask, depth, executable size, or an executable gap claim.
- **Matched listed-IV comparison: no-go pending an order-specific Cboe quote and written use scope.** Cboe's listed SPY products and EOD snapshot fields are a technically plausible same-underlying source, including on same-day expiry dates. Public docs and a 2023 sample do not establish that the exact Aug–Nov 2026 rows are available, what the configured order costs, or that the requested use of raw quotes and derived analytics in a retail-facing dashboard is permitted.

The study remains a rolling series of one-day slices, not a same-snapshot multi-tenor volatility surface. The Polymarket monthly “SPY hit” contracts are path-dependent and excluded.

## PM history audit

The local collection manifest covers 2026-08-03 through 2026-11-30. It records 84 exchange sessions, 924 contracts (11 per session), and 13,620 historical CLOB price points in the queried windows. A quality-summary rerun on 2026-12-02 found:

| Check | Result |
|---|---:|
| Session/contract coverage | 84/84 sessions; 924/924 contracts |
| Selected PM price points | 924 usable; none missing or stale under the 900-second rule |
| Selected point age | median 44.5 sec; maximum 53 sec |
| Rule/source checks | 924/924 document Pyth, strict `close > K` (equality No), final regular-session minute, fallback and no-trade-day rule |
| Raw strike curves | 1/84 nonincreasing; 296 of 840 adjacent strike steps (35.24%) rise as K increases |
| Historical PM book fields | unavailable: no historical bid, ask, depth or size |
| Reported event volume | aggregate field only; median 26,442.98, not point-in-time liquidity |

The collection manifest records the basis as the user's statement of educational dashboard use, explicitly not an independent legal determination. Cumulative volume must not be converted into snapshot liquidity. The monotonic repair, if explored later, is a model choice and not an observed quote interval.

## Listed-option product fit

Cboe's [Option EOD Summary](https://datashop.cboe.com/option-eod-summary) is the best-described candidate for the planned observation time. The product page says it includes daily 15:45 ET and end-of-day NBBO bid/ask and size snapshots for U.S. listed stock, ETF and index options; optional 15:45 implied volatility and Greeks; and underlying bid/ask for ETFs. The field list includes expiration, strike, option type, bid/ask and sizes at 15:45, plus underlying bid/ask. It says historical data begins in January 2012. The [Cboe FAQ](https://datashop.cboe.com/faqs) says the 15:45-labelled fields on half-days are captured at 12:45 p.m. ET, which aligns with the PM snapshot calendar's 2026-11-27 early close.

Cboe's [Option Quotes](https://datashop.cboe.com/option-quote-intervals) product describes 1-minute/custom-N-minute NBBO snapshots with sizes and optional IV/Greeks, underlying bid/ask for ETFs, and history from January 2012. It is a fallback if the EOD product's exact timestamp or chain fields prove insufficient. The EOD page states January 2012 history, while Cboe's FAQ lists Option EOD Summary from January 2010; both cover the study window, but the discrepancy should be resolved on any order.

A Cboe public sample download (`UnderlyingOptionsEODCalcs_2023-08-25`) was inspected in memory only, then discarded. It contained 7,630 SPY rows, 29 expiries and 316 same-day-expiry rows; all 7,630 SPY sample rows had nonzero 15:45 bid and ask values. This confirms that the published sample schema can represent same-day SPY options. It does **not** confirm 2026 date/strike coverage or quote quality on our study snapshots. No sample row or Cboe study data is retained in this repository.

## Model and contract limitations

The PM contracts reference the Pyth SPY/USD final regular-session one-minute close and resolve YES only when the close is strictly greater than K. The Cboe chain would reference listed SPY ETF options. This is a closer underlying match than SPX, but Pyth and official ETF/option reference prices still need reconciliation.

SPY options are American-style and physically settled. Cboe's [FAQ](https://datashop.cboe.com/faqs) says its IV uses a binomial tree with discrete-dividend forecasts, calendar days/partial days, an NBBO-mid option price, and a generally mid-market or sometimes smoothed theoretical underlying; its input rate is not included in the product file. It can report zero IV for absent inputs or problematic/deep ITM/OTM near-expiry options. Therefore a vendor American-model IV must not be directly subtracted from a PM-derived European Black–Scholes-equivalent IV and called an apples-to-apples `ΔIV`. A future comparison needs a declared common model treatment, dividend/rate inputs and sensitivity; otherwise show the two model-specific measures separately and withhold the gap heatmap.

## Cost and rights gate

- Cboe's [Academic Discount page](https://datashop.cboe.com/academic-discount) currently lists Option EOD Summary and Option Quotes at 50% of standard price with a $500 minimum, subject to application/approval. Cboe's [historical-data policy](https://datashop.cboe.com/documents/DataShop_Policies_for_Historical_Data_Services.pdf) limits that program to qualified institutions/faculty/staff and bona fide academic or educational use, and bars commercial purposes such as financial-services-industry-funded research, trading, or portfolio management. A user-described educational dashboard does not itself establish qualification or the discount.
- The configured price for our precise dates/symbols/calculations was not obtained. No order was submitted or purchased.
- The [DataShop license agreement](https://datashop.cboe.com/documents/Cboe_LiveVol_DataShop_License_Agreement.pdf) states that historical-data redistribution applies only where the specific dataset/order offers that option and the subscriber selects it; it permits display redistribution of derived data under that option, but prohibits transferring the data itself. The agreement also preserves supplier restrictions and restricts some benchmark/indicator/strategy/product uses absent the specified written agreement. This makes the exact order configuration and written scope essential for raw-quote storage, model derivation, team sharing and dashboard display.
- The user's Polymarket educational-use representation is a separate source basis and does not clear Cboe's license.

Before acquisition, get written confirmation for (1) SPY and every selected 2026 date/expiry/strike range, (2) the needed 15:45/half-day quote fields and calculations, (3) configured price and any academic eligibility, (4) permitted internal research and storage, (5) permitted derived-IV calculation and retail-facing display, and (6) whether model-specific options use trigger additional terms. Do not purchase, persist or publish the Cboe chain until these gates are resolved.

## Sources

- [Option EOD Summary product page](https://datashop.cboe.com/option-eod-summary)
- [Option Quotes product page](https://datashop.cboe.com/option-quote-intervals)
- [Cboe FAQ](https://datashop.cboe.com/faqs)
- [DataShop contracts and data policies index](https://datashop.cboe.com/data-policies)
- [Academic Discount page](https://datashop.cboe.com/academic-discount)
- [Policies for Historical Data Services (PDF)](https://datashop.cboe.com/documents/DataShop_Policies_for_Historical_Data_Services.pdf)
- [DataShop License Agreement (PDF)](https://datashop.cboe.com/documents/Cboe_LiveVol_DataShop_License_Agreement.pdf)
- [Polymarket historical price endpoint documentation](https://docs.polymarket.com/api-reference/markets/get-prices-history)
