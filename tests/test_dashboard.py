"""Regression checks for real model evidence, shared routes and exported map scripts."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from build_model_catalogue import build_catalogue
from sync_dashboard import sync


class ModelEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogue = build_catalogue()
        cls.models = {m["id"]: m for m in cls.catalogue["models"]}

    def test_research_models_are_not_advertised_as_runnable(self):
        self.assertEqual({m["api_model"] for m in self.models.values() if m["api_model"]},
                         {"published", "learned", "exp_decay", "hurdle_nb"})
        self.assertIsNone(self.models["uss"]["api_model"])
        self.assertIsNone(self.models["gaussian"]["api_model"])

    def test_learned_delta_matches_saved_paired_experiment(self):
        config = json.loads((ROOT / "config/model_config.json").read_text())
        if not config.get("learned_multigram"):
            self.skipTest("Private fitted-model inputs are excluded from the public source release")
        for ds in self.catalogue["datasets"]:
            key = ds["id"]
            saved = config["learned_multigram"]["datasets"][key]["rolling_origin"]
            loss, f1, distance = self.models["learned"]["evidence"][key]["h1"]["metrics"]
            self.assertEqual(loss["value"], saved["learned_weights"]["log_loss"])
            self.assertEqual(loss["before"], saved["published_weights"]["log_loss"])
            self.assertEqual(f1["direction"], "higher")
            self.assertEqual(distance["direction"], "lower")
            self.assertNotIn("h3", self.models["learned"]["evidence"][key])

    def test_regression_is_retained_instead_of_manufacturing_gain(self):
        metric = self.models["uss"]["evidence"]["missing_persons"]["h1"]["metrics"][0]
        self.assertGreater(metric["value"], metric["before"])
        self.assertEqual(metric["direction"], "lower")
        self.assertIn("frozen holdout", self.models["uss"]["limitation"])

    def test_exported_maps_parse_and_sync_preserves_forecast_payload(self):
        map_path = ROOT / "src/oculon/maps/four_dataset_hotspot_explorer.html"
        def payload():
            return re.search(r'const D=(.*?);\s*\n', map_path.read_text()).group(1)
        original = hashlib.sha256(payload().encode()).hexdigest()
        sync()
        self.assertEqual(original, hashlib.sha256(payload().encode()).hexdigest())
        first = map_path.read_bytes()
        sync()
        self.assertEqual(first, map_path.read_bytes(), "Repeated builds must be idempotent")
        if not shutil.which("node"):
            self.skipTest("Node is required for map JavaScript syntax checks")
        paths = list((ROOT / "src/oculon/maps").glob("*.html"))
        with tempfile.TemporaryDirectory() as temp:
            for path in paths:
                for i, script in enumerate(re.findall(r'<script\b[^>]*>(.*?)</script>', path.read_text(), re.S)):
                    if not script.strip():
                        continue
                    file = Path(temp) / f"{path.stem}-{i}.js"
                    file.write_text(script)
                    result = subprocess.run(["node", "--check", str(file)], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)


class DashboardRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from oculon.app import app
        cls.client = TestClient(app)

    def test_dashboard_maps_tools_and_existing_metrics_remain_accessible(self):
        for path in ["/", "/dashboard", "/assets/dashboard.js", "/assets/model-catalogue.json",
                     "/maps/four_dataset_hotspot_explorer.html", "/tools/", "/api/metrics"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)
        self.assertIn('data-api="local"', self.client.get("/").text)

    def test_model_selection_reaches_the_existing_forecast_engine(self):
        from oculon import mcp_server
        if not mcp_server.load_model_config().get("share_model"):
            self.skipTest("Full engine parity requires private fitted-model inputs; service contracts are tested separately")
        expected = {"published": "multigram", "learned": "learned_multigram",
                    "exp_decay": "exp_decay", "hurdle_nb": "hurdle_nb"}
        for model, ranking in expected.items():
            with self.subTest(model=model):
                response = self.client.post("/api/predict_hotspots", json={"dataset": "missing_persons",
                    "target_month": "2026-10", "top_k": 3, "model": model})
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result["status"], "success")
                self.assertEqual(result["ranking_model"], ranking)
                self.assertEqual(len(result["hotspots"]), 3)


if __name__ == "__main__":
    unittest.main()
