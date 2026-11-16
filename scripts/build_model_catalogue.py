#!/usr/bin/env python3
"""Publish aggregate model history and comparable evidence, without training data."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/oculon/web"


def metric(label, value, before=None, direction="lower"):
    return {"label": label, "value": value, "before": before, "direction": direction}


def build_catalogue():
    config = json.loads((ROOT / "config/model_config.json").read_text())
    required = [ROOT / "reports/revision_2026_11_06/out" / (key + "_summary.json")
                for key in ["missing_persons", "unidentified_bodies", "stolen_vehicles_metro", "stolen_vehicles_pin"]]
    if not config.get("share_model") or not all(path.exists() for path in required):
        # Public deployments use the deliberately published aggregate catalogue.
        # Private training coefficients and research inputs are not prerequisites.
        snapshot = WEB / "assets/model-catalogue.json"
        if not snapshot.exists():
            raise FileNotFoundError("A published model catalogue is required when private training inputs are absent.")
        return json.loads(snapshot.read_text())
    datasets = [
        {"id": "missing_persons", "label": "Missing persons", "api_dataset": "missing_persons", "method": "police"},
        {"id": "unidentified_bodies", "label": "Unidentified bodies", "api_dataset": "unidentified_bodies", "method": "police"},
        {"id": "stolen_vehicles_metro", "label": "Stolen vehicles · Metro", "api_dataset": "stolen_vehicles", "method": "metro"},
        {"id": "stolen_vehicles_pin", "label": "Stolen vehicles · PIN", "api_dataset": "stolen_vehicles", "method": "pin"},
    ]
    specs = [
        ("published", "Original multigram", "The starting point", "Baseline", "published", None,
         "Fixed spatial n-gram weights blend local sequences, recent events and a seasonal prior.",
         ["Combines 1-, 2- and 3-location sequences.", "Uses a fixed seasonal and recent-history mixture.", "Preserves the original reference model for comparison."],
         "Fixed weights cannot adapt to a changing recording process."),
        ("learned", "Learned multigram", "Let the data set the weights", "Available", "learned", "published",
         "Fits the mixture weights on prior validation months instead of choosing them by hand.",
         ["Learns the base and n-gram mixture weights.", "Fits concentration to allow month-to-month overdispersion.", "Excludes incomplete trailing months from fitting."],
         "Learned transition weights are often close to zero; added complexity does not guarantee signal."),
        ("hurdle_nb", "Hurdle negative binomial", "From rankings to counts", "Available", "hurdle_nb", "learned",
         "Separates whether a unit records any events from how many it records when active.",
         ["Adds an occupancy model for zero versus nonzero counts.", "Models positive counts with a truncated negative binomial.", "Fits separate parameters for forecast horizons."],
         "Longer-horizon city totals can be unstable. Ranking gains vary by dataset."),
        ("exp_decay", "Decay + city total", "A simpler, stronger spatial signal", "Published", "exp_decay", "hurdle_nb",
         "Combines recency-weighted spatial shares with a separate citywide count forecast.",
         ["Replaces transition weights with exponential recency, seasonal and long-run shares.", "Separates where events are recorded from the total number recorded.", "Adds a May–June seasonal share adjustment for unidentified bodies."],
         "Heat season is a calendar proxy. Nominal 80% intervals can over-cover; counts describe registers."),
        ("gaussian", "Gaussian state space", "Track the changing citywide level", "Research", None, "exp_decay",
         "Uses a Kalman filter for the city total while retaining the production spatial shares.",
         ["Tracks a latent log rate through time.", "Adds month length, season and calendar shock covariates.", "Keeps spatial shares fixed to isolate the total-model contribution."],
         "Research benchmark only. Gaussian noise can react poorly to spikes and missing recording months."),
        ("uss", "Unified state space", "Make room for uncertainty", "Research", None, "gaussian",
         "A mixture of Kalman filters handles heavy-tailed level changes and count-aware observation noise.",
         ["Combines Kalman updates with particle-based non-Gaussian scales.", "Uses same-day batch size in counting noise.", "Keeps an optional hurdle layer; validation selected zero hurdle weight in every register."],
         "Not served for live inference. A design revision followed inspection of bodies test results; confirmation on the frozen holdout is still required."),
    ]
    models = []
    for i, (key, name, tagline, status, api, parent, summary, changes, limitation) in enumerate(specs):
        models.append(dict(id=key, name=name, tagline=tagline, status=status, api_model=api,
                           parent=parent, stage=f"{i + 1:02d}", summary=summary,
                           changes=changes, limitation=limitation, evidence={}))
    by_id = {m["id"]: m for m in models}
    for ds in datasets:
        key = ds["id"]
        learned = config["learned_multigram"]["datasets"][key]["rolling_origin"]
        share = config["share_model"]["datasets"][key]["rolling_origin_evidence"]
        # Original and learned weights share this experiment; no h3 result is inferred.
        for model, field, before in [("published", "published_weights", None), ("learned", "learned_weights", "published_weights")]:
            values = learned[field]
            base = learned[before] if before else {}
            by_id[model]["evidence"][key] = {"h1": {
                "protocol": "Original versus learned weights · rolling origin · one-month horizon",
                "period": share["test_months"], "source": "config/model_config.json · learned_multigram.datasets." + key + ".rolling_origin",
                "metrics": [metric(label, values[k], base.get(k), direction) for k, label, direction in [
                    ("log_loss", "Share log loss (nats)", "lower"), ("f1", "Hotspot F1", "higher"),
                    ("wasserstein_km", "Wasserstein distance (km)", "lower")]]}}
        for model, parent in [("hurdle_nb", "learned_multigram"), ("exp_decay", "hurdle_nb")]:
            by_id[model]["evidence"][key] = {}
            for horizon in ["h1", "h3"]:
                v = share["by_horizon"][horizon]
                score_key = "decay_heat" if model == "exp_decay" and key == "unidentified_bodies" else model
                metrics = [metric("Share log loss (nats)", v["share_log_loss"][score_key], v["share_log_loss"][parent])]
                if model == "exp_decay":
                    count_key = "hurdle_total_x_decay_heat" if key == "unidentified_bodies" else "total_x_decay"
                    metrics.append(metric("Count log score (nats)", v["count_log_score"][count_key], v["count_log_score"]["hurdle_nb"]))
                by_id[model]["evidence"][key][horizon] = {
                    "protocol": "Published share/count comparison · nested rolling origin",
                    "period": share["test_months"], "metrics": metrics,
                    "source": "config/model_config.json · share_model.datasets." + key + ".rolling_origin_evidence"}
        p = ROOT / "reports/revision_2026_11_06/out" / (key + "_summary.json")
        revision = json.loads(p.read_text())
        for model, current, previous in [("gaussian", "Gaussian", "production"), ("uss", "USS", "Gaussian")]:
            by_id[model]["evidence"][key] = {}
            for horizon in ["h1", "h3"]:
                a, b = revision["models"][current][horizon], revision["models"][previous][horizon]
                if a["months"] != b["months"]:
                    raise ValueError("Refusing an unpaired benchmark comparison")
                by_id[model]["evidence"][key][horizon] = {
                    "protocol": "November 6 research rerun · same-month comparison · " + str(a["months"]) + " months",
                    "period": revision["test_months"][0] + " to " + revision["test_months"][-1],
                    "source": str(p.relative_to(ROOT)) + " · " + current + " versus " + previous,
                    "metrics": [metric(label, a[k], b[k]) for k, label in [
                        ("count_log_score", "Count log score (nats)"), ("total_abs_log_error", "Total absolute log error")]]}
    catalogue = {"schema_version": 1, "evidence_as_of": "2026-11-06", "default_model": "exp_decay",
                 "forecast_month": config["share_model"]["forecast_month"],
                 "data_as_of": {d["id"]: config["share_model"]["datasets"][d["id"]]["data_as_of"] for d in datasets},
                 "datasets": datasets, "models": models,
                 "notes": ["Each delta compares only the paired experiment shown. Scores across experiments are not interchangeable.",
                           "Historical test months have informed model development. These are not untouched final-test claims.",
                           "Missing mobiles has no source coordinates and is available only as a temporal layer in the map."]}
    out = WEB / "assets/model-catalogue.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(catalogue, indent=2) + "\n")
    # Classic script also supports opening the exported portal directly from disk.
    (out.parent / "model-catalogue.js").write_text("window.OCULON_CATALOGUE = " + json.dumps(catalogue) + ";\n")
    return catalogue


if __name__ == "__main__":
    result = build_catalogue()
    print(f"Built {len(result['models'])} model cards from aggregate saved results.")
