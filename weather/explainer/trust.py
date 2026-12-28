"""Score every weather market against the outcome and against NOAA's forecast.

    python3 -m weather.explainer.trust --panel weather/data/panel.csv --out dashboard/app/weather-league.json

A *market* is one venue × variable × settlement station (for example Kalshi ·
daily high · Central Park), scored separately at each decision lead. For
contract i let p_i be the market's YES midpoint, f_i the NBM probability and
y_i in {0, 1} the result.

Measures
--------
* Brier score  BS = (1/N) Σ (p_i − y_i)²  and Murphy's decomposition
  BS = REL − RES + UNC over ten price bins.
* Expected calibration error  ECE = Σ_k (n_k/N) |p̄_k − ȳ_k|.
* Calibration slope b from  logit P(y=1) = a + b·logit p.  b < 1: prices too extreme.
* Skill vs NOAA  BSS = 1 − BS_market / BS_model  on rows that have both, with a
  95% interval from a bootstrap that resamples whole dates (all contracts on one
  date share the weather, so they are not independent).
* Encompassing test  logit P(y=1) = α + β₁·logit p + β₂·logit f  with standard
  errors clustered by date. β₂ > 0 means the free forecast still predicts the
  outcome after the price: the market **fails to use public information**.
  P-values are corrected across markets with Benjamini–Hochberg.
* Information value  Δℓ = (ℓ_both − ℓ_model only)/N, the log-likelihood each
  price adds on top of NOAA (and the reverse).
* Paper rule after fees: buy YES when f − (ask + fee) > 5 pts, buy NO when
  (1 − f) − (no ask + fee) > 5 pts; average P&L per contract with a date
  bootstrap interval. Kalshi's general taker fee; no size or slippage modeled.
* Event errors for correlation: for temperature ladders the market-implied mean
  minus the settled value (°F); for yes/no rain, p − y.

The trust score is a transparent summary of four components, each in [0, 1]:
calibration (1 − ECE/0.10), skill (0.5 + BSS, unknown = 0.5), liquidity
(1 − median spread/10¢) and evidence (events/200), weighted 35/35/15/15.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Optional

from .compare import kalshi_taker_fee
from .ladder import bin_from_kalshi
from .registry import COORDINATES, STATIONS, VARIABLES

EPS = 0.01
BOOT = 400
PAPER_MARGIN = 0.05


# ------------------------------------------------------------------ small linear algebra

def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[pivot] = m[pivot], m[col]
        if abs(m[col][col]) < 1e-12:
            raise ZeroDivisionError("singular")
        for r in range(n):
            if r != col:
                factor = m[r][col] / m[col][col]
                for c in range(col, n + 1):
                    m[r][c] -= factor * m[col][c]
    return [m[i][n] / m[i][i] for i in range(n)]


def _inverse(a: list[list[float]]) -> list[list[float]]:
    n = len(a)
    cols = [_solve(a, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def logit(p: float) -> float:
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


def logistic_fit(x: list[list[float]], y: list[int], clusters: list[str], ridge: float = 1e-4) -> Optional[dict]:
    """IRLS logistic regression with a tiny ridge and cluster-robust (by date) covariance."""
    n, k = len(y), len(x[0])
    if n < 4 * k + 10:
        return None
    beta = [0.0] * k
    for _ in range(50):
        mu = [sigmoid(sum(b * v for b, v in zip(beta, row))) for row in x]
        w = [max(m * (1 - m), 1e-9) for m in mu]
        hess = [[sum(w[i] * x[i][a] * x[i][c] for i in range(n)) + (ridge if a == c else 0) for c in range(k)] for a in range(k)]
        grad = [sum((y[i] - mu[i]) * x[i][a] for i in range(n)) - ridge * beta[a] for a in range(k)]
        try:
            step = _solve(hess, grad)
        except ZeroDivisionError:
            return None
        beta = [b + s for b, s in zip(beta, step)]
        if max(abs(s) for s in step) < 1e-8:
            break
    mu = [sigmoid(sum(b * v for b, v in zip(beta, row))) for row in x]
    w = [max(m * (1 - m), 1e-9) for m in mu]
    bread = _inverse([[sum(w[i] * x[i][a] * x[i][c] for i in range(n)) + (ridge if a == c else 0) for c in range(k)] for a in range(k)])
    scores: dict[str, list[float]] = defaultdict(lambda: [0.0] * k)
    for i in range(n):
        s = scores[clusters[i]]
        for a in range(k):
            s[a] += x[i][a] * (y[i] - mu[i])
    g = len(scores)
    meat = [[sum(s[a] * s[c] for s in scores.values()) for c in range(k)] for a in range(k)]
    corr = g / (g - 1) if g > 1 else 1.0
    cov = [[corr * sum(bread[a][i] * meat[i][j] * bread[j][c] for i in range(k) for j in range(k)) for c in range(k)] for a in range(k)]
    loglik = sum(math.log(max(m, 1e-12)) if yi else math.log(max(1 - m, 1e-12)) for m, yi in zip(mu, y))
    return {"beta": beta, "se": [math.sqrt(max(cov[a][a], 0)) for a in range(k)], "loglik": loglik, "clusters": g}


def normal_p_two_sided(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2))


def benjamini_hochberg(pvalues: list[Optional[float]], q: float = 0.10) -> list[bool]:
    indexed = sorted((p, i) for i, p in enumerate(pvalues) if p is not None)
    m = len(indexed)
    cutoff = 0
    for rank, (p, _) in enumerate(indexed, 1):
        if p <= q * rank / m:
            cutoff = rank
    flagged = {i for rank, (_, i) in enumerate(indexed, 1) if rank <= cutoff}
    return [i in flagged for i in range(len(pvalues))]


# ------------------------------------------------------------------ loading

def _f(value) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def load_observations(panel_csv: Path) -> list[dict]:
    out = []
    with panel_csv.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            bid, ask = _f(row.get("yes_bid")), _f(row.get("yes_ask"))
            result = (row.get("result") or "").lower()
            if bid is None or ask is None or ask < bid or result not in {"yes", "no"} or not row.get("station"):
                continue
            if ask <= 0 or bid >= 1:
                continue
            out.append({
                "key": f"{row.get('venue', 'kalshi')}:{row['variable']}:{row['station']}",
                "venue": row.get("venue", "kalshi"), "variable": row["variable"], "station": row["station"],
                "lead": row["lead"], "date": row["event_date"], "event": row["event_ticker"], "ticker": row["ticker"],
                "strike_type": row.get("strike_type"), "floor": _f(row.get("floor_strike")), "cap": _f(row.get("cap_strike")),
                "bid": bid, "ask": ask, "p": (bid + ask) / 2, "spread": ask - bid, "y": 1 if result == "yes" else 0,
                "f": _f(row.get("model_prob")), "f_low": _f(row.get("model_low")), "f_high": _f(row.get("model_high")),
                "volume": _f(row.get("volume")), "settled": _f(row.get("settled_value")),
            })
    return out


# ------------------------------------------------------------------ per-market scoring

def reliability(obs: list[dict], field: str = "p", bins: int = 10) -> tuple[list[dict], float, float, float, float]:
    groups: dict[int, list[dict]] = defaultdict(list)
    for o in obs:
        groups[min(bins - 1, int(o[field] * bins))].append(o)
    n = len(obs)
    ybar = sum(o["y"] for o in obs) / n
    table, rel, res, ece = [], 0.0, 0.0, 0.0
    for k in sorted(groups):
        members = groups[k]
        pk = sum(o[field] for o in members) / len(members)
        yk = sum(o["y"] for o in members) / len(members)
        lo, hi = _wilson(sum(o["y"] for o in members), len(members))
        table.append({"bin": k, "mean_price": pk, "frequency": yk, "n": len(members), "ci_low": lo, "ci_high": hi})
        rel += len(members) * (pk - yk) ** 2
        res += len(members) * (yk - ybar) ** 2
        ece += len(members) * abs(pk - yk)
    return table, rel / n, res / n, ybar * (1 - ybar), ece / n


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def _date_bootstrap(per_date: dict[str, tuple], stat, reps: int = BOOT, seed: int = 7) -> tuple[Optional[float], Optional[float]]:
    dates = sorted(per_date)
    if len(dates) < 10:
        return None, None
    rng = random.Random(seed)
    values = []
    for _ in range(reps):
        sample = [per_date[rng.choice(dates)] for _ in dates]
        value = stat(sample)
        if value is not None:
            values.append(value)
    if len(values) < reps * 0.8:
        return None, None
    values.sort()
    return values[int(0.025 * len(values))], values[int(0.975 * len(values)) - 1]


def paper_trades(obs: list[dict]) -> list[tuple[str, float]]:
    trades = []
    for o in obs:
        if o["f"] is None:
            continue
        yes_cost = o["ask"] + kalshi_taker_fee(o["ask"])
        no_ask = 1 - o["bid"]
        no_cost = no_ask + kalshi_taker_fee(no_ask)
        if o["f"] - yes_cost > PAPER_MARGIN:
            trades.append((o["date"], o["y"] - yes_cost))
        elif (1 - o["f"]) - no_cost > PAPER_MARGIN:
            trades.append((o["date"], (1 - o["y"]) - no_cost))
    return trades


def score_market(obs: list[dict]) -> dict:
    n = len(obs)
    dates = sorted({o["date"] for o in obs})
    table, rel, res, unc, ece = reliability(obs)
    brier = sum((o["p"] - o["y"]) ** 2 for o in obs) / n
    out = {
        "n": n, "events": len({o["event"] for o in obs}), "dates": len(dates),
        "first_date": dates[0], "last_date": dates[-1],
        "base_rate": sum(o["y"] for o in obs) / n,
        "brier": brier, "reliability": rel, "resolution": res, "uncertainty": unc, "ece": ece,
        "log_score": -sum(math.log(max(o["p"], EPS)) if o["y"] else math.log(max(1 - o["p"], EPS)) for o in obs) / n,
        "median_spread": median(o["spread"] for o in obs),
        "median_volume": median([o["volume"] for o in obs if o["volume"] is not None] or [0]),
        "reliability_table": table,
    }
    clusters = [o["date"] for o in obs]
    cal = logistic_fit([[1.0, logit(o["p"])] for o in obs], [o["y"] for o in obs], clusters)
    if cal:
        out["calibration_slope"], out["calibration_slope_se"] = cal["beta"][1], cal["se"][1]

    paired = [o for o in obs if o["f"] is not None]
    out["n_model"] = len(paired)
    if len(paired) >= 40:
        bs_m = sum((o["p"] - o["y"]) ** 2 for o in paired) / len(paired)
        bs_f = sum((o["f"] - o["y"]) ** 2 for o in paired) / len(paired)
        out["brier_market_paired"], out["brier_model"] = bs_m, bs_f
        out["bss_vs_model"] = 1 - bs_m / bs_f if bs_f > 0 else None
        per_date: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
        for o in paired:
            per_date[o["date"]][0] += (o["p"] - o["y"]) ** 2
            per_date[o["date"]][1] += (o["f"] - o["y"]) ** 2
        def bss(sample):
            m = sum(s[0] for s in sample); f = sum(s[1] for s in sample)
            return 1 - m / f if f > 0 else None
        out["bss_ci"] = _date_bootstrap({d: tuple(v) for d, v in per_date.items()}, bss)
        out["model_table"] = reliability(paired, "f")[0]
        out["model_ece"] = reliability(paired, "f")[4]

        y = [o["y"] for o in paired]
        cl = [o["date"] for o in paired]
        full = logistic_fit([[1.0, logit(o["p"]), logit(o["f"])] for o in paired], y, cl)
        only_f = logistic_fit([[1.0, logit(o["f"])] for o in paired], y, cl)
        only_p = logistic_fit([[1.0, logit(o["p"])] for o in paired], y, cl)
        if full:
            b1, b2 = full["beta"][1], full["beta"][2]
            s1, s2 = full["se"][1], full["se"][2]
            out["encompassing"] = {"beta_market": b1, "se_market": s1, "beta_model": b2, "se_model": s2,
                                   "p_model": normal_p_two_sided(b2 / s2) if s2 > 0 else None, "clusters": full["clusters"]}
            if only_f:
                out["info_market_over_model"] = (full["loglik"] - only_f["loglik"]) / len(paired)
            if only_p:
                out["info_model_over_market"] = (full["loglik"] - only_p["loglik"]) / len(paired)

        trades = paper_trades(paired)
        out["paper_trades"] = len(trades)
        if trades:
            out["paper_pnl"] = sum(t[1] for t in trades) / len(trades)
            per: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
            for d, v in trades:
                per[d][0] += v; per[d][1] += 1
            out["paper_pnl_ci"] = _date_bootstrap({d: tuple(v) for d, v in per.items()},
                                                  lambda s: (sum(a for a, _ in s) / sum(b for _, b in s)) if sum(b for _, b in s) else None)
    return out


def trust_score(m: dict) -> dict:
    s_cal = max(0.0, min(1.0, 1 - m["ece"] / 0.10))
    s_skill = 0.5 if m.get("bss_vs_model") is None else max(0.0, min(1.0, 0.5 + m["bss_vs_model"]))
    s_liq = max(0.0, min(1.0, 1 - m["median_spread"] / 0.10))
    s_n = min(1.0, m["events"] / 200)
    total = 100 * (0.35 * s_cal + 0.35 * s_skill + 0.15 * s_liq + 0.15 * s_n)
    grade = "A" if total >= 80 else "B" if total >= 70 else "C" if total >= 60 else "D"
    return {"score": total, "grade": grade, "calibration": s_cal, "skill": s_skill, "liquidity": s_liq, "evidence": s_n}


MIN_DATES = 60
SKILL_TOLERANCE = 0.05
MATERIAL_GAP = 0.02


def verdict(m: dict) -> dict:
    """Plain verdict from statistical tests, in order of severity (first match wins).

    ``unsure``  fewer than MIN_DATES dates, or no NOAA comparison is possible
    ``avoid``   NOAA was better: the whole 95% skill interval is below zero, and the
                estimate is at least MATERIAL_GAP (2%) worse
    ``care``    a test found a fault (ignores NOAA, too extreme, wide spread), or the
                data cannot rule out being more than SKILL_TOLERANCE worse than NOAA
    ``trust``   none of the above

    Unlike the weighted trust score, a good spread or a long history cannot
    make up for being beaten by the free forecast.
    """
    reasons = []
    if m.get("fails_with_model"):
        reasons.append("misses_noaa")
    if m.get("overconfident"):
        reasons.append("too_extreme")
    if m.get("underconfident"):
        reasons.append("too_timid")
    if m["median_spread"] >= 0.05:
        reasons.append("wide_spread")
    low, high = m.get("bss_ci") or (None, None)
    if m["dates"] < MIN_DATES:
        return {"level": "unsure", "reasons": ["few_dates"] + reasons}
    if low is None or high is None:
        return {"level": "unsure", "reasons": ["no_noaa"] + reasons}
    if high < 0 and m["bss_vs_model"] <= -MATERIAL_GAP:
        return {"level": "avoid", "reasons": reasons}
    if low < -SKILL_TOLERANCE or high < 0:
        reasons.append("unproven")
    faults = [r for r in reasons if r != "too_timid"]
    return {"level": "care" if faults else "trust", "reasons": reasons}


# ------------------------------------------------------------------ event-level errors and correlation

def _bin_center(o: dict, width: float = 2.0) -> Optional[float]:
    b = bin_from_kalshi({"strike_type": o["strike_type"], "floor_strike": o["floor"], "cap_strike": o["cap"]})
    if b.low is None and b.high is not None:
        return b.high - width / 2 - 0.5
    if b.high is None and b.low is not None:
        return b.low + width / 2 + 0.5
    if b.low is not None and b.high is not None:
        return (b.low + b.high) / 2
    return None


def event_errors(obs: list[dict]) -> dict[str, dict[str, dict]]:
    """{key: {date: {"market_error", "model_error", "gap"}}} for one lead."""
    by_event: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for o in obs:
        by_event[(o["key"], o["event"])].append(o)
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for (key, _), members in by_event.items():
        variable = members[0]["variable"]
        date = members[0]["date"]
        if variable in {"high", "low"}:
            settled = next((m["settled"] for m in members if m["settled"] is not None), None)
            centers = [(_bin_center(m), m) for m in members]
            centers = [(c, m) for c, m in centers if c is not None]
            if settled is None or len(centers) < 3:
                continue
            total_p = sum(m["p"] for _, m in centers)
            mean_p = sum(c * m["p"] for c, m in centers) / total_p if total_p else None
            fs = [(c, m["f"]) for c, m in centers if m["f"] is not None]
            total_f = sum(f for _, f in fs)
            mean_f = sum(c * f for c, f in fs) / total_f if len(fs) == len(centers) and total_f > 0 else None
            if mean_p is None:
                continue
            out[key][date] = {"market_error": mean_p - settled,
                              "model_error": None if mean_f is None else mean_f - settled,
                              "gap": None if mean_f is None else mean_p - mean_f}
        elif len(members) == 1 or variable == "rain_day":
            m = members[0]
            out[key][date] = {"market_error": m["p"] - m["y"],
                              "model_error": None if m["f"] is None else m["f"] - m["y"],
                              "gap": None if m["f"] is None else m["p"] - m["f"]}
    return out


def _pearson(xs: list[float], ys: list[float]) -> Optional[float]:
    n = len(xs)
    if n < 20:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    sxx = sum((a - mx) ** 2 for a in xs)
    syy = sum((b - my) ** 2 for b in ys)
    return sxy / math.sqrt(sxx * syy) if sxx > 0 and syy > 0 else None


def correlation_matrix(errors: dict[str, dict[str, dict]], field: str) -> dict:
    keys = sorted(k for k, v in errors.items() if sum(1 for e in v.values() if e[field] is not None) >= 20)
    matrix, pairs = [], []
    for a in keys:
        row = []
        for b in keys:
            shared = [d for d in errors[a] if d in errors[b] and errors[a][d][field] is not None and errors[b][d][field] is not None]
            r = 1.0 if a == b else _pearson([errors[a][d][field] for d in shared], [errors[b][d][field] for d in shared])
            row.append(None if r is None else round(r, 3))
            if a < b and r is not None:
                pairs.append({"a": a, "b": b, "r": r, "n": len(shared)})
        matrix.append(row)
    pairs.sort(key=lambda p: -abs(p["r"]))
    return {"keys": keys, "matrix": matrix, "top_pairs": pairs[:80]}


# ------------------------------------------------------------------ league

def _label(key: str) -> dict:
    venue, variable, station = key.split(":")
    city = STATIONS.get(station, (station, ""))[0]
    return {"venue": venue, "variable": variable, "variable_label": VARIABLES.get(variable, variable),
            "station": station, "city": city, "lonlat": COORDINATES.get(station)}


def league(obs: list[dict], data_status: str, notice: str, primary_lead: str = "day_before_noon") -> dict:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for o in obs:
        groups[(o["key"], o["lead"])].append(o)
    rows = []
    for (key, lead), members in sorted(groups.items()):
        if len({m["event"] for m in members}) < 15:
            continue
        scored = score_market(members)
        rows.append({"key": key, "lead": lead, **_label(key), **scored, "trust": trust_score(scored)})
    flags = benjamini_hochberg([r.get("encompassing", {}).get("p_model") for r in rows])
    slopes = [(r.get("calibration_slope"), r.get("calibration_slope_se")) for r in rows]
    slope_flags = benjamini_hochberg([normal_p_two_sided((b - 1) / se) if b is not None and se else None for b, se in slopes])
    for r, flagged, slope_flagged in zip(rows, flags, slope_flags):
        enc = r.get("encompassing")
        r["fails_with_model"] = bool(flagged and enc and enc["beta_model"] > 0)
        r["overconfident"] = bool(slope_flagged and r["calibration_slope"] < 1)
        r["underconfident"] = bool(slope_flagged and r["calibration_slope"] > 1)
        r["verdict"] = verdict(r)

    leads = sorted({r["lead"] for r in rows})
    lead_for_corr = primary_lead if primary_lead in leads else (leads[0] if leads else primary_lead)
    errors = event_errors([o for o in obs if o["lead"] == lead_for_corr])
    correlations = {
        "lead": lead_for_corr,
        "market_error": correlation_matrix(errors, "market_error"),
        "gap": correlation_matrix(errors, "gap"),
    }
    cities = _city_summary(rows, lead_for_corr)
    return {
        "schema": "weather-league/1",
        "generated_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "data_status": data_status, "data_notice": notice,
        "n_observations": len(obs), "n_events": len({o["event"] for o in obs}),
        "leads": leads, "primary_lead": lead_for_corr,
        "markets": rows, "correlations": correlations, "cities": cities,
        "findings": findings(rows, correlations, lead_for_corr),
        "method": {"paper_margin": PAPER_MARGIN, "bootstrap_reps": BOOT, "fdr_q": 0.10,
                   "trust_weights": {"calibration": 0.35, "skill": 0.35, "liquidity": 0.15, "evidence": 0.15}},
    }


def _city_summary(rows: list[dict], lead: str) -> list[dict]:
    by_city: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r["lead"] == lead:
            by_city[r["station"]].append(r)
    out = []
    for station, members in by_city.items():
        weights = [m["n"] for m in members]
        total = sum(weights)
        bss = [(m["bss_vs_model"], m["n"]) for m in members if m.get("bss_vs_model") is not None]
        out.append({
            "station": station, "city": STATIONS.get(station, (station, ""))[0],
            "markets": len(members), "events": sum(m["events"] for m in members),
            "trust": sum(m["trust"]["score"] * w for m, w in zip(members, weights)) / total,
            "bss_vs_model": (sum(b * w for b, w in bss) / sum(w for _, w in bss)) if bss else None,
            "info_market_over_model": _wavg(members, "info_market_over_model"),
            "median_volume": median(m["median_volume"] for m in members),
            "median_spread": median(m["median_spread"] for m in members),
        })
    return sorted(out, key=lambda c: -c["trust"])


def _wavg(members: list[dict], field: str) -> Optional[float]:
    pairs = [(m[field], m["n"]) for m in members if m.get(field) is not None]
    return sum(v * w for v, w in pairs) / sum(w for _, w in pairs) if pairs else None


def findings(rows: list[dict], correlations: dict, lead: str) -> list[str]:
    primary = [r for r in rows if r["lead"] == lead]
    if not primary:
        return ["Not enough resolved events to rank markets yet."]
    lines = []
    ranked = sorted(primary, key=lambda r: -r["trust"]["score"])
    best, worst = ranked[0], ranked[-1]
    lines.append(f"Most trustworthy: {best['city']} · {best['variable_label'].lower()} (score {best['trust']['score']:.0f}); "
                 f"least: {worst['city']} · {worst['variable_label'].lower()} (score {worst['trust']['score']:.0f}).")
    failing = [r for r in primary if r["fails_with_model"]]
    if failing:
        lines.append("Markets that leave NOAA's free forecast on the table (encompassing test, 10% false-discovery rate): "
                     + "; ".join(f"{r['city']} · {r['variable_label'].lower()}" for r in failing) + ".")
    else:
        lines.append("No market significantly ignores NOAA's forecast after correcting for multiple testing.")
    beats = [r for r in primary if r.get("bss_ci") and r["bss_ci"][0] is not None and r["bss_ci"][0] > 0]
    loses = [r for r in primary if r.get("bss_ci") and r["bss_ci"][1] is not None and r["bss_ci"][1] < 0]
    if beats:
        lines.append("Beat NOAA with 95% confidence: " + "; ".join(f"{r['city']} · {r['variable_label'].lower()}" for r in beats) + ".")
    if loses:
        lines.append("Worse than NOAA with 95% confidence: " + "; ".join(f"{r['city']} · {r['variable_label'].lower()}" for r in loses) + ".")
    over = [r for r in primary if r["overconfident"]]
    if over:
        lines.append("Prices too extreme (calibration slope below 1): " + "; ".join(f"{r['city']} · {r['variable_label'].lower()}" for r in over) + ".")
    profitable = [r for r in primary if r.get("paper_pnl_ci") and r["paper_pnl_ci"][0] is not None and r["paper_pnl_ci"][0] > 0]
    if profitable:
        lines.append("Paper rule profitable after fees with 95% confidence: "
                     + "; ".join(f"{r['city']} · {r['variable_label'].lower()} ({100 * r['paper_pnl']:.1f}¢/contract, {r['paper_trades']} trades)" for r in profitable)
                     + ". Check volume before believing it scales.")
    for field, text in (("gap", "Traders lean the same way against NOAA in"), ("market_error", "Misses most correlated between")):
        top = correlations[field]["top_pairs"][:1]
        if top and abs(top[0]["r"]) >= 0.2:
            p = top[0]
            a, b = _label(p["a"]), _label(p["b"])
            lines.append(f"{text} {a['city']} ({a['variable_label'].lower()}) and {b['city']} ({b['variable_label'].lower()}): "
                         f"ρ = {p['r']:.2f} over {p['n']} shared dates.")
    return lines


def rounded(value, digits: int = 5):
    """Round every float so the dashboard file stays small."""
    if isinstance(value, float):
        return round(value, digits)
    if isinstance(value, dict):
        return {k: rounded(v, digits) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(v, digits) for v in value]
    return value


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--panel", type=Path, default=Path("weather/data/panel.csv"))
    parser.add_argument("--out", type=Path, default=Path("dashboard/app/weather-league.json"))
    parser.add_argument("--status", default="real_internal")
    parser.add_argument("--notice", default="Resolved Kalshi history and NOAA NBM guidance collected locally. Venue data is for internal "
                                             "educational review until source-use permission is recorded (GRO-73): do not publish.")
    args = parser.parse_args(argv)
    obs = load_observations(args.panel)
    result = league(obs, args.status, args.notice)
    args.out.write_text(json.dumps(rounded(result), separators=(",", ":")), encoding="utf-8")
    print("\n".join(result["findings"]))
    print(f"{len(result['markets'])} market×lead rows -> {args.out}")


if __name__ == "__main__":
    main()
