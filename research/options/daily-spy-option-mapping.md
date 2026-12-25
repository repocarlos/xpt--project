# Daily SPY close-above contract to listed-option mapping

**Reviewed:** 2026-12-02  
**Study use:** exploratory educational comparison; not an execution or investment signal.

## Prediction-market payoff

The sampled Polymarket daily event family is titled “S&P 500 (SPY) closes above $K on [date]?” The Gamma event data identifies the Pyth SPY/USD feed as the resolution source. Its contract rule states that YES pays on the Pyth close for the final one-minute candle of regular trading hours on the primary exchange when that close is strictly greater than K; equality resolves No. The rule also describes a last-valid-Pyth-price fallback and a 50/50 resolution if SPY does not trade during the regular session. Use the market's recorded rules for each date; do not infer settlement from the event title alone.

For a full session the PM event observes the final regular-session minute around 4:00 p.m. ET; for the 2026-11-27 early close the observation is relative to the 1:00 p.m. ET session close. The planned comparison snapshot is 15 minutes before the regular-session close (3:45 p.m. ET ordinarily; 12:45 p.m. ET on 2026-11-27). The historical CLOB series supplies YES price points, not a historic bid, ask, depth, or executable size.

## Listed SPY option candidate

Cboe's available-weeklies page, shown as current on 2026-11-16, lists SPY expirations on Monday, Tuesday, Wednesday, Thursday, and Friday. Cboe's product comparison identifies SPY ETF options as PM-settled and American-style, with physical ETF-share delivery. Cboe's weekly-option dates support a same-calendar-day expiry *candidate* for each qualifying trading day in the PM sample. This establishes product-level expiry capability, not that a complete historical SPY chain or usable quote existed for every sampled date/strike; that remains GRO-45's vendor-coverage gate.

## Mapping rules and non-equivalence

| Dimension | PM contract | Listed SPY option input needed | Comparison rule |
|---|---|---|---|
| Underlying | SPY ETF reference, Pyth SPY/USD | SPY ETF option series | Same ticker avoids the SPY/SPX index-vs-ETF basis, but Pyth and official exchange/OCC references must still be compared. |
| Payoff | $1 YES for terminal close strictly above K; equality is No | SPY calls and puts across strikes, with exact expiry | Match K and terminal date. A standard call spread approximates a digital only under European-style terminal-payoff assumptions; SPY options are American. |
| Expiry | Event-date regular-session close | SPY weekly option expiry on that date, where listed | Verify actual contract symbol, expiry, and quoted chain for each date. Do not infer exact chain coverage from a weekly listing table. |
| Timestamp | PM history point targeted 15 minutes before session close | Same-time option NBBO/IV and SPY reference price, if licensed data provides it | Align timestamps in America/New_York and retain actual quote age. On 2026-11-27 use 12:45 p.m. ET for the pre-close target. |
| Settlement/reference | Pyth final one-minute close with rule-defined fallback | American exercise, physical share delivery; OCC uses closing references for expiry/exercise processing | Treat Pyth-vs-official SPY close and any exercise/assignment basis as unresolved until matched records confirm it. |
| Distribution method | PM binary price convention | Full American SPY option surface plus forward, rates and discrete dividends | Do not apply the European call-price strike derivative directly to American SPY calls. Require an American exercise/dividend-aware model and disclose model sensitivity. |

Both instruments relate to a terminal SPY threshold at the same calendar expiry, so this is a stronger underlying match than SPX EOM/SPXW. They are not automatically economically identical: exercise style, physical delivery, dividend/assignment effects, close reference and quote timing still matter. Option-implied quantities are risk-neutral and PM prices may contain other premia; a difference is not itself a mispricing.

## Data required before the listed comparison

1. Authorized historical SPY option-chain snapshots for each PM snapshot date, including same-date expiration, calls/puts across a sufficiently wide strike range, NBBO bid/ask and sizes, quote timestamps, and IV/Greeks if available.
2. SPY spot/forward or enough inputs to estimate it consistently, rates, discrete dividends, early-close/session calendar, contract multiplier and exercise/settlement attributes.
3. Vendor confirmation of date/strike coverage, snapshot-time availability (including early closes), cost, storage, derivation and dashboard-display rights. No Cboe data has been purchased or downloaded.
4. A documented American-option method, with sensitivity for dividends and exercise/assignment. If this method or the reference-price mapping is unsupported, show the PM curve alone and mark the listed comparison unavailable.

## Public references

* [Cboe Available Weeklys](https://www.cboe.com/available_weeklys/) — SPY weekday expirations; page states its available-weeklys schedule date.
* [Cboe comparison of S&P 500 option products](https://www.cboe.com/tradable_products/sp_500/spx_weekly_options/specifications) — SPY is the ETF leg, PM-settled, American-style and physically delivered, contrasted with European cash-settled index options.
* [OIC Options Exercise FAQ](https://www.optionseducation.org/referencelibrary/faq/options-exercise) — standardized equity/ETF options have American-style exercise.
* [Cboe extended-hours FAQ](https://www.cboe.com/document/tech-spec/document/technical-specifications/equity-options-extended-trading-hours-faq) — expiring ETF options may trade in the Curb session through 4:15 p.m. ET while closing/settlement determinations use 4:00 p.m. ET references; early-close hours differ.
* [Sample Polymarket SPY daily close-above event](https://polymarket.com/event/spy-closes-above-on-august-3-2026) — example event/contract rules (verify the rule attached to each actual date).
* [Polymarket market-data documentation](https://docs.polymarket.com/api-reference/markets/get-prices-history) — price-history endpoint; its points are not historical order-book depth.

## Decision

**Mapping feasibility: conditional go for a same-day SPY comparison; empirical options comparison remains gated.** The product calendar supports daily SPY expiries and the PM event is a terminal close-above digital. GRO-45 must still verify a licensed historical chain and exact timestamps; the model must handle American exercise/dividends and the Pyth-vs-official close basis. Do not label any resulting PM/listed IV difference an executable mispricing without a separate cost and validation study.
