import concurrent.futures
import json
import os
import queue
import threading
import time
from typing import Any, Dict, List, Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agents.llm_client import llm_helper
from app.agents.supervisor import supervisor
from app.config import REGION_BOUNDS, get_settings
from app.kg.graph_store import marine_kg
from app.models.state import QueryRequest, QueryResponse, ScenarioSimulationRequest, VesselClassType
from app.providers.static_ground_truth import IMBL_LINES, INDIAN_PORTS, MARINE_PROTECTED_AREAS, OPERATIONAL_EXCLUSIONS
from app.rag import knowledge_retriever
from app.rag.corpus import KB_DOCUMENTS
from app.store import audit_store

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="Multi-Agent Geospatial Reasoning & Conversational Marine Advisory Platform",
    version=settings.app_version,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request models for new endpoints
# ---------------------------------------------------------------------------
class FeedbackRequest(BaseModel):
    session_id: Optional[str] = None
    query: str = ""
    persona: str = "fisherman"
    rating: Literal[-1, 1]
    comment: str = Field(default="", max_length=500)


class BulletinDraftRequest(BaseModel):
    region: str = "bay_of_bengal"
    vessel_class: VesselClassType = "class_b"


class BulletinDecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    officer: str = Field(min_length=2, max_length=80)
    note: str = Field(default="", max_length=500)
    body: Optional[str] = Field(default=None, max_length=6000)


class EvalRunRequest(BaseModel):
    limit: Optional[int] = Field(default=40, ge=5, le=200)


def _check_region(region: str) -> None:
    if region not in REGION_BOUNDS:
        raise HTTPException(status_code=400, detail=f"Unknown region '{region}'. Valid: {sorted(REGION_BOUNDS)}")


def _query_kwargs(req: QueryRequest) -> Dict[str, Any]:
    region = req.target_region or "bay_of_bengal"
    _check_region(region)
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query must not be empty.")
    return dict(
        query=req.query.strip()[:1000],
        session_id=req.session_id,
        persona=req.persona,
        vessel_class=req.vessel_class,
        language=req.language,
        region=region,
        hour_offset=req.hour_offset,
        bbox=req.bbox,
        vessel_coords=req.vessel_coords,
    )


# ---------------------------------------------------------------------------
# Core endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
        "llm_enabled": llm_helper.is_available,
        "llm_model": settings.gemini_model if llm_helper.is_available else None,
        "kg_nodes": len(marine_kg.graph.nodes),
        "kg_edges": len(marine_kg.graph.edges),
        "kb_passages": len(KB_DOCUMENTS),
        "tier2": {
            "copernicus": bool(settings.copernicus_username and settings.copernicus_password),
            "fes_tide_atlas": bool(settings.fes_model_dir),
        },
        "tier3": {
            "mosdac": bool(settings.mosdac_username and settings.mosdac_password),
            "imd": bool(settings.imd_api_key),
            "incois": bool(settings.incois_pfz_api_url),
        },
    }


@app.get("/api/regions")
def list_regions():
    return [
        {"id": rid, "label": r["label"], "bbox": r["bbox"], "coast": r["coast"], "default_harbor_id": r["default_harbor_id"]}
        for rid, r in REGION_BOUNDS.items()
    ]


@app.post("/api/query", response_model=QueryResponse)
def handle_user_query(req: QueryRequest):
    kwargs = _query_kwargs(req)
    try:
        return supervisor.process_query(**kwargs)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/query/stream")
def handle_user_query_stream(req: QueryRequest):
    """Server-Sent Events: emits each agent step as it completes, then the final advisory."""
    kwargs = _query_kwargs(req)
    events: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue()

    def worker() -> None:
        try:
            resp = supervisor.process_query(**kwargs, on_event=events.put)
            events.put({"type": "result", "data": resp.model_dump()})
        except Exception as exc:  # surfaced to the client as an SSE error event
            events.put({"type": "error", "detail": str(exc)})
        finally:
            events.put(None)

    threading.Thread(target=worker, daemon=True).start()

    def gen():
        yield f"data: {json.dumps({'type': 'start', 'ts': time.time()})}\n\n"
        while True:
            try:
                item = events.get(timeout=15)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if item is None:
                break
            yield f"data: {json.dumps(item, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/layers")
def get_default_layers(
    region: str = "bay_of_bengal",
    vessel_class: VesselClassType = "class_b",
    hour_offset: int = Query(default=0, ge=0, le=72),
):
    """Returns live spatial layers, A* safe route, tides, and forecast series for the map console."""
    _check_region(region)
    retrieval = supervisor.data_retrieval_agent.retrieve(region=region, hour_offset=hour_offset)
    spatial = supervisor.spatial_analysis_agent.execute_spatial_workflow(retrieval, vessel_class=vessel_class)
    if spatial["hazards"]["overall_go_nogo"] == "NO-GO":
        spatial["safe_route"].update({"route_available": False, "waypoints": [], "status": "HOLD"})
        spatial["geojson"]["features"] = [f for f in spatial["geojson"]["features"] if f["properties"].get("layer") != "safe_route"]
    live_count = sum(1 for p in retrieval["provenance"] if p.get("is_live"))
    total_count = max(1, len(retrieval["provenance"]))
    return {
        "region": region,
        "target_time": retrieval["metadata"]["target_time"],
        "hour_offset": hour_offset,
        "geojson": spatial["geojson"],
        "key_metrics": {
            "reference_harbor": retrieval["harbor"]["name"],
            "sst_core_temp": f"{spatial['fronts']['sst_mean_c']:.1f}°C",
            "wave_hs_m": f"{spatial['hazards']['mean_wave_hs_m']}m",
            "wind_knots": f"{retrieval['atmospheric_hazards']['max_wind_knots']} kt",
            "lightning_risk": retrieval["atmospheric_hazards"]["lightning_risk"],
            "go_nogo_status": spatial["hazards"]["overall_go_nogo"],
            "vessel_label": spatial["hazards"].get("vessel_label"),
            "safe_pfz_count": spatial["safe_zones_count"],
            "active_pfz_count": len(spatial["evaluated_pfzs"]),
            "eddy_cores_count": len(spatial.get("eddies", {}).get("eddies", [])),
            "max_gradient": spatial["fronts"]["max_gradient_c_per_km"],
            "mean_chl": spatial["plumes"]["mean_chl_mg_m3"],
            "model_confidence": f"Live ({live_count}/{total_count} feeds)" if live_count > 0 else "Fallback (Climatology)",
        },
        "tide_summary": retrieval["tide_summary"],
        "alerts": spatial["hazards"]["alerts"],
        "safe_route": spatial["safe_route"],
        "pfzs": spatial["evaluated_pfzs"],
        "forecast_series": retrieval["telemetry"]["forecast_series"],
        "diagnostics": spatial["diagnostics"],
        "provenance": retrieval["provenance"],
    }


@app.get("/api/alerts")
def get_proactive_alerts(
    region: str = "bay_of_bengal",
    vessel_class: VesselClassType = "class_b",
    lon: Optional[float] = Query(default=None),
    lat: Optional[float] = Query(default=None),
):
    """Proactive safety, lightning, cyclone, tide, and optional GPS geofence proximity check."""
    _check_region(region)
    retrieval = supervisor.data_retrieval_agent.retrieve(region=region, hour_offset=0)
    coords = [lon, lat] if (lon is not None and lat is not None) else None
    spatial = supervisor.spatial_analysis_agent.execute_spatial_workflow(
        retrieval, vessel_class=vessel_class, vessel_coords=coords
    )
    return {
        "region": region,
        "harbor": retrieval["harbor"]["name"],
        "vessel_class": vessel_class,
        "overall_go_nogo": spatial["hazards"]["overall_go_nogo"],
        "alerts": spatial["hazards"]["alerts"],
        "tide_summary": retrieval["tide_summary"],
        "provenance": retrieval["provenance"],
    }


# ---------------------------------------------------------------------------
# National coastal status board (all sectors in parallel, cached)
# ---------------------------------------------------------------------------
_overview_cache: Dict[str, Any] = {}
_overview_lock = threading.Lock()


def _sector_status(region: str, vessel_class: str) -> Dict[str, Any]:
    meta = REGION_BOUNDS[region]
    try:
        r = supervisor.data_retrieval_agent.retrieve(region=region, hour_offset=0)
        s = supervisor.spatial_analysis_agent.execute_spatial_workflow(
            r, vessel_class=vessel_class, execution_plan=["MarineHazardBuffer", "ThermalFrontExtraction", "ChlorophyllBloomDelineation"]
        )
        hz = s["hazards"]
        alerts = hz["alerts"]
        return {
            "region": region,
            "label": meta["label"],
            "coast": meta["coast"],
            "harbor": r["harbor"]["name"],
            "state": r["harbor"]["state"],
            "coords": r["harbor"]["coords"],
            "verdict": hz["overall_go_nogo"],
            "wave_hs_m": hz["mean_wave_hs_m"],
            "max_wave_hs_m": hz["max_wave_hs_m"],
            "wind_kt": r["atmospheric_hazards"]["max_wind_knots"],
            "gust_kt": r["atmospheric_hazards"]["max_gust_knots"],
            "lightning_risk": r["atmospheric_hazards"]["lightning_risk"],
            "sst_c": s["fronts"]["sst_mean_c"],
            "chl_mg_m3": s["plumes"]["mean_chl_mg_m3"],
            "tide_phase": r["tide_summary"].get("tide_phase"),
            "alert_count": len(alerts),
            "top_alert": alerts[0]["message"] if alerts else None,
            "vessels_active": r["harbor"]["vessels_active"],
            "live_feeds": r["metadata"]["live_feeds"],
            "total_feeds": r["metadata"]["total_feeds"],
            "ok": True,
        }
    except Exception as exc:
        return {"region": region, "label": meta["label"], "coast": meta["coast"], "verdict": "UNKNOWN", "ok": False, "error": str(exc)}


@app.get("/api/overview")
def national_overview(vessel_class: VesselClassType = "class_b", refresh: bool = False):
    key = vessel_class
    with _overview_lock:
        cached = _overview_cache.get(key)
        if cached and not refresh and time.time() - cached["generated_ts"] < 600:
            return cached
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as ex:
        sectors = list(ex.map(lambda rid: _sector_status(rid, vessel_class), REGION_BOUNDS.keys()))
    counts = {v: sum(1 for s in sectors if s["verdict"] == v) for v in ("SAFE", "CAUTION", "NO-GO", "UNKNOWN")}
    payload = {
        "vessel_class": vessel_class,
        "generated_ts": time.time(),
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "counts": counts,
        "fleet_exposed": sum(s.get("vessels_active", 0) for s in sectors if s["verdict"] in ("CAUTION", "NO-GO")),
        "sectors": sectors,
    }
    with _overview_lock:
        _overview_cache[key] = payload
    return payload


# ---------------------------------------------------------------------------
# Knowledge graph, knowledge base & reference data
# ---------------------------------------------------------------------------
@app.get("/api/kg/graph")
def get_knowledge_graph():
    return marine_kg.get_full_graph_serialized()


@app.get("/api/kg/subgraph")
def get_kg_subgraph(intent: str = "pfz_search"):
    return marine_kg.retrieve_subgraph_for_intent(intent)


@app.get("/api/kb")
def list_knowledge_base():
    return {
        "categories": knowledge_retriever.categories(),
        "documents": [{k: d[k] for k in ("id", "title", "category", "source", "text")} for d in KB_DOCUMENTS],
    }


@app.get("/api/kb/search")
def search_knowledge_base(q: str = Query(min_length=2, max_length=300), k: int = Query(default=5, ge=1, le=10)):
    return {"query": q, "results": knowledge_retriever.search(q, k=k)}


@app.get("/api/ports")
def get_ports():
    return {
        "ports": INDIAN_PORTS,
        "protected_areas": MARINE_PROTECTED_AREAS,
        "imbl_lines": IMBL_LINES,
        "operational_exclusions": OPERATIONAL_EXCLUSIONS,
    }


# ---------------------------------------------------------------------------
# Scenario simulation
# ---------------------------------------------------------------------------
@app.post("/api/simulate")
def run_scenario_simulation(req: ScenarioSimulationRequest):
    """Runs What-If climate/storm perturbation through live grids and verified tools, compared to baseline."""
    _check_region(req.target_region)
    sst_delta = req.intensity_delta if req.scenario_type == "sst_warming" else 0.0
    hour_offset = 24 if req.scenario_type in ("cyclone_shift", "monsoon_surge") else 0

    common = dict(persona="researcher", vessel_class=req.vessel_class, language="en", region=req.target_region, log=False)
    baseline = supervisor.process_query(query="Baseline PFZ and sea state synopsis", hour_offset=0, **common)
    response = supervisor.process_query(
        query=f"Scenario simulation: {req.scenario_type} delta {req.intensity_delta} PFZ synopsis",
        hour_offset=hour_offset,
        sst_anomaly=sst_delta,
        **common,
    )

    def summary(r: QueryResponse) -> Dict[str, Any]:
        return {
            "go_nogo_status": r.key_metrics.get("go_nogo_status"),
            "sst_core_temp": r.key_metrics.get("sst_core_temp"),
            "safe_pfz_count": r.key_metrics.get("safe_pfz_count"),
            "active_pfz_count": r.key_metrics.get("active_pfz_count"),
            "wave_hs_m": r.key_metrics.get("wave_hs_m"),
            "wind_knots": r.key_metrics.get("wind_knots"),
            "safe_route_km": r.safe_route.get("total_distance_km") if r.safe_route else 0.0,
        }

    return {
        "scenario": req.scenario_type,
        "intensity_delta": req.intensity_delta,
        "baseline": summary(baseline),
        "simulation_impact": {
            **summary(response),
            "mean_sst_shift": f"+{sst_delta:.1f}°C" if sst_delta > 0 else "0.0°C (+24h forecast window)",
        },
        "updated_advisory": response.advisory_text,
        "updated_geojson": response.spatial_data,
        "alerts": response.alerts,
    }


# ---------------------------------------------------------------------------
# Human-in-the-loop bulletins, feedback & analytics
# ---------------------------------------------------------------------------
@app.post("/api/bulletins/draft")
def draft_bulletin(req: BulletinDraftRequest):
    _check_region(req.region)
    resp = supervisor.process_query(
        query="Prepare a port authority sea-state bulletin with alerts and recommended signal",
        persona="authority",
        vessel_class=req.vessel_class,
        language="en",
        region=req.region,
        hour_offset=0,
        log=False,
    )
    harbor = resp.key_metrics.get("reference_harbor", "")
    verdict = resp.key_metrics.get("go_nogo_status", "")
    return audit_store.create_bulletin({
        "region": req.region,
        "harbor": harbor,
        "vessel_class": req.vessel_class,
        "verdict": verdict,
        "title": f"Sea-state bulletin — {harbor} — {verdict}",
        "body": resp.advisory_text,
        "alerts": resp.alerts,
    })


@app.get("/api/bulletins")
def list_bulletins(limit: int = Query(default=50, ge=1, le=200)):
    return audit_store.list_bulletins(limit)


@app.post("/api/bulletins/{bulletin_id}/decision")
def decide_bulletin(bulletin_id: int, req: BulletinDecisionRequest):
    existing = audit_store.get_bulletin(bulletin_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Bulletin not found")
    if existing["status"] != "DRAFT":
        raise HTTPException(status_code=409, detail=f"Bulletin already {existing['status']}")
    return audit_store.decide_bulletin(bulletin_id, req.decision, req.officer.strip(), req.note, req.body)


@app.post("/api/feedback")
def submit_feedback(req: FeedbackRequest):
    fid = audit_store.add_feedback(req.session_id, req.query[:500], req.persona, req.rating, req.comment)
    return {"id": fid, "status": "recorded"}


@app.get("/api/stats")
def usage_stats():
    return audit_store.stats()


# ---------------------------------------------------------------------------
# Evaluation harness (runs in background, polled by the UI)
# ---------------------------------------------------------------------------
_eval_state: Dict[str, Any] = {"status": "idle", "progress": 0, "total": 0, "report": None, "error": None}
_eval_lock = threading.Lock()


@app.post("/api/eval/run")
def start_evaluation(req: EvalRunRequest):
    from eval.benchmark import run_benchmark

    with _eval_lock:
        if _eval_state["status"] == "running":
            raise HTTPException(status_code=409, detail="Evaluation already running")
        _eval_state.update({"status": "running", "progress": 0, "total": 0, "error": None, "started_ts": time.time()})

    def progress(i: int, n: int) -> None:
        _eval_state.update({"progress": i, "total": n})

    def worker() -> None:
        try:
            report = run_benchmark(limit=req.limit, enforce_gates=False, on_progress=progress, verbose=False)
            _eval_state.update({"status": "done", "report": report})
        except Exception as exc:
            _eval_state.update({"status": "error", "error": str(exc)})

    threading.Thread(target=worker, daemon=True).start()
    return {"status": "running"}


@app.get("/api/eval/status")
def evaluation_status():
    return _eval_state


# ---------------------------------------------------------------------------
# Static PWA
# ---------------------------------------------------------------------------
frontend_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend"))
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
