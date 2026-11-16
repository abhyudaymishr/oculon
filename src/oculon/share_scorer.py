"""Dependency-free scorer for the city-total x exp_decay share model (v3 paper, Section VIII.B).

Serves the production ranker and count model chosen by reports/candidates
(src/delhi_hotspots/candidate_models.py) from parameters exported by
src/delhi_hotspots/export_share_model.py into model_config.json -> share_model.
No numpy or scipy, so the API and the Hugging Face app can run it.

Arithmetic mirrors src/delhi_hotspots/total_share_model.py exactly:

shares (exp_decay)
    D_u = sum over valid months v of 0.5 ** ((o - 1 - v) / H) * c_vu     (o = forecast origin)
    rec = (1 - gamma) D / sum D + gamma * all-history share
    sh  = (1 - beta) rec + beta * same-calendar-month share  (if any same month is valid)
    p_u = (sh_u T + 0.5) / (T + 0.5 U),  T = max(sum D, 1)
heat-season proxy (P6; unidentified bodies only, months in `heat_months`)
    p <- (1 - lambda) p + lambda * uniform over units with any history, renormalised
    (a climatological stand-in for temperature: the target month's heat is unknown at the
    origin; `heat_adjustment` is the hook for a real heat/temperature outlook later)
city total
    auto choice among last, mean3, median3, mean6, ses, seasonal_mean3 by mean |log error|
    on up to 12 back-test targets known at the origin; sigma = RMS log error of the auto
    forecast on those targets (floor 0.03, default 0.30 with < 2 back-tests).
    total_source 'hurdle' (unidentified bodies): the point total is the hurdle NB's sum of
    unit means (count_scorer.predict), sigma still from the auto back-tests.
count predictive per unit
    N ~ LogNormal(log N_hat, sigma) on 64 quantile points;
    y_u | N ~ BetaBinomial(N, kappa p_u, kappa (1 - p_u));  mixture over N.
"""
from __future__ import annotations

import calendar
import datetime as dt
import math
import statistics
from statistics import NormalDist
from typing import Dict, Iterable, List, Optional, Tuple

try:
    from . import count_scorer as CS
except ImportError:          # flat layout (hf_space/src or src/delhi_hotspots)
    import count_scorer as CS

TOTAL_METHODS = ("last", "mean3", "median3", "mean6", "ses", "seasonal_mean3")
BACKTESTS = 12
Q = 64
SIGMA_FLOOR, SIGMA_DEFAULT = 0.03, 0.30
MAX_HORIZON = 12        # serving refuses targets further than this from the last complete month
SIGMA_CAP = 1.5         # serving guard: back-tests reaching into the pre-2023 coverage regime can give sigma >> 1
EPS = 1e-15
_Z = [NormalDist().inv_cdf((i + 0.5) / Q) for i in range(Q)]


def _label(t: int) -> str:
    return f"{t // 12}-{t % 12 + 1:02d}"


def _mi_label(m: str) -> int:
    y, mo = map(int, m.split("-"))
    return y * 12 + mo - 1


# ----------------------------------------------------------------------------- shares
def decay_parts(by_month, valid: List[int], origin: int, t: int, units: List[str], H):
    idx = {u: i for i, u in enumerate(units)}
    U = len(units)
    D, seas, allc = [0.0] * U, [0.0] * U, [0.0] * U
    for v in valid:
        w = 1.0 if H is None else 0.5 ** (float(origin - 1 - v) / H)
        same = v % 12 == t % 12
        for u, c in by_month.get(v, {}).items():
            i = idx.get(u)
            if i is None:
                continue
            D[i] += w * c
            allc[i] += c
            if same:
                seas[i] += c
    return D, seas, allc


def decay_shares(parts, beta: float, gamma: float) -> List[float]:
    D, seas, allc = parts
    U = len(D)
    dsum, asum, ssum = sum(D), sum(allc), sum(seas)
    rec = [(1 - gamma) * d / max(dsum, EPS) + gamma * a / max(asum, EPS) for d, a in zip(D, allc)]
    sh = rec if ssum <= 0 else [(1 - beta) * r + beta * s / ssum for r, s in zip(rec, seas)]
    T = max(dsum, 1.0)
    return [(s * T + 0.5) / (T + 0.5 * U) for s in sh]


def heat_adjustment(p: List[float], allc: List[float], lam: float) -> List[float]:
    """Flatten shares toward a uniform spread over units with history (heat-season proxy)."""
    if lam <= 0:
        return p
    pr = [(1.0 if a > 0 else 0.0) + 1e-6 for a in allc]
    s = sum(pr)
    q = [(1 - lam) * x + lam * y / s for x, y in zip(p, pr)]
    z = sum(q)
    return [x / z for x in q]


# ----------------------------------------------------------------------------- totals
class Totals:
    """Pure-Python copy of total_share_model.Totals (absolute month indices)."""

    def __init__(self, totals: Dict[int, int], data_as_of: Optional[dt.date], ratio=0.5, ref=12):
        self.totals, self.as_of, self.ratio, self.ref = totals, data_as_of, ratio, ref
        self._v, self._f = {}, {}

    def tot(self, s: int) -> float:
        return float(self.totals.get(s, 0))

    def valid_at(self, origin: int) -> List[int]:
        if origin not in self._v:
            self._v[origin] = CS.origin_valid(self.totals, origin, self.as_of, self.ratio, self.ref)[0]
        return self._v[origin]

    def regime_start(self, origin: int):
        return CS.coverage_start(self.totals, self.valid_at(origin))

    def forecasts(self, t: int, h: int):
        key = (t, h)
        if key in self._f:
            return self._f[key]
        o = t - h + 1
        valid = self.valid_at(o)
        if len(valid) < 3:
            self._f[key] = None
            return None
        vals = [self.tot(v) for v in valid]
        reg = self.regime_start(o)
        f = {"last": vals[-1], "mean3": sum(vals[-3:]) / len(vals[-3:]), "median3": statistics.median(vals[-3:]),
             "mean6": sum(vals[-6:]) / len(vals[-6:])}
        inreg = [v for v in valid if reg is None or v >= reg]
        lv = math.log(max(self.tot(inreg[0]), 1.0))
        for v in inreg[1:]:
            lv = 0.5 * math.log(max(self.tot(v), 1.0)) + 0.5 * lv
        f["ses"] = math.exp(lv)
        vset = set(valid)
        ratios = []
        for k in (1, 2, 3):
            s = t - 12 * k
            if s not in vset or (reg is not None and s < reg):
                continue
            v2 = self.valid_at(s - h + 1)
            if len(v2) < 3 or (reg is not None and v2[-3] < reg):
                continue
            refv = sum(self.tot(x) for x in v2[-3:]) / 3
            if refv > 0 and self.tot(s) > 0:
                ratios.append(self.tot(s) / refv)
        f["seasonal_mean3"] = f["mean3"] * (statistics.median(ratios) if ratios else 1.0)
        f["_seasonal_years"] = len(ratios)
        self._f[key] = f
        return f

    def _backtests(self, t: int, h: int):
        o = t - h + 1
        valid = self.valid_at(o)
        reg = self.regime_start(o)

        def candidates(regime):
            out = []
            for s in valid:
                if regime and reg is not None and s - h + 1 < reg + 3:
                    continue
                f = self.forecasts(s, h)
                if f is not None and self.tot(s) > 0:
                    out.append((s, f))
            return out[-BACKTESTS:]
        bt = candidates(True)
        return bt if len(bt) >= 4 else candidates(False)

    def choose(self, t: int, h: int) -> str:
        key = ("choose", t, h)
        if key not in self._f:
            bt = self._backtests(t, h)
            if len(bt) < 2:
                self._f[key] = "mean3"
            else:
                err = {m: sum(abs(math.log(self.tot(s) / max(f[m], 1.0))) for s, f in bt) / len(bt) for m in TOTAL_METHODS}
                self._f[key] = min(TOTAL_METHODS, key=lambda m: (err[m], TOTAL_METHODS.index(m)))
        return self._f[key]

    def auto(self, t: int, h: int):
        meth = self.choose(t, h)
        bt = self._backtests(t, h)
        errs = [math.log(self.tot(s) / max(f[self.choose(s, h)], 1.0)) for s, f in bt]
        sigma = max(math.sqrt(sum(e * e for e in errs) / len(errs)), SIGMA_FLOOR) if len(errs) >= 2 else SIGMA_DEFAULT
        return meth, sigma, len(bt)


# ----------------------------------------------------------------------------- count predictive
def total_grid(n_hat: float, sigma: float) -> List[float]:
    return [float(max(round(n_hat * math.exp(sigma * z)), 0)) for z in _Z]


def unit_distribution(Ns: List[float], p: float, kappa: float, qs=(0.10, 0.50, 0.90)):
    """(P(y = 0), quantiles) of the BetaBinomial mixture over the total grid Ns.

    P(0) is exact; the pmf is summed by the ratio recursion up to kmax, which is widened
    until the highest quantile is reached (small shares give heavy beta-binomial tails)."""
    p = min(max(p, EPS), 1 - EPS)
    a, b = kappa * p, kappa * (1 - p)
    nmax = max(Ns)
    sd = math.sqrt(nmax * p * (1 - p) * (nmax + kappa) / (1 + kappa))
    kmax = int(min(nmax, nmax * p + 8 * sd + 20))
    while True:
        pmf = mixture_pmf(Ns, p, kappa, kmax)
        if sum(pmf) >= max(qs) - 1e-12 or kmax >= nmax:
            break
        kmax = int(min(nmax, 2 * kmax + 1))
    out, cdf, targets = [], 0.0, list(qs)
    for k, x in enumerate(pmf):
        cdf += x
        while targets and cdf >= targets[0] - 1e-12:
            out.append(k); targets.pop(0)
    out += [kmax] * len(targets)
    return pmf[0], out


def mixture_pmf(Ns: List[float], p: float, kappa: float, kmax: int) -> List[float]:
    """pmf[k], k = 0..kmax, of the BetaBinomial(N, kappa p, kappa (1 - p)) mixture over the grid Ns
    (not renormalised; used by the prospective scorer)."""
    p = min(max(p, EPS), 1 - EPS)
    a, b = kappa * p, kappa * (1 - p)
    pmf = [0.0] * (kmax + 1)
    counts: Dict[float, int] = {}
    for n in Ns:
        counts[n] = counts.get(n, 0) + 1
    for n, c in counts.items():
        w = c / len(Ns)
        ni = int(n)
        lv = math.lgamma(ni + b) + math.lgamma(a + b) - math.lgamma(ni + a + b) - math.lgamma(b)
        pmf[0] += w * math.exp(lv)
        for k in range(min(ni, kmax)):
            lv += math.log((ni - k) / (k + 1)) + math.log((k + a) / (ni - k - 1 + b))
            pmf[k + 1] += w * math.exp(lv)
    return pmf


# ----------------------------------------------------------------------------- parameters
def select_parameters(model: dict, target_month: str, horizon: int, last_complete: Optional[str] = None):
    """(parameter set, mode, horizon used, warnings) -- same contract as count_scorer.select_coefficients.

    Dated checkpoints (tuned only on months before a back-test month, nested run) answer
    back-test months out of sample at every horizon they exist for. Otherwise the production
    set is used; the output is a forecast only if the parameters were tuned on months up to
    the last complete month at the origin (`last_complete`), else an in-sample reconstruction."""
    warnings = []
    sets = model["horizons"]
    hmax = max(int(k) for k in sets)
    use = min(max(horizon, 1), hmax)
    cps = (model.get("checkpoints") or {}).get(str(horizon), {})
    if target_month in cps:
        return cps[target_month], "backtest_checkpoint", horizon, warnings
    if horizon > hmax:
        warnings.append(f"forecast horizon {horizon} months exceeds the longest tuned horizon ({hmax}); "
                        f"using the {hmax}-month parameters")
    par = sets[str(use)]
    last = par.get("tuned_through") or model.get("data_last_month")
    mode = "forecast"
    if last and (target_month <= last or (last_complete is not None and last > last_complete)):
        mode = "retrospective_in_sample"
        warnings.append(f"share parameters were tuned on months through {last}, after the forecast origin "
                        f"(last complete month {last_complete or 'unknown'}); this is an in-sample reconstruction, not a forecast")
    return par, mode, use, warnings


def predict(history: Iterable[Tuple[dt.date, str]], target_month: str, model: dict,
            as_of: Optional[dt.date] = None, cutoff: Optional[dt.date] = None, intervals: bool = True,
            hurdle_model: Optional[dict] = None, heat_outlook: Optional[float] = None) -> dict:
    """{'units': {u: {expected, p_any, lower80, median, upper80, share}}, 'total', 'info'}.

    history      (date, unit) pairs; only events before the target month (and cutoff) are used
    as_of        extraction date of the data (defaults to model['data_as_of'])
    hurdle_model count_model coefficients; required when model['total_source'] == 'hurdle'
    heat_outlook optional override of the heat weight lambda for a heat month (hook for a real
                 temperature/heat outlook); None = the tuned climatological value. Only used
                 where the model has heat_adjustment on (unidentified bodies)
    """
    history = list(history)
    as_of_arg = as_of
    units = model["units"]
    rule = model.get("incomplete_rule", {})
    ratio, refm = rule.get("ratio", 0.5), rule.get("reference_months", 12)
    if as_of is None and model.get("data_as_of"):
        as_of = dt.date.fromisoformat(model["data_as_of"])
    t = _mi_label(target_month)
    by_month, totals = CS.aggregate(history, t, cutoff)
    if not totals:
        raise ValueError("no history before the target month")
    origin = t if cutoff is None else min(t, CS._mi(cutoff.year, cutoff.month) + (0 if cutoff.day == 1 else 1))
    cap = as_of
    if cutoff is not None:
        cap = min(cap, cutoff - dt.timedelta(days=1)) if cap else cutoff - dt.timedelta(days=1)
    valid0, eff_as_of = CS.origin_valid(totals, origin, cap, ratio, refm)
    if not valid0:
        raise ValueError("no valid (complete) month before the target month")
    h = t - valid0[-1]                      # effective horizon: months from the last complete month
    if h > MAX_HORIZON:
        raise ValueError(f"target month is {h} months after the last complete month ({_label(valid0[-1])}); "
                         f"the share model serves at most {MAX_HORIZON}")
    o = t - h + 1                           # = last complete month + 1, as in the research code
    tm = Totals(totals, cap, ratio, refm)
    valid = tm.valid_at(o)
    par, mode, h_used, warnings = select_parameters(model, target_month, h, _label(valid0[-1]))
    H = par["half_life"]
    parts = decay_parts(by_month, valid, o, t, units, H)
    p = decay_shares(parts, float(par["beta"]), float(par["gamma"]))
    heat_months = set(model.get("heat_months") or [])
    lam_h = 0.0
    if model.get("heat_adjustment") and (t % 12 + 1) in heat_months:
        lam_h = float(par.get("heat_lambda") or 0.0) if heat_outlook is None else float(heat_outlook)
        p = heat_adjustment(p, parts[2], lam_h)
    kappa = float(par["kappa"])
    f = tm.forecasts(t, h)
    if f is None:
        raise ValueError("fewer than 3 complete months before the target month; no city-total forecast")
    meth, sigma, nbt = tm.auto(t, h)
    if sigma > SIGMA_CAP:
        warnings.append(f"city-total back-test error is very large (sigma {sigma:.2f}); capped at {SIGMA_CAP}")
        sigma = SIGMA_CAP
    total_info = {"method": meth, "sigma": sigma, "backtests": nbt, "auto_total": f[meth]}
    n_hat = f[meth]
    if model.get("total_source") == "hurdle" and not hurdle_model:
        warnings.append("hurdle count model unavailable; city total from the auto baseline instead")
    elif model.get("total_source") == "hurdle":
        hp = CS.predict(history, target_month, hurdle_model, as_of=as_of_arg, intervals=False, cutoff=cutoff)
        n_hat = hp["total"]
        total_info.update({"method": "hurdle_nb_sum_of_unit_means", "hurdle_total": n_hat,
                           "hurdle_mode": hp["info"].get("mode"), "hurdle_coefficient_horizon": hp["info"].get("coefficient_horizon")})
        warnings += [w for w in hp["info"].get("warnings", []) if w not in warnings]
        if hp["info"].get("mode") == "retrospective_in_sample" and mode != "retrospective_in_sample":
            total_info["share_mode"] = mode             # shares out of sample, total in-sample
            mode = "retrospective_in_sample"
    Ns = total_grid(n_hat, sigma)
    EN = sum(Ns) / len(Ns)
    res = {}
    for u, pu in zip(units, p):
        row = {"expected": EN * pu, "share": pu}
        if intervals:
            p0, (lo, med, hi) = unit_distribution(Ns, pu, kappa)
            row.update({"p_any": 1 - p0, "lower80": lo, "median": med, "upper80": hi})
        res[u] = row
    info = {"last_valid_month": _label(valid0[-1]), "valid_months_used": len(valid), "as_of": eff_as_of.isoformat(),
            "horizon": h, "parameter_horizon": h_used, "mode": mode,
            "parameters": {"half_life": H, "beta": par["beta"], "gamma": par["gamma"], "kappa": kappa,
                           "heat_lambda_applied": lam_h},
            "total": {**total_info, "point": n_hat, "expected": EN,
                      "lower80": n_hat * math.exp(-1.2816 * sigma), "upper80": n_hat * math.exp(1.2816 * sigma)},
            "excluded_trailing_months": [_label(x) for x in sorted(totals) if x > valid0[-1] and
                                         dt.date(x // 12, x % 12 + 1, calendar.monthrange(x // 12, x % 12 + 1)[1]) <= eff_as_of]}
    if not model.get("totals_reliable", True):
        warnings.append(model.get("totals_note") or "city-total forecasts for this dataset are unreliable; "
                        "use the ranking and shares, treat expected counts and intervals as indicative")
    if warnings:
        info["warnings"] = warnings
        info["warning"] = " ".join(warnings)
    return {"units": res, "total": EN, "info": info}


def scores(history, target_month, model, as_of=None, cutoff=None) -> Dict[str, float]:
    """Unit shares only (same contract as multigram_scorer.score_distribution)."""
    p = predict(history, target_month, model, as_of, cutoff, intervals=False)
    return {u: v["share"] for u, v in p["units"].items()}
