"""Gradio presentation only; record and forecast services are injected."""
import json

from ..services.forecasting import ForecastInputError, ForecastUnavailableError

MAP_OPTIONS = {
    "Unified 4-Dataset Spatiotemporal Explorer": "four_dataset_hotspot_explorer.html",
    "Stolen Vehicles Map (Metro & PIN)": "stolen_vehicles_map.html",
    "Missing Persons Map (Station Proxies)": "missing_persons_map.html",
    "Missing Mobiles & Unidentified Bodies": "mobiles_and_bodies_map.html"
}


class GradioDashboard:
    def __init__(self, gradio, records, forecasts):
        self.gradio = gradio
        self.records = records
        self.forecasts = forecasts

    def get_map_iframe(self, selected_label: str) -> str:
        filename = MAP_OPTIONS.get(selected_label, "four_dataset_hotspot_explorer.html")
        map_url = f"/maps/{filename}"
        pages_url = f"https://tesseractthou-code.github.io/tessracting-oculon/maps/{filename}"
        return f"""
        <div style="margin-bottom: 12px; display: flex; align-items: center; justify-content: space-between; background: #f8fafc; padding: 12px 16px; border-radius: 8px; border: 1px solid #e2e8f0; flex-wrap: wrap; gap: 8px;">
            <span style="font-weight: 600; color: #1e293b;">Active Map: <code style="color: #2563eb;">{filename}</code></span>
            <div style="display: flex; gap: 8px; align-items: center;">
                <a href="{pages_url}" target="_blank" style="display: inline-flex; align-items: center; gap: 6px; background-color: #0f172a; color: white; text-decoration: none; font-weight: 600; padding: 8px 14px; border-radius: 6px; font-size: 13px; border: 1px solid #334155; transition: background-color 0.2s;" onmouseover="this.style.backgroundColor='#1e293b'" onmouseout="this.style.backgroundColor='#0f172a'">
                    🌐 GitHub Pages Mirror &rarr;
                </a>
                <a href="{map_url}" target="_blank" style="display: inline-flex; align-items: center; gap: 6px; background-color: #2563eb; color: white; text-decoration: none; font-weight: 600; padding: 8px 16px; border-radius: 6px; font-size: 14px; transition: background-color 0.2s;" onmouseover="this.style.backgroundColor='#1d4ed8'" onmouseout="this.style.backgroundColor='#2563eb'">
                    Open Fullscreen &rarr;
                </a>
            </div>
        </div>
        <iframe src="{map_url}" style="width: 100%; height: 780px; border: 1px solid #cbd5e1; border-radius: 8px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);" title="Delhi Hotspots Map"></iframe>
        """

    def search_hotspots(self,
        dataset: str,
        month: str,
        query_text: str,
        limit_count: int = 25,
        fetch_all: bool = False,
        data_type: str = "hotspots",
        district_filter: str = ""
    ):
        if not self.records:
            return "MCP server not initialized", [], "{}", ""

        eff_limit = "all" if fetch_all else int(limit_count)
        res = self.records.fetch_dataset_records(
            dataset=dataset if dataset != "All Datasets" else "all",
            data_type=data_type,
            month=month if month != "All Months" else None,
            limit=eff_limit,
            filter_district=district_filter if district_filter.strip() else None,
            filter_station=query_text if query_text.strip() else None
        )

        table_data = []
        csv_rows = []

        if data_type == "all_units":
            units = res.get("units", [])
            headers = ["Unit ID", "Name", "District", "Latitude", "Longitude", "Unit Type"]
            csv_rows.append(",".join(headers))
            for u in units:
                row = [
                    str(u.get("unit_id", "")),
                    str(u.get("name", "")),
                    str(u.get("district", "N/A")),
                    str(u.get("latitude", "")),
                    str(u.get("longitude", "")),
                    str(u.get("unit_type", ""))
                ]
                table_data.append(row)
                csv_rows.append('"' + '","'.join(row) + '"')
            tot = res.get('total_matching_units', len(units))
            summary_md = f"### Fetched **{len(units)}** of **{tot}** Monitored Units (Dataset: {dataset})"

        elif data_type == "monthly_timeline":
            timeline = res.get("timeline", [])
            headers = ["Dataset", "Month", "Train Events", "Test Events", "Total Events", "Split"]
            csv_rows.append(",".join(headers))
            for t in timeline:
                row = [
                    str(t.get("dataset", "")),
                    str(t.get("month", "")),
                    str(t.get("train_events", 0)),
                    str(t.get("test_events", 0)),
                    str(t.get("total_events", 0)),
                    str(t.get("split", "observed"))
                ]
                table_data.append(row)
                csv_rows.append('"' + '","'.join(row) + '"')
            summary_md = f"### Fetched **{len(timeline)}** Monthly Observations (Dataset: {dataset})"

        elif data_type == "station_records":
            stations = res.get("stations", [])
            headers = ["Station ID", "Name", "District", "Total Events", "Active Months", "First Seen", "Last Seen"]
            csv_rows.append(",".join(headers))
            for s in stations:
                row = [
                    str(s.get("station_id", "")),
                    str(s.get("name", "")),
                    str(s.get("district", "N/A")),
                    str(s.get("total_events", 0)),
                    str(s.get("active_months", 0)),
                    str(s.get("first_seen", "")),
                    str(s.get("last_seen", ""))
                ]
                table_data.append(row)
                csv_rows.append('"' + '","'.join(row) + '"')
            summary_md = f"### Fetched **{len(stations)}** Station Records (Dataset: {dataset})"

        else:
            # Default: hotspots predictions
            hotspots = res.get("hotspots", [])
            headers = ["Rank", "Location Proxy", "District", "Spatial Basis", "Model Score", "Incidents", "Classification"]
            csv_rows.append(",".join(headers))
            for r in hotspots:
                score_val = r.get("relative_multigram_score")
                score_str = f"{float(score_val):.6f}" if score_val else "N/A"
                row = [
                    str(r.get("rank") or "N/A"),
                    str(r.get("name") or r.get("station_id")),
                    str(r.get("district") or "N/A"),
                    str(r.get("spatial_representation") or "proxy"),
                    score_str,
                    str(r.get("incident_count", 0)),
                    str(r.get("classification") or "forecast")
                ]
                table_data.append(row)
                csv_rows.append('"' + '","'.join(row) + '"')

            related = res.get("related_independent_analysis", {})
            summary_md = f"### Found **{len(hotspots)}** Hotspot Locations for **{res.get('target_month', month)}** ({res.get('dataset', dataset)})"
            if related and "citywide_monthly_events" in related:
                summary_md += f"\n- **Citywide Total Events**: {related.get('citywide_monthly_events', 'N/A'):,} (Ratio vs 12m Median: {related.get('volume_vs_median_ratio', 'N/A')}x)"
                summary_md += f"\n- **Hotspot Entropy**: {related.get('predictive_entropy_nats', 'N/A')} nats &bull; **Effective Dispersion**: {related.get('effective_hotspot_dispersion_units', 'N/A')} units"

        related_json = json.dumps(res.get("related_independent_analysis", res), indent=2)
        csv_text = "\n".join(csv_rows)
        return summary_md, table_data, related_json, csv_text

    def run_live_prediction(self, dataset: str, target_month: str, top_k: int, evaluate_all: bool = False, model: str = "auto"):
        try:
            res = self.forecasts.predict({"dataset": dataset, "target_month": target_month,
                                          "top_k": "all" if evaluate_all else top_k, "model": model})
        except (ForecastInputError, ForecastUnavailableError) as error:
            return f"### Error: {error}", []
        if res.get("status") != "success":
            return f"### Error: {res.get('message')}", []

        hotspots = res.get("hotspots", [])
        table = []
        for h in hotspots:
            table.append([
                str(h.get("rank")),
                h.get("name"),
                h.get("district", "N/A"),
                f"{float(h.get('relative_multigram_score', 0)):.6f}",
                f"{h.get('latitude', '')}, {h.get('longitude', '')}",
                h.get("spatial_representation")
            ])

        user_lim = "All" if evaluate_all else str(top_k)
        summary = f"### Live On-The-Fly Forecast for **{target_month}** ({dataset})\n"
        summary += f"- **Candidate Units Evaluated**: **{len(hotspots)}** stations (User limit: `{user_lim}`)\n"
        summary += f"- **History Used**: {res.get('history_events_used', 'N/A'):,} dated records up to `{res.get('history_cutoff_date')}`\n"
        summary += f"- **Predictive Perplexity**: **{res.get('predictive_perplexity')}** (Entropy: {res.get('predictive_entropy_nats')} nats)\n"
        summary += f"- **Ranking Model**: {res.get('model_variant')}\n"
        mode = res.get("forecast_mode", "forecast")
        mode_text = {"forecast": "forecast (made without any data from the target month)",
                     "backtest_checkpoint": "back-test: parameters fitted only on months before the target",
                     "retrospective_in_sample": "retrospective, in-sample: the model was fitted on data that includes this month"}
        summary += f"- **Mode**: {mode_text.get(mode, mode)}\n"
        for w in res.get("warnings") or []:
            summary += f"- **Note**: {w}\n"
        if res.get("expected_total_count") is not None:
            info = res.get("count_model_info") or {}
            label = info.get("variant_label") or "hurdle negative binomial"
            tot = info.get("total") or {}
            band = (f"; 80% range {tot['lower80']:,.0f}-{tot['upper80']:,.0f}" if tot.get("lower80") is not None else "")
            summary += (f"- **Expected Citywide Count** ({label}): **{res.get('expected_total_count'):,}**{band} "
                        f"(last complete month used: {info.get('last_valid_month', 'N/A')})\n")
            if info.get("totals_reliable") is False:
                summary += "- **Caution**: city totals for this dataset are unreliable; use the ranking, treat counts as indicative\n"
        return summary, table

    def get_evaluation_tables(self):
        baseline_rows = [
            ["Missing persons", "83,388 / 20,847", "0.395", "3.21 km", "Police-station reporting proxy (210 units)"],
            ["Unidentified bodies", "7,914 / 1,978", "0.446", "2.69 km", "Police-station reference proxy (210 units)"],
            ["Stolen vehicles (Metro)", "21,082 / 5,270", "0.450", "4.82 km", "Nearest metro station (259 units)"],
            ["Stolen vehicles (PIN)", "21,082 / 5,270", "0.372", "6.24 km", "Postal PIN centroid (98 units)"],
            ["Missing mobiles", "1,282 / 320", "N/A", "N/A", "Virtual eTheft station (non-spatial)"]
        ]

        rolling_rows = [
            ["Missing persons (Baseline)", "27 (2024-06 to 2026-08)", "0.9210", "0.5234", "0.5372", "4.9907", "146.70", "1.23 km"],
            ["Missing persons (Pure Temporal)", "27 (2024-06 to 2026-08)", "0.9369", "0.6191", "0.6684", "4.9432", "140.21", "0.88 km"],
            ["Unidentified bodies", "11 (2025-10 to 2026-08)", "0.9628", "0.5169", "0.5493", "4.7368", "117.02", "2.10 km"],
            ["Stolen vehicles (PIN)", "17 (2025-04 to 2026-08)", "0.9436", "0.5727", "0.6354", "4.0215", "55.96", "2.00 km"],
            ["Stolen vehicles (Metro)", "17 (2025-04 to 2026-08)", "0.9777", "0.5149", "0.6436", "3.9023", "49.15", "1.69 km"],
            # Rebuilt evaluation (reports/horizon_evaluation): F1 and AP use a hotspot set of fixed size k
            # (10% of the catalogue, set before the month); h-month-ahead forecasts use data before m - h + 1.
            ["Missing persons: learned multigram, 1-month ahead, k=21", "27 (2024-05 to 2026-07)", "0.9319", "0.6367", "0.6845", "4.9434", "140.24", "0.86 km"],
            ["Missing persons: hurdle NB (published until 2026-10-28), 1-month ahead, k=21", "27 (2024-05 to 2026-07)", "0.9393", "0.6649", "0.7216", "4.9381", "139.50", "0.82 km"],
            ["Missing persons: learned multigram, 3-month ahead, k=21", "27 (2024-05 to 2026-07)", "0.9319", "0.6279", "0.6653", "4.9534", "141.66", "0.89 km"],
            ["Missing persons: hurdle NB (published until 2026-10-28), 3-month ahead, k=21", "27 (2024-05 to 2026-07)", "0.9309", "0.6349", "0.6807", "4.9515", "141.38", "0.89 km"],
            ["Unidentified bodies: learned multigram, 1-month ahead, k=21", "11 (2025-10 to 2026-08)", "0.9688", "0.5801", "0.6419", "4.6584", "105.47", "1.91 km"],
            ["Stolen vehicles PIN: learned multigram, 1-month ahead, k=10", "17 (2025-03 to 2026-07)", "0.9520", "0.6765", "0.7682", "3.9795", "53.49", "1.44 km"],
            ["Stolen vehicles metro: learned multigram, 1-month ahead, k=26", "17 (2025-03 to 2026-07)", "0.9827", "0.8054", "0.8925", "3.8331", "46.20", "1.23 km"],
            # Published ranker since 2026-10-29 (v3 paper Section VIII.B; reports/total_share, reports/candidates)
            ["Missing persons: exp_decay (published), 1-month ahead, k=21", "27 (2024-05 to 2026-07)", "0.9390", "0.6684", "0.7251", "4.9366", "139.30", "0.80 km"],
            ["Missing persons: exp_decay (published), 3-month ahead, k=21", "27 (2024-05 to 2026-07)", "0.9309", "0.6332", "0.6763", "4.9485", "140.96", "0.85 km"],
            ["Unidentified bodies: exp_decay + May-June heat step (published), 1-month ahead, k=21", "11 (2025-10 to 2026-08)", "0.9688", "0.5714", "0.6448", "4.6563", "105.25", "1.92 km"],
            ["Unidentified bodies: exp_decay + May-June heat step (published), 3-month ahead, k=21", "11 (2025-10 to 2026-08)", "0.9671", "0.5714", "0.6404", "4.6585", "105.48", "1.93 km"],
            ["Stolen vehicles PIN: exp_decay (published), 1-month ahead, k=10", "17 (2025-03 to 2026-07)", "0.9520", "0.6941", "0.7700", "3.9756", "53.28", "1.43 km"],
            ["Stolen vehicles PIN: exp_decay (published), 3-month ahead, k=10", "17 (2025-03 to 2026-07)", "0.9496", "0.6824", "0.7651", "3.9791", "53.47", "1.44 km"],
            ["Stolen vehicles metro: exp_decay (published), 1-month ahead, k=26", "17 (2025-03 to 2026-07)", "0.9818", "0.8009", "0.8918", "3.8322", "46.16", "1.22 km"],
            ["Stolen vehicles metro: exp_decay (published), 3-month ahead, k=26", "17 (2025-03 to 2026-07)", "0.9823", "0.8032", "0.8907", "3.8337", "46.23", "1.23 km"]
        ]

        return baseline_rows, rolling_rows

    def build_gradio_demo(self):
        gr = self.gradio
        if gr is None:
            return None

        with gr.Blocks(title="Oculon - Delhi Hotspots ML Explorer & MCP Server", theme=gr.themes.Soft(primary_hue="blue")) as demo:
            gr.HTML('<a href="/" style="display:inline-block;padding:12px 0;color:#2458d3">← Model collection, progress & quick guide</a>')
            gr.HTML("""
            <div style="background: linear-gradient(135deg, #1e3a8a 0%, #0f172a 100%); color: white; padding: 24px; border-radius: 12px; margin-bottom: 20px;">
                <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
                    <div>
                        <h1 style="margin: 0; font-size: 28px; font-weight: 700; color: #f8fafc;">Oculon: Delhi Hotspots ML Explorer</h1>
                        <p style="margin: 6px 0 0 0; color: #94a3b8; font-size: 15px;">
                            Spatiotemporal crime & safety forecasting &bull; Completely user-controlled queries across all 4 datasets &bull; Hugging Face Space: <code>AbhyudayMishr/Oculon</code>
                        </p>
                    </div>
                    <div style="display: flex; gap: 8px;">
                        <span style="background: #2563eb; color: white; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 9999px;">Gradio UI</span>
                        <span style="background: #10b981; color: white; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 9999px;">Universal Dataset MCP</span>
                        <span style="background: #f59e0b; color: white; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 9999px;">Live Model Running</span>
                    </div>
                </div>
                <div style="display: flex; gap: 16px; margin-top: 14px; flex-wrap: wrap; font-size: 13px; color: #cbd5e1;">
                    <span><b>Missing Persons</b>: 104,235 events &bull; 210 Stations &bull; 136 Months</span>
                    <span><b>Unidentified Bodies</b>: 9,892 events &bull; 210 Stations &bull; 53 Months</span>
                    <span><b>Stolen Vehicles</b>: 26,352 events &bull; 259 Metro / 98 PIN &bull; 83 Months</span>
                    <span><b>Missing Mobiles</b>: 1,602 events &bull; Virtual eTheft &bull; 9 Months</span>
                </div>
            </div>
            """)

            with gr.Tabs():
                # TAB 1: MAP EXPLORER
                with gr.TabItem("Interactive Hotspots Map", id="tab_map"):
                    with gr.Row():
                        map_selector = gr.Radio(
                            choices=list(MAP_OPTIONS.keys()),
                            value="Unified 4-Dataset Spatiotemporal Explorer",
                            label="Choose Interactive Map Visualization",
                            interactive=True
                        )

                    map_frame = gr.HTML(value=self.get_map_iframe("Unified 4-Dataset Spatiotemporal Explorer"))
                    map_selector.change(fn=self.get_map_iframe, inputs=[map_selector], outputs=[map_frame])

                # TAB 2: QUERY HOTSPOTS (USER-CONTROLLED QUANTITY & KIND)
                with gr.TabItem("Complete Dataset Hotspots Query", id="tab_query"):
                    gr.Markdown("""
                    ### Flexible User-Controlled Query Engine
                    Select **what kind of data** you need and **how much data** to return (any count or the complete dataset).
                    Runs automatic independent related analysis across multi-year history.
                    """)
                    with gr.Row():
                        dataset_dropdown = gr.Dropdown(
                            choices=["All Datasets", "Missing persons", "Unidentified bodies", "Stolen vehicles", "Missing mobiles"],
                            value="Missing persons",
                            label="1. Dataset"
                        )
                        data_type_dropdown = gr.Dropdown(
                            choices=["hotspots", "all_units", "monthly_timeline", "station_records"],
                            value="hotspots",
                            label="2. Data Type"
                        )
                        month_dropdown = gr.Dropdown(
                            choices=["2026-10", "2026-09", "2026-08", "2025-06", "2025-01", "2024-11", "2024-06", "All Months"],
                            value="2026-10",
                            label="3. Month Filter"
                        )

                    with gr.Row():
                        query_input = gr.Textbox(
                            value="",
                            label="Station Search / Keyword Filter",
                            placeholder="e.g. Bawana, Kashmere Gate, Rohini, Kapashera"
                        )
                        district_input = gr.Textbox(
                            value="",
                            label="District Filter",
                            placeholder="e.g. North, South East, Dwarka, Central"
                        )
                        limit_slider = gr.Slider(
                            minimum=1,
                            maximum=259,
                            value=25,
                            step=1,
                            label="Number of Records to Return"
                        )
                        all_chk = gr.Checkbox(
                            value=False,
                            label="Fetch Complete Dataset (All Records, No Cap)"
                        )

                    search_btn = gr.Button("Execute User-Controlled Query", variant="primary")

                    query_summary = gr.Markdown("### Click 'Execute User-Controlled Query' to view records.")
                    results_table = gr.Dataframe(
                        headers=["Col 1", "Col 2", "Col 3", "Col 4", "Col 5", "Col 6", "Col 7"],
                        interactive=False
                    )

                    with gr.Accordion("Raw CSV Export & Independent Intelligence", open=False):
                        csv_export_box = gr.Textbox(label="Direct CSV Output (Copyable / Exportable)", lines=5)
                        related_output = gr.Code(language="json", label="Independent Related Intelligence")

                    search_btn.click(
                        fn=self.search_hotspots,
                        inputs=[dataset_dropdown, month_dropdown, query_input, limit_slider, all_chk, data_type_dropdown, district_input],
                        outputs=[query_summary, results_table, related_output, csv_export_box]
                    )

                # TAB 3: LIVE MODEL INFERENCE
                with gr.TabItem("Live Model Prediction Engine", id="tab_live"):
                    gr.Markdown("""
                    ### Dynamic On-The-Fly Model Execution
                    Run the published ranking model (exp_decay shares; city total x shares for expected counts) dynamically for **any month** using the complete historical event stream.
                    Evaluate any custom count of units or all 210 candidate police stations.
                    """)
                    with gr.Row():
                        live_ds = gr.Dropdown(
                            choices=["missing_persons", "unidentified_bodies", "stolen_vehicles"],
                            value="missing_persons",
                            label="Target Dataset"
                        )
                        live_model = gr.Dropdown(
                            choices=[("Published choice", "auto"), ("Decay + city total", "exp_decay"),
                                     ("Learned multigram", "learned"), ("Original multigram", "published"),
                                     ("Hurdle negative binomial", "hurdle_nb")],
                            value="auto", label="Forecast model"
                        )
                        live_month = gr.Textbox(
                            value="2026-11",
                            label="Target Forecast Month (YYYY-MM)"
                        )
                        live_k = gr.Slider(minimum=1, maximum=210, value=25, step=1, label="Ranked Units to Evaluate")
                        live_all = gr.Checkbox(value=False, label="Evaluate All Candidate Spatial Units (Full Universe)")
                        predict_btn = gr.Button("Run Live Model Forecast", variant="primary")

                    live_summary = gr.Markdown("### Choose parameters and click 'Run Live Model Forecast'.")
                    live_table = gr.Dataframe(
                        headers=["Rank", "Station Name", "District", "Probability Score", "Coordinates", "Spatial Basis"],
                        interactive=False
                    )

                    predict_btn.click(
                        fn=self.run_live_prediction,
                        inputs=[live_ds, live_month, live_k, live_all, live_model],
                        outputs=[live_summary, live_table]
                    )

                # TAB 4: MODEL EVALUATION & METHODOLOGY
                with gr.TabItem("Evaluation & Methodology", id="tab_eval"):
                    gr.Markdown("""
                    ### Dual Evaluation & Oracle Perplexity Framework
                    The Delhi Hotspots ML system is evaluated on two rigorous, independent benchmarks:
                    1. **Preserved Baseline (80/20 Random Holdout)**: Historical holdout evaluation.
                    2. **Strict Forward-Time (Expanding-Window Rolling Origin)**: Reserves the latest 20% of complete calendar months, strictly forecasting each test month using only past events.
                    3. **Theoretical Oracle Floor**: Evaluated at **125.82** perplexity across 27 holdout months.
                    """)

                    gr.Markdown("#### 1. Preserved 80/20 Holdout Baseline")
                    base_rows, roll_rows = self.get_evaluation_tables()
                    gr.Dataframe(
                        headers=["Dataset", "80/20 Split (Train/Test)", "Holdout F1", "Mean Miss Distance", "Spatial Basis"],
                        value=base_rows,
                        interactive=False
                    )

                    gr.Markdown("#### 2. Forward-Time Rolling-Origin Evaluation (27 Complete Test Months)")
                    gr.Dataframe(
                        headers=["Dataset Representation", "Test Window", "Accuracy", "F1 (top 10%; fixed k in rows that name k)", "Avg Precision (fixed k where named)", "Log Loss", "Perplexity", "Wasserstein W1"],
                        value=roll_rows,
                        interactive=False
                    )

                # TAB 5: MCP SERVER CONNECTION & APIS
                with gr.TabItem("Model Context Protocol (MCP) Setup", id="tab_mcp"):
                    gr.Markdown("""
                    ### Connect AI Agents to Delhi Hotspots ML via MCP

                    This Hugging Face Space functions as a **complete remote MCP Server** that can run independent related queries and live model inference on the complete datasets.

                    #### 1. Claude Desktop Configuration
                    Supports both **Streamable HTTP** (recommended, modern MCP specification) and legacy SSE:

                    **Option A: Streamable HTTP via `mcp-remote` (Recommended)**
                    ```json
                    {
                      "mcpServers": {
                        "oculon_delhi_hotspots": {
                          "command": "npx",
                          "args": [
                            "-y",
                            "mcp-remote",
                            "https://abhyudaymishr-oculon.hf.space/mcp",
                            "--transport",
                            "http-only"
                          ]
                        }
                      }
                    }
                    ```

                    **Option B: Claude Remote Connector (Streamable HTTP)**
                    Under Claude Desktop Connectors -> Advanced -> Transport: Select **Streamable HTTP**, URL:
                    `https://abhyudaymishr-oculon.hf.space/mcp`

                    **Option C: Legacy SSE Transport**
                    `https://abhyudaymishr-oculon.hf.space/sse`

                    #### 2. Available Universal MCP Tools
                    - `fetch_dataset_records(dataset, data_type, month, limit, offset, filter_district, filter_station)`: Completely user-controlled fetching (any limit or 'all') for any data type.
                    - `query_hotspots(dataset, month, query_text, top_k)`: Query complete datasets with user-chosen top_k.
                    - `predict_hotspots(dataset, target_month, top_k)`: Run live model prediction on-the-fly for any month.
                    - `query_dataset_analytics(dataset, query_type, entity_name, limit)`: Historical longitudinal aggregations.
                    - `get_hotspot_map(map_type)`: Direct URLs to interactive Leaflet hotspot maps.
                    - `get_model_metrics(dataset, evaluation_type)`: Dual-evaluation benchmarks and oracle perplexity floor.

                    #### 3. Programmatic REST API
                    - `GET /api/hotspots?dataset=missing_persons&top_k=50`
                    - `GET /api/fetch_records?dataset=stolen_vehicles&data_type=all_units&limit=all`
                    - `POST /api/query_hotspots` (body: `{"dataset": "unidentified_bodies", "top_k": "all"}`)
                    - `POST /api/fetch_records` (body: `{"dataset": "missing_persons", "data_type": "monthly_timeline", "limit": "all"}`)
                    - `POST /api/predict_hotspots` (body: `{"dataset": "missing_persons", "target_month": "2026-12", "top_k": 210}`)
                    """)

        return demo

