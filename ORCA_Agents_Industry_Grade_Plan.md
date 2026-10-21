# ORCA-Agents: Industry-Grade Architectural Blueprint & Implementation Plan
## *A Multi-Agent Conversational Geospatial Platform for Evidence-Based Marine Ecosystem Advisory*

**Project Group**: The Big Leagues  
**Source Problem Statement**: Smart India Hackathon (SIH) 2026 — Problem Statement ID: 26176 (*ORCA Marine EcoSystem Reasoning with Collaborative Agents*)  
**Theoretical Foundations**:
1. *GeoAgentic-RAG: A Multi-Agent framework for autonomous geospatial reasoning and visual insight generation with LLM* (Liang et al., Elsevier *International Journal of Applied Earth Observation and Geoinformation*, 147, 2026, 105195)
2. *GeoGraphRAG: A graph-based retrieval-augmented generation approach for empowering large language models in automated geospatial modeling* (Liang et al., Elsevier *International Journal of Applied Earth Observation and Geoinformation*, 142, 2025, 104712)

---

## 1. Executive Summary & Vision

Marine spatial data—including Sea Surface Temperature (SST), Chlorophyll-a concentration ($Chl\text{-}a$), sea surface height anomalies (SSHA), wind vectors, wave heights, and bathymetric contours—are vast, heterogeneous, and distributed across fragmented satellite portals (ISRO MOSDAC, INCOIS, Copernicus Marine, NOAA). Coastal stakeholders face acute challenges in utilizing this data:
- **Artisanal & Commercial Fishermen** lack actionable, localized advisories that synthesize Potential Fishing Zones (PFZ) with real-time maritime safety constraints (cyclonic wind buffers, wave heights).
- **Coastal & Maritime Disaster Authorities** need rapid, multi-criteria spatial impact modeling during extreme weather events without writing complex GIS scripts.
- **Marine Scientists & Ecologists** need reproducible spatial analytical workflows that eliminate the hallucination risks common in general-purpose LLMs.

**ORCA-Agents** transforms marine data interpretation by uniting two modern paradigms:
1. **GeoAgentic-RAG's Multi-Agent ReAct Orchestration**: Hierarchical collaboration across specialized agents using LangGraph to dynamically decompose natural language into Directed Acyclic Graphs (DAGs) and execute verified spatial programs (PostGIS SQL and Python geospatial libraries).
2. **GeoGraphRAG's Marine S-GMKG**: A Spatially-explicit Geospatial Modeling Knowledge Graph that guides retrieval, guarantees valid tool/data combinations, and prevents code failure or spatial hallucination.

The platform targets progressive advancement from **TRL 1 (Basic Principles Observed)** to **TRL 7 (System Prototype Demonstrated in Operational Marine Environment)**.

---

## 2. Research Mapping: Applying the Papers to ORCA-Agents

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             RESEARCH FOUNDATION MAPPING                          │
├──────────────────────────────────────┬───────────────────────────────────────────┤
│ Concept from Research Papers         │ Practical Implementation in ORCA-Agents   │
├──────────────────────────────────────┼───────────────────────────────────────────┤
│ GeoGraphRAG: S-GMKG                  │ Marine Oceanographic Knowledge Graph      │
│ (Spatially-explicit Modeling KG)     │ (Entities: SST, Chl-a, Bathymetry;        │
│                                      │  Operators: ThermalFront, OkuboWeissEddy, │
│                                      │  PFZOverlay, HazardBuffer)                │
├──────────────────────────────────────┼───────────────────────────────────────────┤
│ GeoGraphRAG: 3-Tier Subgraph         │ Subgraph retrieval for user queries:      │
│ Retrieval Engine                     │ Dense Graph Extraction (BGE-M3 + BFS)     │
│                                      │ Subgraph Self-Generation (ICL selection)  │
│                                      │ Solution Graph Extension (params & bounds)│
├──────────────────────────────────────┼───────────────────────────────────────────┤
│ GeoAgentic-RAG: Multi-Agent          │ LangGraph StateGraph:                     │
│ Collaboration & Message Passing      │ Supervisor Agent, Data Retrieval Agent,   │
│                                      │ Analysis Agent, Persona Advisory Agent,   │
│                                      │ Scenario Simulation Agent                 │
├──────────────────────────────────────┼───────────────────────────────────────────┤
│ GeoAgentic-RAG: Executable Spatial   │ Isolated Execution Sandbox generating     │
│ Programs (ESPs)                      │ PostGIS queries & Xarray/Rasterio scripts │
│                                      │ with automated error-recovery loop        │
├──────────────────────────────────────┼───────────────────────────────────────────┤
│ GeoAgentic-RAG: Benchmark Metrics    │ Formal evaluation harness:                │
│                                      │ Pass Rate (PR), Answer Correctness (AC),  │
│                                      │ Hybrid Score (HS = PR × AC), Relevancy    │
└──────────────────────────────────────┴───────────────────────────────────────────┘
```

---

## 3. End-to-End System Architecture

```mermaid
flowchart TD
    subgraph UI ["User Experience Layer"]
        User(["Stakeholder Query\n(Fisherman / Authority / Researcher)"])
        MapUI["Interactive GIS Console\n(MapLibre GL + Deck.gl + 4D Time-Slider)"]
        VoiceEngine["Vernacular Engine\n(Bhashini / Indic-TTS: Ta, Te, Ml, Hi)"]
    end

    subgraph API ["Gateway & Security"]
        Gateway["FastAPI Gateway & Auth"]
        Guard["NeMo Guardrails & Spatial Input Filter"]
    end

    subgraph LangGraphEngine ["LangGraph Multi-Agent Orchestrator"]
        Supervisor["Supervisor & Workflow Planner Agent\n(Demand Parsing & Dynamic DAG Generation)"]
        
        subgraph SubgraphPlanner ["GeoGraphRAG Planning Engine"]
            SGMKG[("Marine S-GMKG\n(Neo4j)")]
            GraphRetriever["Subgraph Retrieval:\n1. Dense Graph Extractor\n2. Subgraph Self-Gen\n3. Graph Extension"]
        end

        subgraph CoreAgents ["Specialized Domain Agents"]
            DataAgent["Marine Data Retrieval Agent\n(Semantic & Spatio-Temporal Filter)"]
            SpatialAgent["Oceanographic Analysis Agent\n(Executable Spatial Programs - ESP)"]
            ScenarioAgent["Scenario & Forecasting Agent\n(What-If & Analogue Simulator)"]
            AdvisoryAgent["Domain Advisory & Persona Agent\n(Persona Transformation & Vernacular Synthesis)"]
        end

        Sandbox["Secure Isolated Execution Sandbox\n(gVisor / Docker Container: PostGIS + Xarray)"]
    end

    subgraph DataFabric ["Storage & Geospatial Data Fabric"]
        Catalog[("PostGIS Catalog +\nPGVector Metadata")]
        Rasters[("Cloud-Optimized Rasters\n(Zarr / MinIO COGs:\nSST, Chl-a, Waves)")]
        VectorDB[("Vector Storage\n(Bathymetry, PFZ lines,\nMPA boundaries, Ports)")]
        TileServer["TiTiler COG Dynamic Tile Server"]
    end

    User --> VoiceEngine
    VoiceEngine --> Gateway
    User --> Gateway
    Gateway --> Guard
    Guard --> Supervisor

    Supervisor <--> GraphRetriever
    GraphRetriever <--> SGMKG
    Supervisor --> DataAgent
    DataAgent <--> Catalog
    DataAgent <--> Rasters

    Supervisor --> SpatialAgent
    SpatialAgent --> Sandbox
    Sandbox <--> Rasters
    Sandbox <--> VectorDB
    Sandbox --> SpatialAgent

    Supervisor --> ScenarioAgent
    ScenarioAgent <--> Sandbox

    SpatialAgent --> AdvisoryAgent
    ScenarioAgent --> AdvisoryAgent
    Supervisor --> AdvisoryAgent

    AdvisoryAgent --> Gateway
    Sandbox --> TileServer
    TileServer --> MapUI
    Gateway --> MapUI
```

---

## 4. Marine S-GMKG (Knowledge Graph) Engine

Following the methodology of **GeoGraphRAG (Section 2 & 3)**, general LLMs often hallucinate when combining multi-sensor ocean data. The **Marine Spatially-explicit Geospatial Modeling Knowledge Graph (Marine S-GMKG)** formally models valid oceanographic workflows.

### 4.1. Ontology Definition
1. **IO-Data Entities ($V_{data}$)**:
   - `SST_Raster`: Sea surface temperature (Oceansat-3, INSAT-3D, MODIS; units: °C).
   - `Chlorophyll_Raster`: Ocean color / chlorophyll-a concentration (OCM-3, VIIRS; units: $mg/m^3$).
   - `SSHA_Raster`: Sea Surface Height Anomaly (altimetry; identifies cyclonic/anticyclonic eddies).
   - `Bathymetric_Contour`: Depth curves (GEBCO; 20m, 50m, 100m, 200m continental shelf).
   - `Wind_Vector_Field`: 10m zonal and meridional wind speed/direction ($u, v$ vectors; ECMWF/NCMRWF).
   - `Wave_Field`: Significant wave height ($H_s$), peak wave period ($T_p$) (INCOIS SWAN/WaveWatch III).
   - `PFZ_Geometry`: Delineated Potential Fishing Zone polygons and lines.
   - `MPA_Restriction_Zone`: Marine Protected Area boundaries where fishing is prohibited.

2. **Functional Step Entities ($V_{func}$)**:
   - `ThermalFrontExtraction`: Computes spatial gradient magnitude $\|\nabla SST\|$; flags gradients $> 0.5^\circ\text{C}/km$.
   - `ChlorophyllBloomDelineation`: Filters chlorophyll concentration between $0.2 \le Chl\text{-}a \le 2.0\ mg/m^3$.
   - `OkuboWeissEddyDetection`: Calculates the Okubo-Weiss parameter $W = s_n^2 + s_s^2 - \omega^2$ to locate nutrient-rich upwelling vortex cores.
   - `PFZIntersectionAnalysis`: Spatially intersects thermal front lines, chlorophyll plumes, and bathymetric margins ($20\text{m} - 200\text{m}$).
   - `MarineHazardBuffer`: Computes safe maritime buffers around high wave zones ($H_s > 3.0\text{m}$) or cyclonic wind cones ($> 34\text{ knots}$).
   - `ZonalOceanStats`: Extracts spatial distribution statistics (mean, median, standard deviation) over selected maritime coordinates.

### 4.2. Three-Phase Subgraph Retrieval Algorithm

```
Step 1: Dense Graph Extraction
   Input: User Query (e.g., "Find high-yield tuna zones safe from rough seas off Vizag")
   Action:
     1. Semantic parsing extracts candidate IO entities: [SST_Raster, Chlorophyll_Raster, Wave_Field, Bathymetric_Contour] -> Target [Safe_PFZ_Advisory]
     2. BAAI/BGE-M3 calculates cosine similarity between query keywords and S-GMKG entities.
     3. Breadth-First Search (BFS) finds top-k inference paths linking source entities to target.

Step 2: Subgraph Self-Generation
   Input: Dense Candidate Graph + In-Context Learning Prompt
   Action:
     LLM iteratively selects valid functional step nodes (ThermalFrontExtraction -> ChlorophyllBloomDelineation -> PFZIntersectionAnalysis -> MarineHazardBuffer)
     Prunes unreachable branches, leaving a compact solution graph.

Step 3: Solution Graph Extension
   Input: Compact Solution Graph
   Action:
     Enriches selected functional nodes with parameter nodes (e.g., MinSSTGradient = 0.45 C/km, MaxWaveHeight = 2.5m, ShelfDepth = 200m).
     Outputs verified modeling workflow.
```

---

## 5. Multi-Agent Orchestration Engine (LangGraph)

Following **GeoAgentic-RAG (Section 3)**, multi-agent coordination uses a formalized message-passing protocol and a shared state model.

### 5.1. Formal Agent Communication Protocol
Between any sending agent $a_i$ and receiving agent $a_j$, the communicated payload is governed by:
$$m_{i \to j} = f_{\text{comm}}(o_i, \pi_j)$$
where $o_i$ is the verified output of $a_i$, $\pi_j$ is the task intent/schema expected by $a_j$, and $f_{\text{comm}}$ is the structured validation transformation (enforced via Pydantic).

### 5.2. LangGraph State Schema
```python
from typing import TypedDict, List, Dict, Optional, Literal, Tuple, Any

class AgentMessageTrace(TypedDict):
    agent_name: str
    action_taken: str
    observation: Any
    timestamp: str

class MarineAgentState(TypedDict):
    # User Context
    session_id: str
    user_query: str
    stakeholder_type: Literal["fisherman", "researcher", "authority"]
    preferred_language: str  # 'ta', 'te', 'ml', 'hi', 'en'
    
    # Spatio-Temporal Context
    target_bbox: Optional[Tuple[float, float, float, float]]  # (min_lon, min_lat, max_lon, max_lat)
    target_time_window: Optional[Tuple[str, str]]
    
    # Planning & Graph Knowledge
    demand_type: Literal["explicit", "semi-explicit", "implicit"]
    solution_subgraph: Dict[str, Any]
    task_dag: List[Dict[str, Any]]
    active_task_index: int
    
    # Tool Execution & Results
    retrieved_data_catalog: List[Dict[str, Any]]
    generated_esp_code: Optional[str]  # Executable Spatial Program
    execution_success: bool
    execution_error: Optional[str]
    spatial_results_geojson: Optional[Dict[str, Any]]
    derived_raster_paths: List[str]
    
    # Final Output & Audit
    synthesized_advisory: Optional[str]
    confidence_score: float
    audit_trace: List[AgentMessageTrace]
```

### 5.3. Agent Roles & ReAct Operational Loops

#### 1. Supervisor & Workflow Planner Agent
- **Demand Classification**:
  - *Explicit*: Direct request (e.g., *"Show SST and Chlorophyll map for Gulf of Mannar today"*). Directly constructs DAG.
  - *Semi-Explicit*: Derived goal (e.g., *"Where should small boats go from Rameswaram tomorrow?"*). Uses Chain-of-Thought (CoT) to infer requirements for PFZ + Bathymetry + Wave hazard overlay.
  - *Implicit*: Vague query (e.g., *"Is fishing good this weekend?"*). Triggers interactive mode for clarification or generates baseline safe advisory.
- **Dynamic DAG Construction**: Formulates tasks into a Directed Acyclic Graph $G = (V, E)$. If execution fails downstream, updates $G$ and triggers automated replanning.

#### 2. Marine Data Retrieval Agent
- Uses **PostGIS + PGVector** to search dataset catalogs by spatial bounding box, timestamp, and semantic embedding.
- Employs spatial indexing (`ST_Intersects`, `ST_Contains`) to identify cloud-free granules from ISRO Oceansat-3/MOSDAC and INCOIS feeds.
- Downsamples rasters dynamically using Cloud-Optimized GeoTIFF (COG) HTTP range requests to minimize memory footprint.

#### 3. Oceanographic Analysis Agent (Executable Spatial Program - ESP Engine)
- Translates the solution subgraph into sandboxed Python scripts using `xarray`, `rioxarray`, `geopandas`, and PostGIS SQL queries.
- Runs inside an isolated execution container:
  ```python
  # Conceptual ESP generated by the Agent
  import xarray as xr
  import numpy as np
  import geopandas as gpd

  def calculate_pfz_candidates(sst_cog_url: str, chl_cog_url: str, bathy_path: str):
      sst = xr.open_dataset(sst_cog_url, engine="rasterio").squeeze()
      chl = xr.open_dataset(chl_cog_url, engine="rasterio").squeeze()
      
      # 1. Thermal Front: Gradient > 0.5 deg C / km
      dy, dx = np.gradient(sst.band_data.values[0])
      grad_mag = np.sqrt(dx**2 + dy**2)
      thermal_fronts = grad_mag > 0.005  # Normalized spatial threshold
      
      # 2. Chlorophyll-a Plume: 0.3 - 2.0 mg/m3
      productive_waters = (chl.band_data.values[0] >= 0.3) & (chl.band_data.values[0] <= 2.0)
      
      # 3. Spatial Co-occurrence
      candidate_mask = thermal_fronts & productive_waters
      return candidate_mask
  ```
- Catches syntax, shape, or out-of-bounds errors and returns them to the Supervisor for self-repair.

#### 4. Scenario & Forecasting Agent ("What-If" Engine)
- Simulates hypothetical ecological and meteorological conditions:
  - *Climate/SST Anomaly Simulation*: Evaluates impact of a $+1.5^\circ\text{C}$ marine heatwave on regional sardine/mackerel distribution.
  - *Cyclonic Hazard Projection*: Simulates shift in safe fishing corridors if an active depression advances 100 km closer to the coast.

#### 5. Domain Advisory & Persona Agent
Translates raw analytics into stakeholder-specific formats:
- **Artisanal Fisherman Persona**:
  - Direct, vernacular natural language (Tamil, Telugu, Malayalam, Gujarati, Bengali, Hindi).
  - Clear compass bearings, distances from major landmarks/lighthouses, fuel-saving routes, wave warnings in simple categories (*Calm*, *Choppy*, *Severe Hazard*), and audio output via Text-to-Speech.
- **Coastal Disaster Authority Persona**:
  - Focuses on risk matrices: vessel count within warning zones, wind gust thresholds, wave run-up risk, and geo-fence violation alerts.
- **Marine Researcher Persona**:
  - Technical summaries: gradient magnitude histograms, satellite acquisition times, calibration uncertainties, and direct NetCDF/GeoJSON download endpoints.

---

## 6. Data Engineering, Ingestion & Storage Fabric

```
┌─────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 DATA ENGINEERING PIPELINE                                   │
├─────────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. External Ingestion Connectors                                                            │
│    • ISRO MOSDAC / Bhoovistara API: Daily Oceansat-3 OCM, INSAT-3D Imager/Sounder (HDF5)    │
│    • INCOIS Thredds / ERDDAP: Live PFZ advisories, Wave Model (SWAN), Current Vectors       │
│    • ECMWF / IMD Open Data: Wind vector fields (GRIB2)                                      │
│    • GEBCO / General Bathymetric Chart: Bathymetry depth contours (GeoTIFF)                 │
├─────────────────────────────────────────────────────────────────────────────────────────────┤
│ 2. Automated Normalization & Processing Worker (Celery / Apache Airflow)                    │
│    • Reprojection to EPSG:4326 (WGS 84)                                                     │
│    • NetCDF/HDF5 -> Cloud-Optimized GeoTIFF (COG) & Zarr chunking (spatial + temporal)      │
│    • Computation of Pyramid Overviews for multi-scale web streaming                         │
│    • Metadata indexing into PostgreSQL with PostGIS + pgvector (Dataset Description Embeds) │
├─────────────────────────────────────────────────────────────────────────────────────────────┤
│ 3. Storage Infrastructure                                                                   │
│    • Object Storage (MinIO / AWS S3): Hot storage for 30-day rolling COGs & Zarr archives   │
│    • PostGIS: Tabular metadata, maritime boundaries, harbor locations, vessel tracks        │
│    • Redis: Real-time query caching, session locks, and WebSocket channel pub/sub           │
│    • TiTiler: Dynamic tile server streaming rasters directly to frontend as Mapbox Vector   │
│      Tiles (MVT) or RGB Slippy Tiles                                                        │
└─────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 7. Interactive Geospatial Dashboard & Vernacular UI

### 7.1. Visual Engineering Standard
The interface provides an interactive marine command center built with **Next.js/React**, **MapLibre GL**, and **Deck.gl**:
- **GPU-Accelerated Raster Overlays**: Seamless WebGL rendering of SST gradients and ocean color fields directly from Cloud-Optimized GeoTIFFs using Deck.gl `TileLayer` and `BitmapLayer`.
- **Vector Adornments**: Dynamic styling of PFZ polylines, bathymetric depth contours, safe harbor polygons, and Marine Protected Areas (MPAs).
- **Temporal 4D Scrubbing**: An interactive time-slider supporting historical playback (last 7 days) and forecast projection (next 72 hours).
- **Interactive Spatial Bookmarks**: Clickable links in agent responses (e.g., `[Zone A: 12.84°N, 80.32°E]`) that trigger camera pan/zoom and layer isolation.

### 7.2. Vernacular Voice & Audio Engine
- Built-in integration with **Bhashini / Indic-TTS APIs**.
- Supports real-time speech-to-text input and voice response streaming for fishermen in regional coastal languages (Tamil, Telugu, Malayalam, Gujarati, Odia, Bengali, Hindi, and English).

---

## 8. Sandboxed Execution, Security & MLOps

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             SECURITY & ROBUSTNESS FABRIC                         │
├──────────────────────────────────────────────────────────────────────────────────┤
│ 1. Sandboxed Code Execution                                                      │
│    • Executable Spatial Programs (ESPs) run in an isolated Docker container      │
│      hardened with gVisor (runsc runtime).                                       │
│    • Strict resource limits: 2 CPU cores, 4GB RAM, 15-second execution timeout.  │
│    • Network egress disabled during code execution to prevent data leakage.      │
├──────────────────────────────────────────────────────────────────────────────────┤
│ 2. NeMo Guardrails & Hallucination Prevention                                    │
│    • Input rails: Block non-marine queries and malicious injection attempts.     │
│    • Execution rails: Static AST analysis of generated Python code to whitelist  │
│      only safe modules (numpy, xarray, geopandas, shapely).                      │
│    • Output rails: Check advice against strict safety constraints (e.g., never   │
│      advise entering a zone with wave heights > 3.5m).                           │
├──────────────────────────────────────────────────────────────────────────────────┤
│ 3. Observability & Tracing                                                       │
│    • Full LangSmith / Phoenix tracing for multi-agent ReAct trajectory audits.   │
│    • Structured logging with OpenTelemetry for API response latency, tile fetch  │
│      speed, and cache hit ratios.                                                │
└──────────────────────────────────────────────────────────────────────────────────┘
```

---

## 9. Scientific Evaluation & Benchmarking Framework

Following the rigorous methodology of **GeoAgentic-RAG (Section 4)**, the platform will be evaluated using formal quantitative metrics across an oceanographic benchmark dataset of **150 curated marine queries**.

### 9.1. Evaluation Metrics
1. **Pass Rate ($PR$)**:
   $$PR = \frac{1}{N} \sum_{i=1}^N \mathbb{I}\left(\text{Execute}(q_{\text{gen}}^i) == \text{Success}\right)$$
   Measures the proportion of generated Executable Spatial Programs that run without syntax, import, or runtime errors. **Target: $> 96\%$**.

2. **Answer Correctness ($AC$)**:
   $$AC = \frac{1}{N_{\text{exec}}} \sum_{i \in \mathcal{E}} \mathbb{I}\left(\text{Output}(q_{\text{gen}}^i) == \text{Output}(q_{\text{gt}}^i)\right)$$
   Measures whether the spatial analysis output matches verified oceanographic ground truth from INCOIS advisories and expert-validated spatial operations. **Target: $> 90\%$**.

3. **Hybrid Score ($HS$)**:
   $$HS = PR \times AC$$
   Evaluates both programmatic execution validity and scientific accuracy. **Target: $> 86\%$**.

4. **Stakeholder Semantic Relevancy**:
   Average cosine similarity between embedding representations of generated advisories and domain-expert gold standard responses across all stakeholder personas. **Target: $> 0.88$**.

### 9.2. Benchmark Query Suite Design
The 150-query test suite spans three distinct tiers of spatial complexity:
- **Task Category 1: Geospatial Retrieval (50 Queries)**: Single-layer spatial filtering (e.g., *"Retrieve latest 24h SST within 50 nautical miles of Kochi harbor"*).
- **Task Category 2: Spatial Feature Characterization (50 Queries)**: Zonal statistics and condition summaries (e.g., *"Calculate average wave height and surface current in the Gulf of Kutch over the last 48 hours"*).
- **Task Category 3: Spatial Relational Reasoning & Advisory (50 Queries)**: Multi-layer overlay, constraint satisfaction, and hazard exclusion (e.g., *"Identify active thermal fronts overlapping chlorophyll plumes off Visakhapatnam outside Marine Protected Areas with waves under 2 meters"*).

---

## 10. Implementation Roadmap & Milestones

```
Sprint 1: Architecture, Infrastructure & Data Pipeline (Weeks 1 - 3)
  ├── Day 1-5: Setup PostGIS + PGRaster + pgvector + MinIO object storage.
  ├── Day 6-12: Implement ingestion connectors for ISRO MOSDAC, INCOIS, and ECMWF feeds.
  ├── Day 13-17: Build automated COG tiling pipeline and deploy TiTiler instance.
  └── Day 18-21: Construct initial Marine S-GMKG in Neo4j with 30 core marine entities/operators.

Sprint 2: Multi-Agent Core Engine & Execution Sandbox (Weeks 4 - 6)
  ├── Day 22-26: Implement LangGraph StateGraph, supervisor ReAct loop, and message passing.
  ├── Day 27-31: Build GeoGraphRAG Subgraph Retrieval (Dense Graph Extractor + BFS + Extension).
  ├── Day 32-36: Deploy gVisor-sandboxed ESP Python execution worker.
  └── Day 37-42: Connect Data Retrieval Agent to PostGIS catalog and live COG endpoints.

Sprint 3: Oceanographic Domain Logic & Scenario Engine (Weeks 7 - 9)
  ├── Day 43-48: Develop verified tool functions for SST thermal fronts and PFZ synthesis.
  ├── Day 49-53: Implement marine hazard buffering (cyclone wind fields, wave run-up).
  ├── Day 54-58: Build "What-If" scenario simulation module for SST and storm tracks.
  └── Day 59-63: Implement Persona Adapter with Bhashini Indic voice and translation support.

Sprint 4: Geospatial Frontend & Interactive Dashboard (Weeks 10 - 12)
  ├── Day 64-69: Scaffolding Next.js + TailwindCSS + MapLibre GL + Deck.gl application.
  ├── Day 70-74: Implement dynamic raster heatmap and vector layer overlays with WebGL.
  ├── Day 75-79: Add 4D temporal slider, layer opacity controls, and spatial coordinate bookmarks.
  └── Day 80-84: Integrate real-time streaming chat over WebSocket/SSE with vernacular audio playback.

Sprint 5: Benchmarking, Hardening & Deployment (Weeks 13 - 14)
  ├── Day 85-89: Execute the 150-query scientific benchmark and calculate PR, AC, and HS metrics.
  ├── Day 90-93: Conduct security hardening, AST whitelisting, and NeMo Guardrail checks.
  └── Day 94-98: Finalize Docker Compose / Kubernetes Helm charts and prepare SIH 2026 presentation.
```

---

## 11. Recommended Technology Stack

| Domain | Technology / Library | Purpose |
| :--- | :--- | :--- |
| **Agent Orchestration** | **LangGraph** (LangChain) | StateGraph execution, dynamic DAG scheduling, ReAct cycles |
| **Reasoning Engine** | **GPT-4o / Claude 3.5 Sonnet / DeepSeek-R1** | Supervisor planning and complex spatial relational reasoning |
| **Code Generation** | **Qwen-2.5-Coder-32B / Claude 3.5 Sonnet** | Generating verified Executable Spatial Programs (ESPs) |
| **Vector Embeddings** | **BAAI/BGE-M3** or **Qwen3-Embedding-8B** | Dense semantic retrieval for datasets and knowledge graph nodes |
| **Knowledge Graph** | **Neo4j** & **NetworkX** | Marine S-GMKG ontology storage and BFS subgraph extraction |
| **Geospatial Storage** | **PostgreSQL 16 + PostGIS 3.4 + PGRaster** | Spatial vector data, raster catalog, and geospatial SQL queries |
| **Raster Engine** | **Xarray, Rioxarray, GDAL, Rasterio** | In-memory spatial analysis, thermal front detection, and algebra |
| **Tile Streaming** | **TiTiler + Cloud-Optimized GeoTIFFs (COG)** | On-demand dynamic tile generation for high-resolution rasters |
| **Execution Sandbox** | **Docker with gVisor runtime (`runsc`)** | Secure, isolated execution of LLM-generated Python scripts |
| **Frontend Framework** | **Next.js 14 / Vite + React + TypeScript** | Web application shell and responsive UI layout |
| **Map Visualization** | **MapLibre GL + Deck.gl** | GPU-accelerated WebGL vector rendering and raster tile heatmaps |
| **Vernacular Audio** | **Bhashini Open APIs / Indic-TTS** | Speech-to-Text and Text-to-Speech in coastal Indian languages |
| **Monitoring & Tracing**| **LangSmith / OpenTelemetry / Prometheus** | ReAct agent trajectory tracing, latency profiling, error logging |

---

## 12. Verification & Validation Checklist

- [ ] **Data Completeness**: Validate automated ingestion across all core parameters (SST, Chlorophyll-a, Bathymetry, Winds, Waves, MPAs).
- [ ] **Graph Integrity**: Ensure Marine S-GMKG contains complete semantic paths from all input sensor rasters to target advisories.
- [ ] **Execution Safety**: Verify that sandboxed execution blocks arbitrary code, filesystem writes outside `/tmp`, and unauthorized network calls.
- [ ] **Quantitative Performance**: Achieve $PR \ge 95\%$, $AC \ge 90\%$, and $HS \ge 85\%$ on the 150-query marine benchmark.
- [ ] **Low-Bandwidth Usability**: Ensure compressed voice responses and map vector tiles load smoothly over 2G/3G maritime mobile networks.
- [ ] **Stakeholder Alignment**: Confirm that generated advisories reflect Indian coastal regulations (e.g., monsoonal fishing bans, Maritime Zones of India Act, wildlife protection acts).
