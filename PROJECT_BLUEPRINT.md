# ORCA-Agents v1: Project Architecture & Execution Blueprint

## 1. Directory Structure

```
d:/Projects/OCRA/
├── research/                                # Research papers & SIH problem statements
│   ├── GeoGraphRAG.pdf                      # Graph-based RAG for spatial modeling
│   ├── research paper 1.pdf                 # GeoAgentic-RAG multi-agent framework
│   └── SIH2026_ORCA-Agents_Submission-1.docx # SIH submission & problem specification
├── ORCA_Agents_Industry_Grade_Plan.md       # Long-term comprehensive production roadmap
├── PROJECT_BLUEPRINT.md                     # This concrete v1 blueprint
│
├── backend/                                 # Python FastAPI & Multi-Agent Backend
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                          # FastAPI entrypoint (REST & SSE/WebSocket)
│   │   ├── config.py                        # Environment variables & constants
│   │   │
│   │   ├── agents/                          # Collaborative Agent Network
│   │   │   ├── __init__.py
│   │   │   ├── supervisor.py                # ReAct orchestrator & Task DAG planner
│   │   │   ├── data_retrieval_agent.py      # Spatial & temporal ocean dataset retrieval
│   │   │   ├── spatial_analysis_agent.py    # Thermal front, PFZ, & hazard ESP engine
│   │   │   └── persona_advisory_agent.py    # Fisherman / Authority / Researcher personas
│   │   │
│   │   ├── kg/                              # Marine S-GMKG (GeoGraphRAG Engine)
│   │   │   ├── __init__.py
│   │   │   ├── ontology.py                  # Oceanographic nodes, edges & properties
│   │   │   ├── graph_store.py               # NetworkX / Neo4j graph implementation
│   │   │   └── subgraph_planner.py          # Dense graph extraction & solution graph builder
│   │   │
│   │   ├── tools/                           # Verified Oceanographic Geospatial Tools
│   │   │   ├── __init__.py
│   │   │   ├── sst_fronts.py                # SST gradient & thermal front detection
│   │   │   ├── chlorophyll_plumes.py        # Ocean color & bloom delineation
│   │   │   ├── pfz_generator.py             # PFZ co-occurrence overlay engine
│   │   │   ├── marine_hazards.py            # Wind/wave threshold & cyclone buffers
│   │   │   └── weather_forecast.py          # Coastal marine weather forecasts
│   │   │
│   │   ├── models/                          # Pydantic Schemas & States
│   │   │   ├── state.py                     # MarineAgentState & message protocols
│   │   │   └── api_models.py                # Request/response schemas for frontend
│   │   │
│   │   └── data/                            # Local sample oceanographic datasets (Bay of Bengal / Arabian Sea)
│   │       ├── sst_sample.json              # Grid data for Sea Surface Temperature
│   │       ├── chlorophyll_sample.json      # Grid data for Chlorophyll-a
│   │       ├── coastal_hazards.geojson      # Warning zones & Marine Protected Areas
│   │       └── ports_and_landmarks.geojson  # Harbors, landing centers & lighthouses
│   │
│   ├── requirements.txt                     # Backend dependencies
│   └── run_backend.py                       # One-command server runner
│
└── frontend/                                # Modern Interactive GIS Web Application
    ├── index.html                           # App shell with MapLibre GL / Leaflet
    ├── css/
    │   └── styles.css                       # Sleek dark-mode marine theme with glassmorphism
    ├── js/
    │   ├── app.js                           # State manager & event bus
    │   ├── map_engine.js                    # Interactive map, raster heatmaps & vector layers
    │   ├── chat_engine.js                   # Conversational UI with streaming agent thoughts
    │   ├── persona_manager.js               # Switcher for Fisherman, Authority, Researcher
    │   └── vernacular_engine.js             # Multi-lingual & speech synthesis (Indic audio)
    └── assets/                              # Logos, icons, and basemap styling
```

---

## 2. Core Operational Workflow (v1 Engine)

```
[ User Query ] (e.g. "Is it safe to fish tuna 30km off Visakhapatnam tomorrow?")
      │
      ▼
[ FastAPI /api/query ]
      │
      ▼
[ Supervisor Agent ]
      ├─ 1. Classifies demand: Semi-Explicit (Fishing inquiry requiring safety + PFZ)
      ├─ 2. Consults Marine S-GMKG:
      │       Extracts Subgraph: [SST + Chl-a -> ThermalFront + Bloom -> PFZ]
      │                          [Wind + Wave -> MarineHazardBuffer -> SafetyFilter]
      │                          [PFZ ∩ SafetyFilter -> Actionable Safe Coordinates]
      │
      ├─ 3. Dispatches Data Retrieval Agent:
      │       Retrieves SST, Chlorophyll, and Wave/Wind rasters for Vizag bbox.
      │
      ├─ 4. Dispatches Oceanographic Analysis Agent (ESP):
      │       Executes thermal front gradient calculation.
      │       Calculates chlorophyll concentration threshold mask.
      │       Intersects features to generate candidate PFZ polygons.
      │       Applies 2.5m wave height exclusion filter.
      │
      ├─ 5. Dispatches Persona Advisory Agent:
      │       Formats response for chosen persona (e.g. Fisherman Persona):
      │       - Simple compass bearing: "28 km East-South-East of Dolphin's Nose Lighthouse"
      │       - Sea condition alert: "Wave height 1.6m (Moderate/Safe), Wind 14 knots"
      │       - Vernacular translation: Hindi, Tamil, Telugu, Malayalam toggle
      │
      ▼
[ JSON Response & SSE Stream to Frontend Map Console ]
      ├─ 1. Map zooms to target coordinates with animated beacon.
      ├─ 2. Renders dynamic layers: SST gradient heatmap, Chlorophyll bloom, Safe PFZ line.
      ├─ 3. Displays ReAct Thought-Action-Observation inspection trail in live UI sidebar.
```

---

## 3. Immediate Action Plan for v1 Build

1. **Backend Core**:
   - Establish `app/kg/ontology.py` & `graph_store.py` with NetworkX to model the marine domain entities and processing operators.
   - Implement the `Supervisor`, `DataRetrieval`, `SpatialAnalysis`, and `PersonaAdvisory` agents in `app/agents/`.
   - Embed real-world sample oceanographic grid data for the Indian coastline (Bay of Bengal and Arabian Sea).
   - Expose endpoints on FastAPI (`/api/chat`, `/api/layers`, `/api/simulate`, `/api/health`).

2. **Frontend Console**:
   - Deliver an interactive, modern GIS dashboard (responsive layout, ocean-themed aesthetic, glassmorphic floating panels).
   - Embed interactive map with toggleable raster heatmaps (SST, Chlorophyll-a), vector contours (PFZ lines, Bathymetry, Marine Protected Areas), and warning zones.
   - Implement live conversational agent chat with clickable spatial coordinates and persona switcher (Fisherman, Authority, Researcher).
