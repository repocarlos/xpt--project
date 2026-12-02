# Daily SPY options study feasibility

**Reviewed:** 2026-12-02  
**Study scope:** rolling one-day Polymarket SPY terminal-close threshold prices, with a potential same-day listed SPY options benchmark. This is a feasibility result, not a legal opinion, forecast validation, or trading recommendation.

## Route selected

Use daily Polymarket contracts that resolve YES when the Pyth SPY/USD final regular-session one-minute close is strictly above K. Equality resolves No. For a full session, the planned snapshot is 3:45 p.m. ET; for the 2026-11-27 early close it is 12:45 p.m. ET. Monthly “SPY hit” contracts settle on whether an intramonth high or low touches a level. Those path-dependent payoffs are excluded from the vanilla terminal-threshold pipeline.

The output, if supported, is a sequence of one-day slices across expiry dates, not a conventional multi-tenor surface at one timestamp.

## Findings

### PM history

The local Aug–Nov 2026 collection covers 84 sessions, 11 strikes per session (924 contracts), and 13,620 price-history points in the queried windows. All 924 scheduled snapshots were usable under the 900-second freshness rule; the selected point age was median 44.5 seconds and maximum 53 seconds. Contract checks found Pyth reference, terminal close, strict `close > K`, equality No, and documented fallback/no-trade rules on all 924 contracts.

The price curves are noisy: only 1 of 84 strike curves is nonincreasing, and 296 of 840 adjacent strike steps (35.24%) increase in YES price as strike rises. Polymarket's historical CLOB route gives sampled price points, not historical bid/ask, depth or size. Reported cumulative volume is an aggregate diagnostic, not quote-time liquidity. The PM sample can support descriptive price-only curves, but not an executable spread/depth test.

The collection manifest records the user's educational-dashboard-use statement as a representation, not an independent legal determination. Do not treat it as a Cboe license.

### Same-day SPY options source

Cboe Option EOD Summary documents 15:45 ET NBBO bid/ask and sizes for U.S. stock, ETF and index options; optional IV/Greeks; and underlying bid/ask for ETFs. Cboe's FAQ says the 15:45-labelled quote fields are taken at 12:45 p.m. ET on half trading days. Option Quotes is a fallback offering 1-minute/custom interval NBBO and sizes. These fields are technically well matched to the planned snapshot.

A public Cboe sample from 2023-08-25 contained 7,630 SPY option rows, 29 expiries and 316 same-day-expiry rows with nonzero 15:45 bid/ask. This is evidence that the sample format can represent same-day SPY quotes; it does not establish any selected 2026 date/strike row or its quality. The public EOD product page says history begins Jan 2012; the FAQ says Jan 2010. Both dates predate the study, but the discrepancy should be resolved on an order.

The academic discount page lists a 50% discount with a $500 minimum for eligible products, with an application and qualified academic-use requirements. Eligibility and the configured price for this study were not established. The DataShop historical license makes redistribution/display rights conditional on the specific product/order offering and the subscriber selecting that option; raw-data transfer remains restricted, and supplier/order-specific terms still apply. No order was submitted or data purchased/downloaded.

### Payoff and model match

SPY options are same-underlying listed ETF contracts, but are American-style and physically settled. Cboe's vendor IV uses a binomial tree with discrete dividend forecasts and its own underlying/rate inputs. PM-derived synthetic calls would use a European Black–Scholes-equivalent transformation of the PM price curve. These IVs cannot be directly differenced without a validated common-model treatment. Pyth's event close also needs reconciliation against the official SPY/option reference.

## Verdicts

| Route | Verdict | Reason |
|---|---|---|
| PM-only descriptive history | **Conditional technical go** | Complete/fresh sampled point coverage supports raw price curves; curves are noisy and no historical PM BBO/depth exists. Any fit/IV transformation is assumption-dependent. |
| Matched PM-vs-listed SPY IV | **No-go until external gates clear** | Exact 2026 chain coverage, configured price, raw storage and derived retail-display permissions are unconfirmed; common American/dividend-aware model treatment and Pyth-to-official close reconciliation are also required. |
| Tradable mispricing claim | **Not supported** | PM history lacks executable quotes/depth, no authorized options chain is available, and no cost/capacity/out-of-sample test has been run. |

## Reopening checklist

1. Obtain Cboe confirmation for exact SPY symbols, 2026 dates/expiries/strike coverage, 15:45/half-day fields, and configured price before ordering.
2. Confirm in writing the applicable rights for internal research, raw storage, derivation, team sharing and retail-facing display; confirm any OPRA/supplier requirements and academic eligibility separately.
3. Use an approved versioned storage destination under GRO-26 before persisting real records.
4. Reconcile Pyth and official SPY close references and define an American/dividend-aware method or label model-specific surfaces separately.
5. Only then build matched one-day slices; withhold unstable cells and avoid direct `ΔIV` until a common-model conversion is validated.
