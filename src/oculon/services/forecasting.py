"""Forecast request rules and engine orchestration, independent of any UI framework."""
from dataclasses import asdict, dataclass
from datetime import date
import math
import re
from typing import Any, Mapping


class ForecastInputError(ValueError):
    """A request does not satisfy the public forecast contract."""


class ForecastUnavailableError(RuntimeError):
    """The configured inference engine is unavailable."""


@dataclass(frozen=True)
class ForecastRequest:
    dataset: str
    target_month: str
    top_k: Any = "all"
    spatial_method: str = "police"
    use_lgcp: bool = False
    temper: float = 0.01
    model: str = "auto"

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]):
        if not isinstance(payload, Mapping):
            raise ForecastInputError("Forecast request must be a JSON object.")
        dataset = str(payload.get("dataset", "missing_persons")).strip().lower().replace(" ", "_")
        if dataset not in {"missing_persons", "unidentified_bodies", "stolen_vehicles"}:
            raise ForecastInputError("Choose missing_persons, unidentified_bodies or stolen_vehicles.")
        month = payload.get("target_month", date.today().strftime("%Y-%m"))
        if not isinstance(month, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month) or month.startswith("0000"):
            raise ForecastInputError("Target month must be YYYY-MM with a valid month and year.")
        model = payload.get("model", "auto")
        if model == "learned_multigram":
            model = "learned"
        if not isinstance(model, str) or model not in {"auto", "published", "learned", "exp_decay", "hurdle_nb"}:
            raise ForecastInputError("This model is not available for live inference.")
        method = str(payload.get("spatial_method", "police")).lower()
        if method not in {"police", "metro", "pin"}:
            raise ForecastInputError("Spatial method must be police, metro or pin.")
        # Preserve the engine's existing default: vehicle police requests use metro units.
        method = ("metro" if method == "police" else method) if dataset == "stolen_vehicles" else "police"
        limit = payload.get("top_k", "all")
        if limit is None or str(limit).lower() in {"all", "none", "unlimited", "-1"}:
            limit = "all"
        else:
            if isinstance(limit, bool) or not re.fullmatch(r"-?\d+", str(limit)):
                raise ForecastInputError("Result limit must be an integer or all.")
            limit = int(limit)
            if limit <= 0:
                limit = "all"
        use_lgcp = payload.get("use_lgcp", False)
        if not isinstance(use_lgcp, bool):
            raise ForecastInputError("use_lgcp must be a boolean.")
        try:
            temper = float(payload.get("temper", 0.01))
        except (ValueError, TypeError) as error:
            raise ForecastInputError("temper must be a finite positive number.") from error
        if not math.isfinite(temper) or temper <= 0:
            raise ForecastInputError("temper must be a finite positive number.")
        return cls(dataset, month, limit, method, use_lgcp, temper, model)


class ForecastService:
    """Use an injected inference engine; never import Gradio, FastAPI or HTML."""

    def __init__(self, engine):
        self._engine = engine

    def predict(self, payload: Mapping[str, Any]):
        request = ForecastRequest.from_payload(payload)
        if self._engine is None:
            raise ForecastUnavailableError("The forecast engine is unavailable.")
        return self._engine.predict_hotspots(**asdict(request))
