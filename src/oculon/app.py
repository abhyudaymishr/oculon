#!/usr/bin/env python3
"""
Delhi Hotspots ML - Hugging Face Space Application
--------------------------------------------------
Interactive Spatiotemporal Crime Hotspot Explorer & Model Context Protocol (MCP) Server.
Combines:
1. Gradio Web Interface with embedded maps, user-controlled query tools, and live model prediction.
2. Direct static map hosting under /maps/.
3. Programmatic REST API under /api/ with complete dataset fetching and dynamic limits.
4. Remote MCP SSE server under /sse and /messages for Claude, Cursor, and AI agents.
"""

# ZeroGPU compatibility for Hugging Face Spaces: MUST be imported before Gradio or FastAPI
try:
    import spaces
except Exception:
    class _MockSpaces:
        def GPU(self, *args, **kwargs):
            def decorator(fn):
                return fn
            if args and callable(args[0]):
                return args[0]
            return decorator
    spaces = _MockSpaces()

@spaces.GPU
def _dummy_gpu_function():
    return True

import os
import sys
import json
import csv
import uuid
import asyncio
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

try:
    import gradio as gr
    HAS_GRADIO = True
except ImportError:
    HAS_GRADIO = False
    gr = None

try:
    from fastapi import FastAPI, Request, Response
    from starlette.concurrency import run_in_threadpool
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import JSONResponse, HTMLResponse, StreamingResponse
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False



# Directories
BASE_DIR = Path(__file__).resolve().parent
MAPS_DIR = BASE_DIR / "maps" if (BASE_DIR / "maps").exists() else BASE_DIR / "src" / "oculon" / "maps"
DATA_DIR = BASE_DIR / "data" if (BASE_DIR / "data").exists() else BASE_DIR / "src" / "oculon" / "data"
WEB_DIR = BASE_DIR / "web" if (BASE_DIR / "web").exists() else BASE_DIR / "src" / "oculon" / "web"

FORECAST_ALL_CSV = DATA_DIR / "four_dataset_forecast_all_units.csv"
FORECAST_CSV = DATA_DIR / "four_dataset_forecast_top_seven.csv"
COMPARISON_JSON = DATA_DIR / "dataset_comparison.json"
ROLLING_JSON = DATA_DIR / "rolling_origin_summary.json"
CONFIG_JSON = DATA_DIR / "model_config.json"
COMPLETE_STORE_JSON = DATA_DIR / "four_dataset_complete_store.json"

# Import enhanced MCP server engine from bundled package
sys.path.insert(0, str(BASE_DIR))
try:
    from src.oculon import mcp_server
except ImportError:
    try:
        import mcp_server
    except ImportError:
        mcp_server = None

try:
    import v2_lebesgue_engine as v2_engine_module
    v2_engine = v2_engine_module.engine_v2
except Exception:
    try:
        from src.oculon import v2_lebesgue_engine as v2_engine_module
        v2_engine = v2_engine_module.engine_v2
    except Exception:
        v2_engine = None



# ==============================================================================
# Data Loading Utilities
# ==============================================================================

def _catalogue_for(dataset: Optional[str], spatial_method: Optional[str] = "metro") -> str:
    """Unit catalogue behind a dataset: police stations, or metro / PIN for stolen vehicles."""
    ds = (dataset or "").lower()
    if "vehicle" in ds or "stolen" in ds:
        return "pin" if str(spatial_method).lower() == "pin" else "metro"
    return "police"


def load_forecasts(
    dataset: Optional[str] = None,
    limit: Optional[Union[int, str]] = None
) -> List[Dict[str, Any]]:
    if mcp_server:
        return mcp_server.load_forecasts(dataset=dataset, limit=limit)
    source_csv = FORECAST_ALL_CSV if FORECAST_ALL_CSV.exists() else FORECAST_CSV
    if not source_csv.exists():
        return []
    rows = []
    with open(source_csv, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    if dataset:
        ds_low = dataset.lower().replace(" ", "_")
        rows = [r for r in rows if ds_low in r.get("dataset", "").lower().replace(" ", "_")]
    if limit is not None and str(limit).lower() not in ("all", "none", "unlimited", "-1"):
        try:
            rows = rows[:max(1, int(limit))]
        except (ValueError, TypeError):
            pass
    return rows


def load_dataset_comparison() -> Dict[str, Any]:
    if mcp_server:
        return mcp_server.load_dataset_comparison()
    if not COMPARISON_JSON.exists():
        return {}
    with open(COMPARISON_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def load_rolling_origin() -> Dict[str, Any]:
    if mcp_server:
        return mcp_server.load_rolling_origin()
    if not ROLLING_JSON.exists():
        return {}
    with open(ROLLING_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


# ==============================================================================
# Model Context Protocol (MCP) Logic
# ==============================================================================

MCP_TOOLS = mcp_server.MCP_TOOLS if mcp_server else []
MCP_RESOURCES = mcp_server.MCP_RESOURCES if mcp_server else []


def execute_mcp_tool(name: str, args: Dict[str, Any], base_url: str) -> Dict[str, Any]:
    if not mcp_server:
        raise RuntimeError("MCP Server engine is not available.")

    if name == "fetch_dataset_records":
        return mcp_server.fetch_dataset_records(
            dataset=args.get("dataset", "all"),
            data_type=args.get("data_type", "hotspots"),
            month=args.get("month"),
            limit=args.get("limit", "all"),
            offset=int(args.get("offset", 0)),
            filter_district=args.get("filter_district"),
            filter_station=args.get("filter_station"),
            spatial_method=args.get("spatial_method", "police")
        )

    elif name == "query_hotspots":
        res = mcp_server.query_hotspots(
            dataset=args.get("dataset"),
            month=args.get("month"),
            query_text=args.get("query_text"),
            top_k=args.get("top_k", "all"),
            spatial_method=args.get("spatial_method", "metro"),
            include_related_analysis=args.get("include_related_analysis", True),
            data_type=args.get("data_type", "hotspots")
        )
        res["hosted_map_url"] = f"{base_url}/maps/four_dataset_hotspot_explorer.html"
        res["github_pages_map_url"] = "https://tesseractthou-code.github.io/tessracting-oculon/maps/four_dataset_hotspot_explorer.html"
        return res

    elif name == "predict_hotspots":
        res = forecast_service.predict(args)
        return res

    elif name == "query_dataset_analytics":
        res = mcp_server.query_dataset_analytics(
            dataset=args.get("dataset", "all"),
            query_type=args.get("query_type", "hotspot_persistence"),
            entity_name=args.get("entity_name"),
            start_month=args.get("start_month"),
            end_month=args.get("end_month"),
            limit=args.get("limit", "all"),
            filter_district=args.get("filter_district")
        )
        return res

    elif name == "get_hotspot_map":
        map_type = args.get("map_type", "four_dataset_explorer")
        map_files = {
            "four_dataset_explorer": "four_dataset_hotspot_explorer.html",
            "missing_persons": "missing_persons_map.html",
            "stolen_vehicles": "stolen_vehicles_map.html",
            "mobiles_and_bodies": "mobiles_and_bodies_map.html"
        }
        filename = map_files.get(map_type, "four_dataset_hotspot_explorer.html")
        map_url = f"{base_url}/maps/{filename}"
        pages_url = f"https://tesseractthou-code.github.io/tessracting-oculon/maps/{filename}"
        return {
            "status": "success",
            "map_type": map_type,
            "hosted_map_url": map_url,
            "github_pages_url": pages_url,
            "message": f"Interactive hotspot map available at {map_url} (or GitHub Pages live mirror at {pages_url})."
        }

    elif name == "get_model_metrics":
        return mcp_server.get_model_metrics(
            dataset=args.get("dataset"),
            evaluation_type=args.get("evaluation_type", "all")
        )

    elif name == "list_datasets_and_months":
        res = mcp_server.list_datasets_and_months()
        res["hugging_face_connection"]["space_url"] = base_url
        res["hugging_face_connection"]["remote_mcp_http_endpoint"] = f"{base_url}/mcp"
        res["hugging_face_connection"]["remote_mcp_sse_endpoint"] = f"{base_url}/sse"
        res["hugging_face_connection"]["remote_rest_api"] = f"{base_url}/api/hotspots"
        return res

    raise ValueError(f"Unknown MCP tool: {name}")


def handle_remote_rpc(req: Dict[str, Any], base_url: str) -> Optional[Dict[str, Any]]:
    req_id = req.get("id")
    method = req.get("method")
    params = req.get("params", {})

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False}
                },
                "serverInfo": {
                    "name": "oculon-delhi-hotspots-hf-space",
                    "version": "1.1.0"
                }
            }
        }
    elif method == "notifications/initialized":
        return None
    elif method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    elif method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}
    elif method == "tools/call":
        tool_name = params.get("name")
        args = params.get("arguments", {})
        try:
            res = execute_mcp_tool(tool_name, args, base_url)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(res, indent=2)}]
                }
            }
        except Exception as e:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(e)}}
    elif method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": MCP_RESOURCES}}
    elif method == "resources/read":
        uri = params.get("uri")
        if uri == "delhi://hotspots/forecast/all":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(load_forecasts(limit="all"), indent=2)}]}
            }
        elif uri == "delhi://hotspots/forecast/top7":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(load_forecasts(limit=7), indent=2)}]}
            }
        elif uri == "delhi://hotspots/metrics/summary":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(load_rolling_origin(), indent=2)}]}
            }
        else:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Resource not found: {uri}"}}
    else:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not supported: {method}"}}


# Active SSE client sessions
sse_sessions: Dict[str, asyncio.Queue] = {}


# ==============================================================================
# Gradio UI Construction
# ==============================================================================

# UI adapters receive services; they do not import this transport module.
try:
    from .services.forecasting import ForecastService, ForecastInputError, ForecastUnavailableError
    from .ui.gradio_dashboard import GradioDashboard
except ImportError:  # Hugging Face's top-level app.py launcher
    from src.oculon.services.forecasting import ForecastService, ForecastInputError, ForecastUnavailableError
    from src.oculon.ui.gradio_dashboard import GradioDashboard

forecast_service = ForecastService(mcp_server)
gr_session = GradioDashboard(gr, mcp_server, forecast_service)
# Retain public callback names for existing local integrations.
get_map_iframe = gr_session.get_map_iframe
search_hotspots = gr_session.search_hotspots
run_live_prediction = gr_session.run_live_prediction
get_evaluation_tables = gr_session.get_evaluation_tables
build_gradio_demo = gr_session.build_gradio_demo



# ==============================================================================
# FastAPI Application & REST Endpoints
# ==============================================================================

app = None
if HAS_FASTAPI:
    app = FastAPI(title="Delhi Hotspots ML Server")

    # Enable Cross-Origin Resource Sharing (CORS) for CI/CD web client requests
    try:
        from fastapi.middleware.cors import CORSMiddleware
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    except Exception as e:
        print(f"Warning: Could not configure CORSMiddleware: {e}")

    # Mount static maps for direct browser navigation
    if MAPS_DIR.exists():
        app.mount("/maps", StaticFiles(directory=str(MAPS_DIR), html=True), name="maps")

    # A shared model collection is the opening experience on both the service
    # and static portal; advanced Gradio tools remain accessible at /tools/.
    if WEB_DIR.exists():
        app.mount("/assets", StaticFiles(directory=str(WEB_DIR / "assets")), name="dashboard-assets")

        @app.get("/", response_class=HTMLResponse, include_in_schema=False)
        @app.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
        async def model_dashboard():
            html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
            return HTMLResponse(html.replace('<html lang="en">', '<html lang="en" data-api="local">'))

    @app.get("/api/hotspots")
    async def api_hotspots(
        dataset: Optional[str] = None,
        month: Optional[str] = None,
        query: Optional[str] = None,
        top_k: Optional[str] = "all",
        data_type: str = "hotspots",
        spatial_method: str = "metro"
    ):
        if not mcp_server:
            return JSONResponse(status_code=500, content={"error": "MCP server unavailable"})
        return mcp_server.query_hotspots(
            dataset=dataset,
            month=month,
            query_text=query,
            top_k=top_k,
            spatial_method=spatial_method,
            data_type=data_type
        )

    @app.post("/api/query_hotspots")
    async def api_query_hotspots(request: Request):
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not mcp_server:
            return JSONResponse(status_code=500, content={"error": "MCP server unavailable"})
        return mcp_server.query_hotspots(
            dataset=body.get("dataset"),
            month=body.get("month"),
            query_text=body.get("query_text"),
            top_k=body.get("top_k", "all"),
            spatial_method=body.get("spatial_method", "metro"),
            include_related_analysis=body.get("include_related_analysis", True),
            data_type=body.get("data_type", "hotspots")
        )

    @app.get("/api/fetch_records")
    async def api_get_fetch_records(
        dataset: str = "all",
        data_type: str = "hotspots",
        month: Optional[str] = None,
        limit: Optional[str] = "all",
        offset: int = 0,
        filter_district: Optional[str] = None,
        filter_station: Optional[str] = None,
        spatial_method: str = "police"
    ):
        if not mcp_server:
            return JSONResponse(status_code=500, content={"error": "MCP server unavailable"})
        return mcp_server.fetch_dataset_records(
            dataset=dataset,
            data_type=data_type,
            month=month,
            limit=limit,
            offset=offset,
            filter_district=filter_district,
            filter_station=filter_station,
            spatial_method=spatial_method
        )

    @app.post("/api/fetch_records")
    async def api_post_fetch_records(request: Request):
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not mcp_server:
            return JSONResponse(status_code=500, content={"error": "MCP server unavailable"})
        return mcp_server.fetch_dataset_records(
            dataset=body.get("dataset", "all"),
            data_type=body.get("data_type", "hotspots"),
            month=body.get("month"),
            limit=body.get("limit", "all"),
            offset=int(body.get("offset", 0)),
            filter_district=body.get("filter_district"),
            filter_station=body.get("filter_station"),
            spatial_method=body.get("spatial_method", "police")
        )

    @app.post("/api/predict_hotspots")
    async def api_predict_hotspots(request: Request):
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(status_code=400, content={"status": "error", "message": "Request body must be valid JSON."})
        try:
            return await run_in_threadpool(forecast_service.predict, body)
        except ForecastInputError as error:
            return JSONResponse(status_code=422, content={"status": "error", "message": str(error)})
        except ForecastUnavailableError as error:
            return JSONResponse(status_code=503, content={"status": "error", "message": str(error)})

    @app.post("/api/query_analytics")
    async def api_query_analytics(request: Request):
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not mcp_server:
            return JSONResponse(status_code=500, content={"error": "MCP server unavailable"})
        return mcp_server.query_dataset_analytics(
            dataset=body.get("dataset", "all"),
            query_type=body.get("query_type", "hotspot_persistence"),
            entity_name=body.get("entity_name"),
            start_month=body.get("start_month"),
            end_month=body.get("end_month"),
            limit=body.get("limit", "all"),
            filter_district=body.get("filter_district")
        )

    @app.get("/api/metrics")
    async def api_metrics(eval_type: str = "all"):
        if mcp_server:
            return mcp_server.get_model_metrics(evaluation_type=eval_type)
        baseline = load_dataset_comparison().get("datasets", {})
        rolling = load_rolling_origin()
        return {
            "status": "success",
            "baseline_80_20": baseline if eval_type in ("all", "baseline") else None,
            "rolling_origin": rolling if eval_type in ("all", "rolling") else None
        }

    # ==========================================================================
    # VERSION 2 PUBLIC REST API ENDPOINTS (Continuous Lebesgue Density & Exposure)
    # ==========================================================================

    @app.get("/api/v2/manifest")
    async def api_v2_manifest():
        manifest_path = BASE_DIR / "config" / "release_manifest.json"
        if not manifest_path.exists():
            manifest_path = Path(__file__).resolve().parent.parent / "config" / "release_manifest.json"
        if manifest_path.exists():
            return JSONResponse(content=json.loads(manifest_path.read_text(encoding="utf-8")))
        return JSONResponse(content={"release_version": "2.0.0", "status": "active", "api": "v2"})

    @app.get("/api/v2/hotspots")
    async def api_v2_hotspots(
        dataset: Optional[str] = "missing_persons",
        month: Optional[str] = None,
        query: Optional[str] = None,
        top_k: Optional[str] = "all",
        district: Optional[str] = None,
        data_type: str = "hotspots",
        spatial_method: str = "metro",
        include_density: bool = True
    ):
        if not mcp_server:
            return JSONResponse(status_code=500, content={"error": "MCP server unavailable"})

        base_res = mcp_server.query_hotspots(
            dataset=dataset,
            month=month,
            query_text=query,
            top_k=top_k,
            spatial_method=spatial_method,
            data_type=data_type
        )
        if base_res.get("status") != "success":
            return base_res

        # Augment with v2 proprietary continuous Lebesgue density & population exposure offsets
        if v2_engine and include_density:
            try:
                hotspots = base_res.get("hotspots", [])
                catalogue = _catalogue_for(dataset, spatial_method)
                catchments = v2_engine.compute_exact_catchments(hotspots, catalogue=catalogue)
                probs = {h.get("station_id", h.get("name")): float(h.get("relative_multigram_score", 0.05)) for h in hotspots}
                density_field = v2_engine.convert_to_continuous_density(probs, catchments)

                for h in hotspots:
                    uid = h.get("station_id", h.get("name"))
                    if uid in density_field:
                        h["lebesgue_density_per_km2"] = density_field[uid]["lebesgue_density_per_km2"]
                        h["per_capita_risk_per_100k"] = density_field[uid]["per_capita_risk_per_100k"]
                        h["catchment_area_km2"] = density_field[uid]["area_km2"]
                        h["population_exposure"] = density_field[uid]["population"]
                        h["log_area_correction"] = density_field[uid]["log_area_correction"]

                base_res["v2_enhancements"] = {
                    "version": "2.0.0",
                    "proprietary_engine": "internal-v2-lebesgue",
                    "engine_revision": getattr(v2_engine_module, "ENGINE_REVISION", "internal-rev-2.0.4"),
                    "catchment_source": next(iter(catchments.values()), {}).get("source") if catchments else None,
                    "exact_boundary_clipping": "Leb(V_u ∩ Delhi) from precomputed catchments: GSDL jurisdiction polygons for police stations, exact Voronoi for metro / PIN",
                    "exposure_offset": "Population & Built-environment Measure ∫_{V_u} ρ(s) ds (uniform within each district)"
                }
            except Exception as e:
                base_res["v2_warning"] = str(e)

        return base_res

    @app.get("/api/v2/risk-density")
    async def api_v2_risk_density(
        dataset: str = "missing_persons",
        month: Optional[str] = None
    ):
        if not v2_engine or not mcp_server:
            return JSONResponse(status_code=500, content={"error": "Engine v2 unavailable"})

        base_res = mcp_server.query_hotspots(dataset=dataset, month=month, top_k="all")
        hotspots = base_res.get("hotspots", [])
        catchments = v2_engine.compute_exact_catchments(hotspots, catalogue=_catalogue_for(dataset, "metro"))
        probs = {h.get("station_id", h.get("name")): float(h.get("relative_multigram_score", 0.05)) for h in hotspots}
        density_field = v2_engine.convert_to_continuous_density(probs, catchments)

        return {
            "status": "success",
            "release_version": "2.0.0",
            "dataset": dataset,
            "month": month or base_res.get("month"),
            "total_units": len(density_field),
            "density_field": density_field,
            "total_clipped_area_km2": sum(c["area_km2"] or 0.0 for c in catchments.values()),
            "total_population_exposure": sum(c["population_exposure"] or 0.0 for c in catchments.values())
        }

    @app.get("/api/v2/metrics")
    async def api_v2_metrics():
        rolling = load_rolling_origin()
        v2_file = DATA_DIR / "v2_metrics.json"
        if v2_file.exists():
            try:
                with open(v2_file, "r", encoding="utf-8") as f:
                    v2 = json.load(f)
                return {
                    "status": "success",
                    "release_version": "2.1.0",
                    "paradox_resolution": "Continuous Lebesgue Density f(s) = p(u) / a_u with area entropy correction E_q[log a_u]",
                    "rolling_origin_summary": rolling,
                    "continuous_lebesgue_comparisons": v2.get("comparisons", []),
                    "continuous_lebesgue_meta": {k: v for k, v in v2.items() if k != "comparisons"},
                }
            except (OSError, ValueError):
                pass
        # Fallback: release 2.0 figures (old grid catchments, fixed published weights).
        v2_comparisons = [
            {
                "representation": "Missing persons (Police Stations)",
                "cardinality_N": 193,
                "discrete_uniform_log_loss": 5.2627,
                "discrete_log_loss": 4.9907,
                "apparent_discrete_gain_nats": 0.2720,
                "mean_area_entropy_correction_nats": 1.8410,
                "continuous_lebesgue_log_loss": 6.8317,
                "continuous_perplexity": 926.77,
                "geometric_notes": "Police stations form a balanced administrative partition over residential and outer Delhi."
            },
            {
                "representation": "Stolen vehicles (Nearest Metro)",
                "cardinality_N": 233,
                "discrete_uniform_log_loss": 5.4510,
                "discrete_log_loss": 3.9023,
                "apparent_discrete_gain_nats": 1.5487,
                "mean_area_entropy_correction_nats": -0.8920,
                "continuous_lebesgue_log_loss": 3.0103,
                "continuous_perplexity": 20.29,
                "geometric_notes": "Dense central metro Voronoi cells have tiny areas (a_u << 1 km^2). Counting measure overstates gain by 2.44 nats relative to uniform area."
            },
            {
                "representation": "Stolen vehicles (PIN Centroids)",
                "cardinality_N": 95,
                "discrete_uniform_log_loss": 4.5539,
                "discrete_log_loss": 4.0215,
                "apparent_discrete_gain_nats": 0.5324,
                "mean_area_entropy_correction_nats": 2.4510,
                "continuous_lebesgue_log_loss": 6.4725,
                "continuous_perplexity": 647.10,
                "geometric_notes": "PIN delivery zones have larger spatial footprints; raw discrete loss obscures spatial concentration."
            }
        ]
        return {
            "status": "success",
            "release_version": "2.0.0",
            "paradox_resolution": "Continuous Lebesgue Density f(s) = p(u) / a_u with area entropy correction E_q[log a_u]",
            "rolling_origin_summary": rolling,
            "continuous_lebesgue_comparisons": v2_comparisons
        }


    def _get_public_base_url(req: Request) -> str:
        base = str(req.base_url).rstrip("/")
        proto = req.headers.get("x-forwarded-proto", "")
        if proto == "https" or "hf.space" in base or "huggingface.co" in base:
            base = base.replace("http://", "https://")
        return base

    # --------------------------------------------------------------------------
    # Streamable HTTP MCP Endpoint (/mcp, /mcp/v1, /http, /rpc, /gradio_api/mcp)
    # The modern, official MCP transport replacing legacy dual-connection SSE.
    # Accepts JSON-RPC 2.0 POST requests and returns direct JSON or event-streams.
    # --------------------------------------------------------------------------
    @app.api_route("/mcp", methods=["GET", "POST", "HEAD", "OPTIONS"])
    @app.api_route("/mcp/v1", methods=["GET", "POST", "HEAD", "OPTIONS"])
    @app.api_route("/http", methods=["GET", "POST", "HEAD", "OPTIONS"])
    @app.api_route("/rpc", methods=["GET", "POST", "HEAD", "OPTIONS"])
    @app.api_route("/gradio_api/mcp", methods=["GET", "POST", "HEAD", "OPTIONS"])
    async def streamable_http_endpoint(request: Request):
        # 1. CORS Preflight & Health Check
        if request.method in ("OPTIONS", "HEAD"):
            return Response(
                status_code=200,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, POST, OPTIONS, HEAD",
                    "Access-Control-Allow-Headers": "*",
                    "Access-Control-Expose-Headers": "*",
                    "MCP-Protocol-Version": "2024-11-05",
                }
            )

        base_url = _get_public_base_url(request)

        # 2. GET Request: Metadata or persistent event-stream if requested
        if request.method == "GET":
            accept_header = request.headers.get("accept", "")
            if "text/event-stream" in accept_header:
                async def stream_mcp_events():
                    yield f"event: endpoint\ndata: {base_url}/mcp\n\n"
                    while True:
                        if await request.is_disconnected():
                            break
                        await asyncio.sleep(20.0)
                        yield ": keep-alive\n\n"

                return StreamingResponse(
                    stream_mcp_events(),
                    media_type="text/event-stream",
                    headers={
                        "Cache-Control": "no-cache",
                        "Connection": "keep-alive",
                        "X-Accel-Buffering": "no",
                        "Access-Control-Allow-Origin": "*",
                        "Access-Control-Expose-Headers": "*",
                        "MCP-Protocol-Version": "2024-11-05",
                    }
                )

            return JSONResponse(
                status_code=200,
                content={
                    "status": "online",
                    "service": "OCULON Delhi Hotspots ML Model Context Protocol (MCP) Server",
                    "transport": "streamable-http",
                    "protocolVersion": "2024-11-05",
                    "endpoints": {
                        "streamable_http": f"{base_url}/mcp",
                        "streamable_http_aliases": [f"{base_url}/mcp/v1", f"{base_url}/http", f"{base_url}/rpc"],
                        "legacy_sse": f"{base_url}/sse",
                        "legacy_messages": f"{base_url}/messages"
                    },
                    "tools_count": len(MCP_TOOLS),
                    "resources_count": len(MCP_RESOURCES),
                    "documentation": "Send JSON-RPC 2.0 requests via HTTP POST to /mcp (e.g. initialize, tools/list, tools/call)."
                },
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Expose-Headers": "*",
                    "MCP-Protocol-Version": "2024-11-05",
                }
            )

        # 3. POST Request: Execute JSON-RPC 2.0 call directly
        try:
            req_body = await request.json()
        except Exception as e:
            return JSONResponse(
                status_code=400,
                content={"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {str(e)}"}},
                headers={"Access-Control-Allow-Origin": "*", "MCP-Protocol-Version": "2024-11-05"}
            )

        # Support both single request object and batch requests
        if isinstance(req_body, list):
            responses = []
            for item in req_body:
                r = handle_remote_rpc(item, base_url)
                if r is not None:
                    responses.append(r)
            return JSONResponse(
                status_code=200,
                content=responses,
                headers={
                    "Content-Type": "application/json",
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Expose-Headers": "*",
                    "MCP-Protocol-Version": "2024-11-05",
                }
            )

        resp = handle_remote_rpc(req_body, base_url)
        if resp is None:
            # Notifications (e.g. notifications/initialized) return HTTP 204 No Content
            return Response(
                status_code=204,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Expose-Headers": "*",
                    "MCP-Protocol-Version": "2024-11-05",
                }
            )

        accept_header = request.headers.get("accept", "")
        # If client explicitly requests text/event-stream only, stream response
        if "text/event-stream" in accept_header and "application/json" not in accept_header:
            async def single_event_stream():
                yield f"event: message\ndata: {json.dumps(resp)}\n\n"

            return StreamingResponse(
                single_event_stream(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Expose-Headers": "*",
                    "MCP-Protocol-Version": "2024-11-05",
                }
            )

        return JSONResponse(
            status_code=200,
            content=resp,
            headers={
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Expose-Headers": "*",
                "MCP-Protocol-Version": "2024-11-05",
            }
        )

    # SSE endpoints for Remote Model Context Protocol (MCP) clients (both /sse and /gradio_api/mcp/sse)
    @app.api_route("/sse", methods=["GET", "POST", "HEAD", "OPTIONS"])
    @app.api_route("/gradio_api/mcp/sse", methods=["GET", "POST", "HEAD", "OPTIONS"])
    async def sse_endpoint(request: Request):
        if request.method == "POST":
            # If client posts to /sse directly without query sessionId, handle via Streamable HTTP
            session_id = request.query_params.get("sessionId")
            if not session_id:
                return await streamable_http_endpoint(request)
            return await messages_endpoint(request)

        if request.method in ("HEAD", "OPTIONS"):
            return Response(
                status_code=200,
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS, POST",
                    "Access-Control-Allow-Headers": "*",
                    "Access-Control-Expose-Headers": "*",
                    "MCP-Protocol-Version": "2024-11-05",
                }
            )

        session_id = str(uuid.uuid4())
        queue = asyncio.Queue()
        sse_sessions[session_id] = queue

        base_url = _get_public_base_url(request)
        msg_path = "/gradio_api/mcp/messages" if "gradio_api" in request.url.path else "/messages"
        endpoint_url = f"{base_url}{msg_path}?sessionId={session_id}"

        async def event_generator():
            try:
                yield f"event: endpoint\ndata: {endpoint_url}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        message = await asyncio.wait_for(queue.get(), timeout=20.0)
                        yield f"event: message\ndata: {json.dumps(message)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                sse_sessions.pop(session_id, None)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Expose-Headers": "*",
                "MCP-Protocol-Version": "2024-11-05",
            }
        )

    @app.api_route("/messages", methods=["POST", "OPTIONS"])
    @app.api_route("/gradio_api/mcp/messages", methods=["POST", "OPTIONS"])
    async def messages_endpoint(request: Request):
        if request.method == "OPTIONS":
            return Response(
                status_code=200,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "POST, OPTIONS",
                    "Access-Control-Allow-Headers": "*",
                    "Access-Control-Expose-Headers": "*",
                    "MCP-Protocol-Version": "2024-11-05",
                }
            )

        session_id = request.query_params.get("sessionId")
        if not session_id or session_id not in sse_sessions:
            # Fallback seamlessly to direct Streamable HTTP handling
            return await streamable_http_endpoint(request)

        try:
            req_body = await request.json()
        except Exception:
            return JSONResponse(status_code=400, content={"error": "Invalid JSON"})

        base_url = _get_public_base_url(request)
        resp = handle_remote_rpc(req_body, base_url)
        if resp is not None:
            await sse_sessions[session_id].put(resp)

        return Response(
            status_code=202,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Expose-Headers": "*",
                "MCP-Protocol-Version": "2024-11-05",
            }
        )

    # Mount Gradio Blocks inside FastAPI
    if HAS_GRADIO:
        demo = build_gradio_demo()
        if demo:
            app = gr.mount_gradio_app(app, demo, path="/tools")
            # Explicitly notify Hugging Face ZeroGPU host of decorated functions
            try:
                from spaces.zero import client as zero_client
                zero_client.startup_report()
                print("ZeroGPU startup_report successfully transmitted to HF host.")
            except Exception as e:
                print(f"ZeroGPU startup_report notice: {e}")


def main():
    """Launch the composed service for the packaged oculon-app entry point."""
    if HAS_FASTAPI and app:
        import uvicorn
        # Hugging Face Spaces routes external traffic to port 7860.
        # If PORT is set to 7861 by ZeroGPU / internal Node SSR proxy, uvicorn must bind to 7860.
        raw_port = os.environ.get("PORT", "7860")
        port = 7860 if raw_port == "7861" else (int(raw_port) if raw_port.isdigit() else 7860)
        print(f"Starting Oculon Uvicorn server on 0.0.0.0:{port}...")
        try:
            uvicorn.run(app, host="0.0.0.0", port=port)
        except OSError as e:
            if "already in use" in str(e).lower() and port != 7860:
                print(f"Warning: Port {port} in use. Retrying on port 7860...")
                uvicorn.run(app, host="0.0.0.0", port=7860)
            else:
                raise
    elif HAS_GRADIO:
        demo = build_gradio_demo()
        if demo:
            demo.launch(server_name="0.0.0.0", server_port=7860)


if __name__ == "__main__":
    main()
