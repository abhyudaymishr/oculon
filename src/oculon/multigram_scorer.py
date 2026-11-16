#!/usr/bin/env python3
"""Dependency-free multigram scorer with configurable (learned) parameters.

Same algorithm as train_missing_persons_multigram.score_distribution without the
LGCP base, so the packaged app (src/oculon, hf_space) can score live forecasts
without the training module. Parameters come from the `learned_multigram` block
of model_config.json, written by scripts/publish_learned_forecasts.py from
learn_multigram_weights.py's production fit.

history: list of {"date": datetime.date, "month_number": int, "station_id": str},
         sorted by date (events dated before the target month only).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional

PUBLISHED = {"base_weight": 0.25, "ngram_weights": {"1": 0.20, "2": 0.25, "3": 0.30},
             "lidstone_strength": 8.0, "seasonal_share": 0.60, "recent_window": 12000}


def score_distribution(history: List[dict], target_month_number: int, units: Iterable[str],
                       base_weight: float = 0.25, ngram_weights: Optional[Dict] = None,
                       lidstone_strength: float = 8.0, seasonal_share: float = 0.60,
                       recent_window: Optional[int] = 12000) -> Dict[str, float]:
    units = list(units)
    if not units:
        return {}
    ngram_weights = {int(k): float(v) for k, v in (ngram_weights or PUBLISHED["ngram_weights"]).items()}
    s_share, r_share = float(seasonal_share), 1.0 - float(seasonal_share)
    n = len(units)
    seasonal = Counter(e["station_id"] for e in history if e["month_number"] == target_month_number)
    window = len(history) if recent_window is None else min(len(history), int(recent_window))
    recent = Counter(e["station_id"] for e in history[len(history) - window:])
    base_raw = {u: s_share * seasonal[u] + r_share * recent[u] for u in units}
    total = sum(base_raw.values())
    base = {u: (base_raw[u] + 0.5) / (total + 0.5 * n) for u in units}

    daily = defaultdict(Counter)
    for event in history:
        daily[event["date"]][event["station_id"]] += 1
    sequence = []
    for day in sorted(daily):
        sequence.extend(u for u, _ in sorted(daily[day].items(), key=lambda p: (-p[1], p[0]))[:3])

    result = {u: float(base_weight) * base[u] for u in units}
    for order, weight in ngram_weights.items():
        if weight == 0:
            continue
        context = tuple(sequence[-order:]) if len(sequence) >= order else ()
        trans = Counter()
        if context:
            for i in range(order, len(sequence)):
                if tuple(sequence[i - order:i]) == context:
                    trans[sequence[i]] += 1
        tot = sum(trans.values())
        for u in units:
            result[u] += weight * ((trans[u] + lidstone_strength * base[u]) / (tot + lidstone_strength) if tot else base[u])
    norm = sum(result.values())
    return {u: result[u] / norm for u in units}


def params_from_config(config: dict, dataset: str) -> Optional[dict]:
    """Learned parameters for a dataset key ('missing_persons', 'stolen_vehicles_pin', ...)."""
    block = (config or {}).get("learned_multigram", {}).get("datasets", {}).get(dataset)
    if not block:
        return None
    return {k: block[k] for k in ("base_weight", "ngram_weights", "lidstone_strength", "seasonal_share", "recent_window")}
