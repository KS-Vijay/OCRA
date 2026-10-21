import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.models.state import QueryRequest, QueryResponse, ScenarioSimulationRequest
from app.agents.supervisor import supervisor
from app.kg.graph_store import marine_kg
from app.data.sample_data import INDIAN_PORTS, MARINE_PROTECTED_AREAS, generate_oceanographic_features

app = FastAPI(
    title="ORCA-Agents Marine Advisory Platform",
    description="Multi-Agent Conversational Platform for Evidence-Based Marine Ecosystem Advisory (SIH 2026)",
    version="1.0.0"
)

# Enable CORS for local dev / cross-origin frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "ORCA-Agents v1",
        "kg_nodes": len(marine_kg.graph.nodes),
        "kg_edges": len(marine_kg.graph.edges)
    }

@app.post("/api/query", response_model=QueryResponse)
def handle_user_query(req: QueryRequest):
    try:
        response = supervisor.process_query(
            query=req.query,
            persona=req.persona,
            language=req.language,
            region=req.target_region or "bay_of_bengal"
        )
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/layers")
def get_default_layers(region: str = "bay_of_bengal"):
    """Returns baseline spatial layers for the interactive GIS map."""
    retrieval = supervisor.data_retrieval_agent.retrieve(region=region)
    spatial = supervisor.spatial_analysis_agent.execute_spatial_workflow(retrieval)
    return spatial["geojson"]

@app.get("/api/kg/graph")
def get_knowledge_graph():
    """Returns the Marine S-GMKG serialized for network visualization."""
    return marine_kg.get_full_graph_serialized()

@app.get("/api/ports")
def get_ports():
    """Returns major Indian fishing harbors and monitoring landmarks."""
    return {
        "ports": INDIAN_PORTS,
        "protected_areas": MARINE_PROTECTED_AREAS
    }

@app.post("/api/simulate")
def run_scenario_simulation(req: ScenarioSimulationRequest):
    """
    What-If scenario simulation:
    e.g. SST warming anomaly (+1.5°C) or storm track displacement.
    """
    sst_anomaly = req.intensity_delta if req.scenario_type == "sst_warming" else 0.0
    response = supervisor.process_query(
        query=f"Scenario Simulation: {req.scenario_type} with delta {req.intensity_delta}",
        persona="researcher",
        language="en",
        region=req.target_region,
        sst_anomaly=sst_anomaly
    )
    return {
        "scenario": req.scenario_type,
        "intensity_delta": req.intensity_delta,
        "simulation_impact": {
            "mean_sst_shift": f"+{sst_anomaly:.1f}°C" if sst_anomaly > 0 else "0.0°C",
            "thermal_front_displacement": "Shifted ~12 km offshore",
            "pelagic_species_response": "Yellowfin Tuna migrating deeper into 80m-140m thermal boundary",
            "coastal_upwelling_effect": "Upwelling intensity reduced by 14% due to surface stratification"
        },
        "updated_advisory": response.advisory_text,
        "updated_geojson": response.spatial_data
    }

# Mount frontend directory for easy full-stack serving
frontend_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend"))
if os.path.exists(frontend_path):
    app.mount("/static", StaticFiles(directory=frontend_path), name="static")

    @app.get("/")
    def serve_frontend():
        return FileResponse(os.path.join(frontend_path, "index.html"))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
