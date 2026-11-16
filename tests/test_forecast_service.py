"""Forecast rules and consistency across transport/presentation adapters."""
import ast
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from oculon.services.forecasting import ForecastRequest, ForecastService, ForecastInputError, ForecastUnavailableError


class ForecastServiceTests(unittest.TestCase):
    def test_normalizes_legacy_limits_and_dataset_method_without_changing_engine(self):
        engine = Mock()
        service = ForecastService(engine)
        service.predict({"dataset": "stolen vehicles", "target_month": "2026-10", "top_k": "all", "model": "learned_multigram"})
        engine.predict_hotspots.assert_called_once_with(dataset="stolen_vehicles", target_month="2026-10", top_k="all",
            spatial_method="metro", use_lgcp=False, temper=.01, model="learned")

    def test_invalid_and_research_requests_never_reach_inference(self):
        engine = Mock()
        for payload in [[], {"target_month": "2026-13"}, {"dataset": "unknown"}, {"model": "uss"}, {"model": []},
                        {"temper": float("nan")}, {"top_k": 1.5}, {"use_lgcp": "false"}]:
            with self.subTest(payload=payload), self.assertRaises(ForecastInputError):
                ForecastService(engine).predict(payload)
        engine.predict_hotspots.assert_not_called()

    def test_unavailable_engine_has_an_explicit_service_error(self):
        with self.assertRaises(ForecastUnavailableError):
            ForecastService(None).predict({})

    def test_service_imports_no_ui_or_transport_framework(self):
        tree = ast.parse((ROOT / "src/oculon/services/forecasting.py").read_text())
        imports = [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
        imports += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        self.assertFalse(any(any(part in module for part in ["gradio", "fastapi", ".ui", ".app"]) for module in imports))


class ForecastAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import oculon.app as transport
        from fastapi.testclient import TestClient
        cls.transport = transport
        cls.client = TestClient(transport.app)

    def test_rest_remote_mcp_and_gradio_delegate_to_the_same_service(self):
        result = {"status": "success", "hotspots": [], "history_events_used": 0, "history_cutoff_date": "2026-09-30",
                  "predictive_perplexity": 1, "predictive_entropy_nats": 0, "model_variant": "test engine"}
        payload = {"dataset": "missing_persons", "target_month": "2026-10", "top_k": 3, "model": "learned"}
        with patch.object(self.transport.forecast_service, "predict", return_value=result) as predict:
            self.assertEqual(self.client.post("/api/predict_hotspots", json=payload).status_code, 200)
            self.transport.execute_mcp_tool("predict_hotspots", payload, "https://example.invalid")
            summary, rows = self.transport.run_live_prediction("missing_persons", "2026-10", 3, False, "learned")
            self.assertEqual(predict.call_count, 3)
            for call in predict.call_args_list:
                self.assertEqual(call.args[0], payload)
            self.assertIn("test engine", summary)
            self.assertEqual(rows, [])

    def test_invalid_http_body_and_model_report_actionable_errors(self):
        self.assertEqual(self.client.post("/api/predict_hotspots", content="{").status_code, 400)
        for body in [[], {"target_month": "invalid"}, {"model": "uss"}]:
            with self.subTest(body=body):
                response = self.client.post("/api/predict_hotspots", json=body)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["status"], "error")
                self.assertTrue(response.json()["message"])


if __name__ == "__main__":
    unittest.main()
