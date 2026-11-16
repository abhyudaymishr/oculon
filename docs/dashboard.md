# Model collection and first-visit guide

The opening page is a shared dashboard for the Python service and static Pages portal. It provides a first-visit guide, a replay button, six selectable model cards, per-model change notes, paired benchmark results, and the existing published map. Model, dataset and evidence horizon are preserved in the URL.

Four models use the existing forecast API: original multigram (`published`), learned multigram (`learned`), hurdle NB (`hurdle_nb`) and decay shares with a city total (`exp_decay`). Gaussian and USS are research results only. Their cards provide benchmark evidence and explicitly disable live inference. Live results display the returned model, history cutoff, mode and warnings, including engine fallbacks. The map is always labeled as the published layers.

The guide is shown once per browser and origin, using versioned `localStorage` keys. Completion, Skip and Escape dismiss it; Quick guide replays it. Storage failures do not prevent using the app. Exported direct map links have their own contextual guide. Embedded maps defer onboarding to the parent dashboard.

## Source and build

- `src/oculon/web/index.html`: semantic page structure.
- `src/oculon/web/assets/dashboard.css`: responsive visual design and reduced-motion support.
- `src/oculon/web/assets/dashboard.js`: composition root that connects the application to browser ports and the view.
- `src/oculon/web/assets/dashboard-domain.js`: catalogue validation, immutable selections, model eligibility, metric direction, request creation and response normalization. No browser or network dependency.
- `src/oculon/web/assets/dashboard-services.js`: application state, subscriptions, catalogue loading, cancellation, request deadlines and stale-response protection. Takes repository and forecast gateway ports.
- `src/oculon/web/assets/dashboard-adapters.js`: HTTP, storage, URL state, map links and download implementations.
- `src/oculon/web/assets/dashboard-view.js`: DOM rendering, display text, formatting, accessibility focus and event binding. Takes commands from the application; never calls HTTP or storage.
- `src/oculon/web/assets/onboarding-service.js`: the shared first-visit, dismissal, completion and replay rules used by the dashboard and direct-map navigator.
- `src/oculon/web/assets/explorer-domain.js`: map place indexing, month/method selection, filtering, sorting and score provenance. Does not import Leaflet or access the DOM.
- `src/oculon/ui/gradio_dashboard.py`: the Gradio presentation adapter with injected record and forecast services.
- `src/oculon/services/forecasting.py`: immutable validated forecast request and inference orchestration shared by REST, remote MCP and Gradio. It imports no UI or transport framework.
- `scripts/build_model_catalogue.py`: aggregate catalogue from saved configuration and research results. It does not read or publish individual records or training coefficients.
- `scripts/sync_dashboard.py`: synchronizes dashboard assets and service copies; embeds the maintained map runtime and navigator without changing the saved forecast payload.
- `scripts/build_pages_site.py`: synchronizes and builds `dist_pages/` for the existing Pages workflow.

Run `python3 scripts/build_pages_site.py` after dashboard changes. The backend serves the gallery at `/` and `/dashboard`, assets at `/assets`, maps at `/maps`, and the advanced Gradio interface at `/tools/`. API and explicitly declared MCP endpoints retain their paths. Gradio-generated client routes now live under `/tools/`.

The catalogue identifies the saved evidence vintage and original source extract dates. It shows historical snapshots, not a live data-feed claim. Every delta uses its own paired experiment; absolute scores from the publication comparison and November 6 research rerun must not be joined into a single leaderboard. Missing three-month multigram comparisons are shown as unavailable. The small USS regression for one-month missing-person count scores is retained.

## Dependency boundaries

| Layer | Owns | Depends on |
| --- | --- | --- |
| Domain | Model rules, paired comparisons, validated requests, map search | Plain input data |
| Application | State transitions, inference lifecycle, first-visit policy | Domain functions and injected ports |
| Infrastructure adapters | HTTP, browser storage, URLs, inference-engine calls | Port contracts |
| Presentation | HTML, CSS, DOM/Gradio widgets, formatting, focus | Application commands and read-only state |
| Composition | Connects the concrete implementations | The layers above |

Changing layout or visual styling does not require changing forecast policy. Swapping the API implementation does not require changing the view. Business rules run under Node/Python without a browser or UI framework. Source copies under `hf_space` and generated Pages files are deployment outputs; edit `src/oculon` and run the build to synchronize them.

Forecast requests are now validated in the shared Python service. The HTTP adapter returns 400 for malformed JSON, 422 for unsupported models/datasets, invalid months or limits, and 503 when the inference engine is unavailable. Research-only models cannot silently fall through to a production model. Existing aliases for learned multigram and unlimited results remain supported. HTTP inference runs in the worker thread pool rather than blocking the asynchronous route.

The map search adapter now queries the selected month, distinguishes forecast/predicted/observed/reference results, and does not manufacture model scores or risk categories for reference places. Spatial search rules live in `explorer-domain.js`; SVG/Leaflet interaction stays in the rendering adapter.

## Verification

Run `.venv/bin/python -m unittest discover -s tests -p test_dashboard.py -v` for source-evidence parity, explicit research availability, regression retention, forecast-data preservation, repeat-build stability, map JavaScript syntax, route availability and all four forecast model selections.

Run `node --test tests/dashboard_interactions.test.cjs tests/dashboard_services.test.cjs` for first-visit behavior, UI interactions and browser-independent rules, including concurrent requests, cancelled requests, timeouts, retries and map score provenance. The interaction tests use DOM test doubles; they do not substitute for visual browser QA.

Run `.venv/bin/python -m unittest discover -s tests -p test_forecast_service.py -v` for validated requests, service independence, error responses and shared delegation from REST, remote MCP and Gradio.

The main explorer runtime was truncated in the scanned working tree. Its complete UI functions were recovered from the preserved published map, placed in `assets/explorer-runtime.js`, and re-embedded while retaining the current `const D` forecast payload. A temporal-only mobile branch also clears stale spatial markers. The frozen published HTML is not edited.

## Visual browser verification — 2026-11-16

Verified the running local service in the in-app browser at a 1280 × 900 desktop viewport and a 390 × 844 phone viewport. These are responsive browser checks, not tests on physical mobile devices or a cross-browser certification.

| Flow | Observed result |
| --- | --- |
| Fresh origin | Welcome guide opened automatically; all four steps, Back, completion, replay and Escape worked. Completion remained dismissed after reload. |
| Model collection | All six cards selected the corresponding model, three change notes and paired evidence. Available filter showed four models; research filter showed two. |
| Research eligibility | Gaussian and USS disabled live inference. The small USS missing-persons regression remained visible. |
| Missing benchmark | Learned multigram at three months displayed an evidence gap and disabled export. |
| Live inference | Original multigram, learned multigram, hurdle NB and exp_decay each returned ten rows and the correct engine name through the dashboard. |
| Dataset evidence | All four spatial representations updated their three-month comparisons. |
| Vehicle counts | PIN forecasts displayed the engine's unreliable-total warning. |
| Maps | PIN route loaded correctly with visible street tiles and markers. Search returned reference places without invented model scores. Mobile reports cleared spatial markers and displayed temporal-only status. |
| Full screen | Opened the standalone map. Changing to July 2026 updated both the month label and results. Its contextual guide replayed correctly. |
| Export | Expanded Source & evaluation notes, downloaded JSON, and verified its selected model/dataset and two evidence metrics. |
| Advanced tools | Gradio overflow navigation opened the prediction panel; its forecast callback returned a table for October 2026. |
| Phone layout | Page width matched the 390 px viewport; embedded map width matched its 341 px viewport. No horizontal overflow. Guide fit on screen. |

The browser found an `Illegal invocation` error missed by the original test doubles: native timer functions were invoked as methods of the injected timer object. The browser adapter now preserves the host receiver for timers and fetch; application defaults use wrappers. All four live model requests were rerun successfully, and browser console checks after the fix contained no errors. The regression suite now includes host-receiver assertions.

Local verification screenshots are in `reports/ui_verification_2026_11_16/`. The temporary viewport override was reset. Production hosting was not changed.
