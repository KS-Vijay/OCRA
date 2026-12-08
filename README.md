# ORCA-Agents

**Multi-Agent Geospatial Reasoning & Conversational Marine Advisory Platform for Indian Coastal Waters**

ORCA-Agents combines a **LangGraph** multi-agent pipeline, a **Marine Spatial-Geospatial Modeling Knowledge Graph (S-GMKG)**, live satellite Earth Observation (EO) & marine weather feeds, hard vessel-class safety guardrails, and an installable **Leaflet Progressive Web App (PWA)** to deliver verifiable fishing-zone, hazard, tidal, and safe-navigation advisories across Indian coastal sectors in 10 languages.

> **Advisory Disclaimer:** ORCA-Agents is an **advisory-only decision-support system**. Always verify official **INCOIS** ([incois.gov.in](https://incois.gov.in)) Potential Fishing Zone bulletins / ocean alerts and **IMD** ([mausam.imd.gov.in](https://mausam.imd.gov.in)) marine & cyclone warnings before sailing.

---

## Architecture

```mermaid
flowchart LR
    U["PWA Console (Leaflet + i18n + GPS)"] -->|POST /api/query · SSE /api/query/stream| API["FastAPI Backend"]
    API --> SUP["Supervisor Agent (LangGraph + Guardrail)"]
    SUP -->|Intent & Subgraph Plan| KG["Marine S-GMKG (34 Nodes, NetworkX)"]
    SUP --> DRA["Data Retrieval Agent"]
    DRA --> P1["Tier 1: Open-Meteo, NASA MUR SST, NOAA Chl-a, GDACS"]
    DRA --> P2["Tier 2: Copernicus Marine, pyTMD (FES2022 / GOT4.10c)"]
    DRA --> P3["Tier 3: ISRO MOSDAC INSAT-3DR SST (+ IMD/INCOIS hooks)"]
    DRA --> SAA["Spatial Analysis Agent (Verified ESPs)"]
    SAA --> RAG["Knowledge Retrieval (BM25 + TF-IDF, RRF)"]
    RAG --> PAA["Persona Advisory Agent (EN + 9 Indic Languages)"]
    PAA --> OUT["Safety-Clamped Advisory + GeoJSON + A* Route"]
    OUT --> U
```

### Multi-Agent & Knowledge Graph Pipeline
1. **Supervisor (`backend/app/agents/supervisor.py`)**
   - Screens incoming queries with a marine-domain input guardrail and classifies demand type (`explicit`, `semi-explicit`, `implicit`) and intent.
   - Queries **Marine S-GMKG** (`backend/app/kg/graph_store.py`, 34 nodes / 39 edges, including the `Marine_Knowledge_Base`, `Evidence_Passages` and `KnowledgeRetrieval` operator) to generate a topological execution plan, with `MemorySaver` multi-turn session state and automatic `replan_recover` fallback.
2. **Data Retrieval Agent (`backend/app/agents/data_retrieval_agent.py`)**
   - Pulls harmonized `4×4` offshore grids and 72-hour hourly forecast series around the resolved Indian fishing harbor with TTL caching and provenance tracking:
     - **Tier 1 (Zero-key live):** Open-Meteo Marine & Weather, NOAA CoastWatch ERDDAP NASA JPL MUR v4.1 SST (`jplMURSST41`), NOAA PolarWatch ERDDAP Daily Chlorophyll-a (`nesdisVHNSQchlaDaily`), GDACS Tropical Cyclone API.
     - **Tier 2 (Credentials / Local atlas):** Copernicus Marine BGC Chlorophyll-a & DUACS NRT SSHA/geostrophic currents (`copernicusmarine`), `pyTMD` harmonic tidal analysis (`FES2022b` / `GOT4.10c`).
     - **Tier 3 (National / MoU upgrades):** Live ISRO/SAC MOSDAC `INSAT-3DR`/`INSAT-3DS` SST (`3RIMG_L2B_SST`), plus configurable `IMD_API_KEY` and `INCOIS_PFZ_API_URL` slots.
3. **Spatial Analysis Agent (`backend/app/agents/spatial_analysis_agent.py`)**
   - Executes verified geospatial programs (`backend/app/tools/`):
     - `extract_thermal_fronts` (`sst_fronts.py`): Horizontal SST gradient magnitude `||∇SST||` (°C/km).
     - `delineate_chlorophyll_plumes` (`chlorophyll_plumes.py`): Productive plankton blooms (`0.2–3.0 mg/m³`) and habitat species matching (`Yellowfin Tuna`, `King Seer / Vanjaram`, `Indian Oil Sardine`, `Indian Mackerel`, `Tiger Prawn`, `Silver Pomfret`).
     - `detect_okubo_weiss_eddies` (`eddy_detection.py`): Okubo–Weiss vorticity/eddy identification from SSHA/currents.
     - `generate_evaluated_pfzs` (`pfz_generator.py`): Weighted PFZ suitability scoring (`0.35 * grad_score + 0.35 * chl_score + 0.15 * sst_score + 0.15 * depth_score`) over continental shelf depths, tagged `SAFE`, `CAUTION`, `DANGEROUS`, or `RESTRICTED` via Shapely exclusion checks.
     - `evaluate_marine_hazards` (`marine_hazards.py`): Enforces vessel-class `Hs` thresholds (`class_a`: `< 1.25m` safe / `>= 2.0m` No-Go; `class_b`: `< 2.0m` / `>= 2.5m`; `class_c`: `< 2.5m` / `>= 4.0m`), winds `>= 28 kt`, GoI Uniform Monsoon Fishing Ban (`Class C`: East Coast Apr 15 – Jun 14, West Coast Jun 1 – Jul 31), 6 regional MPAs, 3 IMBL `3.0 nm` alert buffers, port channel exclusions, and live GPS proximity alerts.
     - `compute_safe_route` (`safe_router.py`): A\* cost-surface route optimization avoiding hazards, MPAs, and IMBL buffers.
     - `diagnose_productivity_decline` (`productivity_diagnostics.py`): SST/Chl-a anomaly attribution against monthly climatology baselines.
4. **Persona Advisory Agent (`backend/app/agents/persona_advisory_agent.py`)**
   - Formats responses for **Fisherman**, **Port Authority**, or **Marine Researcher** personas, clamps departure routes when the verdict is `NO-GO`, and localizes advisories into **10 languages** (`en`, `ta`, `te`, `ml`, `hi`, `gu`, `mr`, `kn`, `or`, `bn`) via Gemini (`llm_client.py`) or deterministic dynamic-fact templates when offline/unconfigured.
5. **Knowledge Retrieval / RAG (`backend/app/rag/`)**
   - 32 cited marine passages (fishing-ban rules, IMBL, MPAs, WMO sea states, IMD cyclone categories, port signals, PFZ method, species, safety kit, DAT/NavIC, data sources).
   - Hybrid BM25 + TF-IDF cosine retrieval fused with Reciprocal Rank Fusion; works fully offline.
   - Conceptual questions ("what is a thermal front?") take a dedicated `knowledge_qa` intent. With Gemini configured, answers are grounded in live facts plus passages with `[K#]` citations; without it, an extractive answer is built from the passages.
   - A hard safety rail prefixes every `NO-GO` output (including the LLM narrative), so the model can never talk a user into sailing.
6. **Platform services (`backend/app/store.py`, `backend/app/main.py`)**
   - SQLite audit log of every query, user feedback (👍/👎), and a human-in-the-loop **bulletin workflow** (`DRAFT → APPROVED / REJECTED`) for port officers.
   - Server-Sent Events stream of agent steps, a 7-sector national overview, and an in-app benchmark runner.

---

## Coverage

- **7 Coastal Sectors & 11 Harbors (`static_ground_truth.py`):**
  - **Bay of Bengal:** Visakhapatnam Fishing Harbor, Chennai Kasimedu Harbor
  - **Palk Bay & Gulf of Mannar:** Rameswaram / Mandapam Jetty, Thoothukudi (Tuticorin) Harbor
  - **Odisha & West Bengal:** Paradeep Harbor, Digha / Sankarpur Fishing Harbor
  - **Arabian Sea / Kerala:** Kochi Thoppumpady Harbor
  - **Konkan & Karnataka:** Mumbai Sassoon Dock, Mangaluru Bunder Harbor
  - **Gujarat Coast:** Veraval Harbor
  - **Andaman & Nicobar:** Port Blair Junglighat Jetty
- **3 Vessel Classes:**
  - `class_a`: Traditional Canoe / Kattumaram
  - `class_b`: Motorized FRP (9.9–25 HP OBM)
  - `class_c`: Mechanized Trawler (>100 HP)
- **Frontend PWA (`frontend/`)**: an "official bulletin × instrument panel" design, inspired by the GoI UX4G/GIGW guidelines (utility bar with text size, high contrast and language) and by ocean-data viewers such as INCOIS and Copernicus MyOcean. Six views:
  - **Board** (`#/board`): national 7-sector overview with verdict ledger and map.
  - **Console** (`#/console`): persona chat with live agent-pipeline stepper (SSE), Esri Ocean map with PFZ/front/plume/hazard/MPA/IMBL/route layers, a 0–72 h timeline slider, cited advisory cards, a reasoning trail, voice in/out, an offline GPS geofence "cockpit", GeoJSON export and an offline bundle.
  - **Bulletins** (`#/bulletins`): draft → review → approve/reject → print official advisories.
  - **Scenario Lab** (`#/lab`): What-If simulation with a baseline vs scenario comparison and charts.
  - **Knowledge** (`#/knowledge`): layered S-GMKG DAG with per-intent subgraph highlighting, plus knowledge-base search.
  - **Evaluation** (`#/evaluation`): run the benchmark from the browser; gauges, per-category accuracy, misses and usage stats.

---

## Project Structure

```text
OCRA/
├── backend/
│   ├── app/
│   │   ├── agents/          # Supervisor, Data Retrieval, Spatial Analysis, Persona Advisory, LLM helper
│   │   ├── data/            # Sample data & local tide model directory (gitignored)
│   │   ├── kg/              # Marine S-GMKG (NetworkX ontology & GeoGraphRAG 3-stage retrieval)
│   │   ├── models/          # Pydantic request/response & LangGraph state schemas
│   │   ├── providers/       # Open-Meteo, Satellite EO (MOSDAC/MUR/DUACS), Chlorophyll, Cyclone, Tide, Ground Truth
│   │   ├── rag/             # Cited marine knowledge corpus + hybrid BM25/TF-IDF retriever
│   │   ├── tools/           # SST fronts, Chl plumes, Eddies, PFZ scorer, Hazard buffers, A* router, Diagnostics
│   │   ├── config.py        # Settings & coastal sector bounds
│   │   ├── store.py         # SQLite audit log, feedback & bulletin workflow
│   │   └── main.py          # FastAPI routes, SSE stream & static frontend serving
│   ├── eval/
│   │   └── benchmark.py     # 160-question benchmark (PR, AC, HS, SNVR, per-category)
│   ├── tests/
│   │   ├── conftest.py      # Isolated temp database for tests
│   │   ├── test_api_and_agents.py
│   │   ├── test_platform_features.py
│   │   └── test_tools.py
│   ├── .env.example
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── run_backend.py
└── frontend/
    ├── assets/              # PWA icons & India coastline GeoJSON
    ├── css/styles.css
    ├── js/
    │   ├── core.js          # API/SSE client, state, map & markdown helpers
    │   ├── app.js           # Router, clock, accessibility controls
    │   ├── board.js, console.js, bulletins.js, lab.js, knowledge.js, evaluation.js
    │   └── i18n.js
    ├── index.html
    ├── manifest.json
    └── sw.js
```

---

## Setup & Running Locally

### Prerequisites
- **Python `>= 3.11`**
- Optional: [`uv`](https://docs.astral.sh/uv/) (recommended; `uv.lock` is included in `backend/`) or standard `venv` + `pip`

### 1. Install Backend Dependencies

Using `uv` (from `backend/`):
```powershell
cd backend
uv sync
```

Or using standard `venv` + `pip`:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy `backend/.env.example` to `backend/.env` and fill in any optional credentials you want to enable:

```powershell
Copy-Item backend\.env.example backend\.env
```

Key settings supported by `backend/app/config.py`:
- **Optional LLM translation & Romanized LID:**
  - `GEMINI_API_KEY` *(if omitted, offline deterministic templates and Unicode script detection run automatically)*
  - `GEMINI_MODEL` *(default `gemini-2.5-flash`; get a free key at https://aistudio.google.com/apikey)*
  - `LLM_GROUNDED_ANSWERS` *(default `true`: Gemini writes a cited narrative from the verified facts)*
- **Storage:** `DATABASE_PATH` *(optional; defaults to `backend/app/data/orca_audit.db`)*
- **Optional Tier 2 / Tier 3 Ocean & Satellite Feeds:**
  - `COPERNICUS_USERNAME`, `COPERNICUS_PASSWORD` (Copernicus Marine Chlorophyll-a & DUACS Altimetry)
  - `MOSDAC_USERNAME`, `MOSDAC_PASSWORD` (ISRO/SAC MOSDAC `INSAT-3DR` SST)
  - `FES_MODEL_DIR` (local `FES2022`/`FES2014`/`GOT4.10c` tide model directory)
  - `IMD_API_KEY`, `INCOIS_PFZ_API_URL` (optional institutional/MoU endpoints)

### 3. Start the Application

```powershell
cd backend
.\.venv\Scripts\python.exe run_backend.py
```

FastAPI serves both the API and the frontend PWA from a single server:
- **Web App (PWA):** `http://127.0.0.1:8000/`
- **Interactive API Docs (Swagger):** `http://127.0.0.1:8000/docs`

---

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Service status, LLM model, KB size, tier flags, and S-GMKG node/edge counts |
| `GET` | `/api/regions` | Coastal sectors and harbors |
| `POST` | `/api/query` | Full multi-agent reasoning, GeoJSON layers, A\* safe route, tides, alerts, citations, and advisory |
| `POST` | `/api/query/stream` | Same as above, streamed as Server-Sent Events (`start`, `trace`, `result`, `error`) |
| `GET` | `/api/layers` | Map GeoJSON layers, metrics, 72h forecast series and provenance (`hour_offset` 0–72) |
| `GET` | `/api/alerts` | Proactive hazard, cyclone/lightning, tide, and optional GPS (`lon`, `lat`) geofence check |
| `GET` | `/api/overview` | National 7-sector verdict board (cached 10 min) |
| `GET` | `/api/kg/graph`, `/api/kg/subgraph?intent=` | Marine S-GMKG and the per-intent execution subgraph |
| `GET` | `/api/kb`, `/api/kb/search?q=` | Knowledge-base categories and hybrid search |
| `GET` | `/api/ports` | Supported harbors, MPAs, IMBL buffers, and operational exclusion zones |
| `POST` | `/api/simulate` | What-If scenario perturbation (`sst_warming`, `cyclone_shift`, `monsoon_surge`), baseline vs scenario |
| `POST` | `/api/bulletins/draft` · `GET /api/bulletins` · `POST /api/bulletins/{id}/decision` | Human-in-the-loop bulletin workflow |
| `POST` | `/api/feedback` | Rate an advisory (`-1` / `1`) |
| `GET` | `/api/stats` | Usage, latency, feedback and bulletin statistics |
| `POST` | `/api/eval/run` · `GET /api/eval/status` | Run the benchmark in the background and poll its report |

---

## Testing & Evaluation

Run the unit & API integration tests from `backend/`:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

Run the scientific evaluation benchmark (`Pass Rate >= 96%`, `Answer Correctness >= 90%`, `Hybrid Score >= 86%`, `SNVR == 100%`):
```powershell
cd backend
.\.venv\Scripts\python.exe -m eval.benchmark
```
