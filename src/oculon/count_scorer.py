"""Dependency-free scorer for the hurdle negative-binomial count model.

Serves forecasts from the coefficients exported by count_model_nb.export_production
(stored in model_config.json -> count_model.datasets.<dataset>.coefficients), so the
API and the Hugging Face app do not need numpy or scipy. Features are rebuilt from
the event history exactly as count_model_nb.CountData does:

* valid months = calendar-complete months (month end <= as_of) that hold events,
  minus trailing months that are incomplete in the extract (total below
  `ratio` x median AND below the minimum of the `reference_months` before);
* lag1 = last valid month, lag3 = mean of the last 3 valid months, lag12 / lag36 =
  mean of valid months in the 12 / 36 months before the target (fallback: last
  12 / 36 valid months), same month last year if valid else lag12, all-history
  mean from the first valid month with >= 5 events;
* rate features log((c + 0.5) / E) with E = 1 (exposure "none"), city lags,
  sin/cos of the target month, no_territory flag.

Prediction (hurdle):  P(y>0) = sigmoid(z'g);  y|y>0 ~ zero-truncated NB2(mu, r),
log mu = z'b;  E[y] = P(y>0) mu / (1 - (r/(r+mu))^r).
"""
from __future__ import annotations

import calendar
import datetime as dt
import math
import statistics
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Tuple


def _mi(y: int, m: int) -> int:
    return y * 12 + m - 1


def _label(t: int) -> str:
    return f"{t // 12}-{t % 12 + 1:02d}"


def valid_months(month_totals: Dict[int, int], as_of: dt.date, ratio=0.5, ref=12) -> List[int]:
    """Calendar-complete months with events, minus trailing incomplete months."""
    complete = []
    for t in sorted(month_totals):
        y, m = t // 12, t % 12 + 1
        if dt.date(y, m, calendar.monthrange(y, m)[1]) <= as_of:
            complete.append(t)
    i = len(complete) - 1
    flagged = set()
    while i >= ref:
        window = [month_totals.get(x, 0) for x in complete[i - ref:i]]
        n = month_totals.get(complete[i], 0)
        if n < ratio * statistics.median(window) and n < min(window):
            flagged.add(complete[i]); i -= 1
        else:
            break
    return [t for t in complete if t not in flagged]


def _mean(rows: List[Dict[str, int]], units: List[str]) -> List[float]:
    k = len(rows)
    return [sum(r.get(u, 0) for r in rows) / k for u in units] if k else [0.0] * len(units)


def month_start(t: int) -> dt.date:
    return dt.date(t // 12, t % 12 + 1, 1)


def aggregate(history: Iterable[Tuple[dt.date, str]], before_t: int, before_date: Optional[dt.date] = None):
    """{month index: {unit: count}} and month totals for events in months < before_t (and < before_date)."""
    by_month: Dict[int, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for d, u in history:
        if _mi(d.year, d.month) >= before_t or (before_date is not None and d >= before_date):
            continue
        by_month[_mi(d.year, d.month)][u] += 1
    totals = {k: sum(v.values()) for k, v in by_month.items()}
    return by_month, totals


def origin_valid(totals: Dict[int, int], origin: int, data_as_of: Optional[dt.date] = None,
                 ratio=0.5, ref=12) -> Tuple[List[int], dt.date]:
    """Valid months as seen at a forecast origin (the first month not yet observed).

    The completeness date is the day before the origin, capped by the extraction date of
    the data (data_as_of) when given. It is never taken from the last event date: a month
    whose last event falls before its last day is still complete if the extract covers it.
    """
    as_of = month_start(origin) - dt.timedelta(days=1)
    if data_as_of is not None:
        as_of = min(as_of, data_as_of)
    return valid_months({k: v for k, v in totals.items() if k < origin}, as_of, ratio, ref), as_of


def coverage_start(totals: Dict[int, int], valid: List[int], ratio=0.2, ref_months=6) -> Optional[int]:
    """First month of the current coverage regime, as seen from the valid months given.

    Several source registers are near-empty before mid-2023 and then jump to their normal
    volume (missing persons: 385 records in May 2023, 2,966 in June). Walking back from the
    newest valid month, the regime starts after the latest month whose total is below
    `ratio` x the median of the last `ref_months` valid months. Used to keep training rows
    whose lag features straddle the jump out of the count model (count_model_nb.training)."""
    if not valid:
        return None
    ref = statistics.median(totals.get(x, 0) for x in valid[-ref_months:])
    for x in reversed(valid):
        if totals.get(x, 0) < ratio * ref:
            later = [v for v in valid if v > x]
            return later[0] if later else None
    return valid[0]


def feature_rows(by_month, totals, valid: List[int], t: int, units: List[str], no_territory: Iterable[str],
                 exposure: Optional[List[float]] = None) -> List[List[float]]:
    """Feature rows (FEATURES order) for target month index t from the given valid months."""
    h = valid
    if not h:
        raise ValueError("no valid (complete) month before the target month")
    tm = t % 12 + 1
    busy = [x for x in h if totals.get(x, 0) >= 5]
    start = busy[0] if busy else h[0]
    vset = set(h)
    row = lambda x: by_month.get(x, {})
    lag1 = _mean([row(h[-1])], units)
    lag3 = _mean([row(x) for x in h[-3:]], units)
    w12 = [x for x in h if x >= t - 12] or h[-12:]
    lag12 = _mean([row(x) for x in w12], units)
    slm = _mean([row(t - 12)], units) if (t - 12) in vset else lag12
    w36 = [x for x in h if x >= t - 36] or h[-36:]
    lag36 = _mean([row(x) for x in w36], units)
    wall = [x for x in h if x >= min(start, h[-1])]
    lag_all = _mean([row(x) for x in wall], units) if wall else lag36
    city1 = math.log1p(sum(lag1)); city12 = math.log1p(sum(lag12))
    s = math.sin(2 * math.pi * (tm - 1) / 12); c = math.cos(2 * math.pi * (tm - 1) / 12)
    nt = set(no_territory)
    E = exposure or [1.0] * len(units)
    X = []
    for i, u in enumerate(units):
        rates = [math.log((v[i] + 0.5) / E[i]) for v in (lag1, lag3, lag12, slm, lag36, lag_all)]
        X.append(rates + [city1, city12, s, c, 1.0 if u in nt else 0.0])
    return X


def features(history: Iterable[Tuple[dt.date, str]], target_month: str, units: List[str],
             no_territory: Iterable[str], as_of: Optional[dt.date] = None,
             ratio=0.5, ref=12, cutoff: Optional[dt.date] = None) -> Tuple[List[List[float]], dict]:
    """Feature rows for `target_month` from events before it (and before `cutoff`).

    as_of = extraction date of the data; completeness is judged at min(day before the
    target month, day before cutoff, as_of). Returns the rows and an info dict with the
    effective horizon (target month minus the last valid month)."""
    ty, tm = map(int, target_month.split("-"))
    t = _mi(ty, tm)
    by_month, totals = aggregate(history, t, cutoff)
    if not totals:
        raise ValueError("no history before the target month")
    origin = t if cutoff is None else min(t, _mi(cutoff.year, cutoff.month) + (0 if cutoff.day == 1 else 1))
    cap = as_of
    if cutoff is not None:
        cap = min(cap, cutoff - dt.timedelta(days=1)) if cap else cutoff - dt.timedelta(days=1)
    h, eff_as_of = origin_valid(totals, origin, cap, ratio, ref)
    X = feature_rows(by_month, totals, h, t, units, no_territory)
    info = {"last_valid_month": _label(h[-1]), "valid_months_used": len(h), "as_of": eff_as_of.isoformat(),
            "horizon": t - h[-1],
            "excluded_trailing_months": [_label(x) for x in sorted(totals) if x > h[-1] and
                                         dt.date(x // 12, x % 12 + 1, calendar.monthrange(x // 12, x % 12 + 1)[1]) <= eff_as_of]}
    return X, info


def _nb_logpmf(k: int, mu: float, r: float) -> float:
    return (math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1)
            + r * math.log(r / (r + mu)) + k * math.log(max(mu, 1e-300) / (r + mu)))


def _quantiles(pi: float, mu: float, r: float, qs=(0.10, 0.90)) -> List[int]:
    """Quantiles of the hurdle distribution by summing the pmf."""
    p0 = (r / (r + mu)) ** r
    out, cdf, k = [], 1 - pi, 0
    targets = list(qs)
    kmax = int(mu + 12 * math.sqrt(mu + mu * mu / r) + 20)
    while targets and k <= kmax:
        if k > 0:
            cdf += pi * math.exp(_nb_logpmf(k, mu, r)) / max(1 - p0, 1e-12)
        while targets and cdf >= targets[0] - 1e-12:
            out.append(k); targets.pop(0)
        k += 1
    out += [kmax] * len(targets)
    return out


def select_coefficients(model: dict, target_month: str, horizon: int):
    """(coefficient set, mode, horizon used, warnings).

    mode: 'backtest_checkpoint' (an out-of-sample fit made before the target month),
    'retrospective_in_sample' (the production coefficients were fitted on data that
    includes the target month or later), or 'forecast'."""
    warnings = []
    if "horizons" not in model:                                    # version-1 export: one set
        sets, cps = {"1": model}, {}
    else:
        sets, cps = model["horizons"], model.get("checkpoints", {})
    if horizon == 1 and target_month in cps:
        return cps[target_month], "backtest_checkpoint", 1, warnings
    hmax = max(int(k) for k in sets)
    use = min(max(horizon, 1), hmax)
    if horizon > hmax:
        warnings.append(f"forecast horizon {horizon} months exceeds the longest fitted horizon ({hmax}); "
                        f"using the {hmax}-month coefficients")
    coef = sets[str(use)]
    last_used = model.get("data_last_month") or (model.get("training_months") or [None])[-1]
    mode = "forecast"
    if last_used and target_month <= last_used:
        mode = "retrospective_in_sample"
        warnings.append(f"coefficients were fitted on data through {last_used}, which includes the target month "
                        "or later; this is an in-sample reconstruction, not a forecast")
    return coef, mode, use, warnings


def predict(history: Iterable[Tuple[dt.date, str]], target_month: str, model: dict,
            as_of: Optional[dt.date] = None, intervals: bool = True, cutoff: Optional[dt.date] = None) -> dict:
    """{'units': {u: {expected, p_any, lower80, median, upper80, share}}, 'total', 'info'}.

    as_of = extraction date of the data (defaults to model['data_as_of'] when the target
    month is after it, else the day before the target month)."""
    units = model["units"]
    rule = model.get("incomplete_rule", {})
    if as_of is None and model.get("data_as_of"):
        as_of = dt.date.fromisoformat(model["data_as_of"])
    X, info = features(history, target_month, units, model.get("no_territory_units", []), as_of,
                       rule.get("ratio", 0.5), rule.get("reference_months", 12), cutoff)
    coef, mode, h_used, warnings = select_coefficients(model, target_month, info["horizon"])
    info.update({"mode": mode, "coefficient_horizon": h_used})
    mean, sd, b, g, r = coef["feature_mean"], coef["feature_sd"], coef["beta"], coef.get("gamma"), float(coef["r"])
    res, tot = {}, 0.0
    for u, x in zip(units, X):
        z = [1.0] + [(xi - m) / s for xi, m, s in zip(x, mean, sd)]
        mu = math.exp(max(-30.0, min(30.0, sum(bi * zi for bi, zi in zip(b, z)))))
        if g:
            eta = max(-30.0, min(30.0, sum(gi * zi for gi, zi in zip(g, z))))
            pi = 1.0 / (1.0 + math.exp(-eta))
            p0 = (r / (r + mu)) ** r
            exp_y = pi * mu / max(1 - p0, 1e-12)
        else:
            pi = 1 - (r / (r + mu)) ** r
            exp_y = mu
        row = {"expected": exp_y, "p_any": pi, "mu": mu}
        if intervals:
            row["lower80"], row["median"], row["upper80"] = _quantiles(pi, mu, r, (0.10, 0.50, 0.90))
        res[u] = row
        tot += exp_y
    for u in res:
        res[u]["share"] = res[u]["expected"] / tot if tot > 0 else 1.0 / len(res)
    tm = coef.get("training_months") or model.get("training_months") or []
    if tm and target_month < tm[0]:
        info["outside_training_period"] = True
        warnings.append(f"target month is before the training period ({tm[0]}..{tm[-1]}); "
                        "coefficients are extrapolated to much sparser history")
    if warnings:
        info["warnings"] = warnings
        info["warning"] = " ".join(warnings)
    return {"units": res, "total": tot, "info": info}


def scores(history, target_month, model, as_of=None) -> Dict[str, float]:
    """Unit shares only (same contract as multigram_scorer.score_distribution)."""
    p = predict(history, target_month, model, as_of, intervals=False)
    return {u: v["share"] for u, v in p["units"].items()}
