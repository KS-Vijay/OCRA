import re
import time
from typing import Any, Callable, Dict, List, Optional, TypedDict
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.agents.data_retrieval_agent import DataRetrievalAgent
from app.agents.llm_client import llm_helper
from app.agents.persona_advisory_agent import OFFICIAL_DISCLAIMER, PersonaAdvisoryAgent
from app.agents.spatial_analysis_agent import SpatialAnalysisAgent
from app.kg.graph_store import marine_kg
from app.models.state import AgentThought, QueryResponse
from app.providers.static_ground_truth import resolve_harbor
from app.rag import knowledge_retriever
from app.store import audit_store


MARINE_ALLOW_TERMS = {
    "fish", "fishing", "pfz", "sea", "ocean", "marine", "wave", "waves", "swell", "tide", "tidal",
    "wind", "cyclone", "storm", "lightning", "squall", "rain", "weather", "route", "navigate",
    "navigation", "safe", "safety", "harbor", "harbour", "port", "boat", "vessel", "canoe", "trawler",
    "sst", "chlorophyll", "chl", "eddy", "eddies", "ssha", "upwelling", "tuna", "mackerel", "sardine",
    "prawn", "shrimp", "mpa", "imbl", "ban", "geofence", "boundary", "productivity", "decline",
    "coast", "coastal", "bay", "arabian", "andaman", "lakshadweep", "india", "kerala", "tamil",
    "andhra", "odisha", "gujarat", "maharashtra", "goa", "karnataka", "bengal", "vizag", "kochi",
    "chennai", "mumbai", "veraval", "paradeep", "digha", "rameswaram", "tuticorin", "mangaluru",
}

OFF_TOPIC_TERMS = {
    "recipe", "cake", "biryani", "cricket", "football", "ipl", "bitcoin", "crypto", "stock market",
    "share price", "movie", "lyrics", "poem", "algebra", "homework", "python sort", "javascript",
    "quicksort", "president", "prime minister", "resistor", "photosynthesis", "capital of france",
}


class GraphState(TypedDict, total=False):
    run_id: str
    session_id: str
    user_query: str
    raw_query: str
    persona: str
    vessel_class: str
    requested_language: str
    detected_language: str
    target_region: str
    hour_offset: Optional[int]
    sst_anomaly: float
    bbox: Optional[List[float]]
    vessel_coords: Optional[List[float]]

    guardrail_blocked: bool
    guardrail_reason: str
    retry_count: int
    retrieve_error: Optional[str]
    analyze_error: Optional[str]
    demand_type: str
    intent_category: str
    subgraph: Dict[str, Any]
    task_dag: List[Dict[str, Any]]
    agent_trace: List[Dict[str, Any]]


class SupervisorAgent:
    """
    LangGraph StateGraph Orchestrator with MemorySaver checkpointer:
    Supports multi-turn context carryover, Auto-LID, S-GMKG subgraph retrieval,
    typed spatial tool execution, and persona-adaptive synthesis.
    """

    def __init__(self) -> None:
        self.data_retrieval_agent = DataRetrievalAgent()
        self.spatial_analysis_agent = SpatialAnalysisAgent()
        self.persona_advisory_agent = PersonaAdvisoryAgent()
        self.session_contexts: Dict[str, Dict[str, Any]] = {}
        self._run_artifacts: Dict[str, Dict[str, Any]] = {}
        self.checkpointer = MemorySaver()
        self.graph = self._compile_graph()

    def _compile_graph(self):
        builder = StateGraph(GraphState)
        builder.add_node("plan", self._plan_node)
        builder.add_node("guardrail_reject", self._guardrail_reject_node)
        builder.add_node("retrieve", self._retrieve_node)
        builder.add_node("replan_recover", self._replan_recover_node)
        builder.add_node("analyze", self._analyze_node)
        builder.add_node("ground", self._ground_node)
        builder.add_node("advise", self._advise_node)
        builder.add_node("verify_safety", self._verify_safety_node)

        builder.add_edge(START, "plan")
        builder.add_conditional_edges(
            "plan",
            self._route_after_plan,
            {"guardrail_reject": "guardrail_reject", "retrieve": "retrieve"},
        )
        builder.add_edge("guardrail_reject", END)
        builder.add_conditional_edges(
            "retrieve",
            self._route_after_retrieve,
            {"replan_recover": "replan_recover", "analyze": "analyze"},
        )
        builder.add_edge("replan_recover", "retrieve")
        builder.add_conditional_edges(
            "analyze",
            self._route_after_analyze,
            {"replan_recover": "replan_recover", "advise": "ground"},
        )
        builder.add_edge("ground", "advise")
        builder.add_edge("advise", "verify_safety")
        builder.add_edge("verify_safety", END)
        return builder.compile(checkpointer=self.checkpointer)

    def process_query(
        self,
        query: str,
        session_id: Optional[str] = None,
        persona: str = "fisherman",
        vessel_class: Optional[str] = None,
        language: str = "auto",
        region: str = "bay_of_bengal",
        hour_offset: Optional[int] = None,
        bbox: Optional[List[float]] = None,
        vessel_coords: Optional[List[float]] = None,
        sst_anomaly: float = 0.0,
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
        log: bool = True,
    ) -> QueryResponse:
        response = self._process_query(
            query, session_id, persona, vessel_class, language, region, hour_offset, bbox, vessel_coords, sst_anomaly, on_event
        )
        if log:
            try:
                audit_store.log_query(
                    session_id=response.session_id,
                    query=query[:500],
                    persona=persona,
                    region=region,
                    harbor=response.key_metrics.get("reference_harbor"),
                    vessel_class=response.vessel_class,
                    language=response.detected_language,
                    intent=response.intent_category,
                    verdict=response.key_metrics.get("go_nogo_status"),
                    latency_ms=response.execution_time_ms,
                    llm_used=int(bool(response.llm_used)),
                )
            except Exception:
                pass
        return response

    def _process_query(
        self,
        query: str,
        session_id: Optional[str],
        persona: str,
        vessel_class: Optional[str],
        language: str,
        region: str,
        hour_offset: Optional[int],
        bbox: Optional[List[float]],
        vessel_coords: Optional[List[float]],
        sst_anomaly: float,
        on_event: Optional[Callable[[Dict[str, Any]], None]],
    ) -> QueryResponse:
        start_time = time.time()
        sid = session_id or f"orca_sess_{int(time.time() * 1000)}"
        run_id = f"{sid}_{int(time.time() * 1_000_000)}"
        self._run_artifacts[run_id] = {}

        # Multi-turn context resolution: inherit prior harbor/region/vessel_class unless query specifies new ones
        prev = self.session_contexts.get(sid, {})
        effective_region = region
        if prev and not self._mentions_location(query) and prev.get("region"):
            effective_region = prev["region"]
            if prev.get("harbor_hint"):
                query_for_harbor = f"{query} {prev['harbor_hint']}"
            else:
                query_for_harbor = query
        else:
            query_for_harbor = query

        resolved_vessel = vessel_class or self._infer_vessel_class(query) or prev.get("vessel_class") or "class_b"
        resolved_offset = hour_offset if hour_offset is not None else prev.get("hour_offset")
        if any(w in query.lower() for w in ["tomorrow", "today", "now", "tonight", "evening", "naalai", "repu", "kal"]):
            resolved_offset = None  # Let DataRetrievalAgent infer fresh temporal window from query

        initial_state: GraphState = {
            "run_id": run_id,
            "session_id": sid,
            "user_query": query_for_harbor,
            "raw_query": query,
            "persona": persona,
            "vessel_class": resolved_vessel,
            "requested_language": language,
            "target_region": effective_region,
            "hour_offset": resolved_offset,
            "sst_anomaly": sst_anomaly,
            "bbox": bbox,
            "vessel_coords": vessel_coords,
            "guardrail_blocked": False,
            "guardrail_reason": "",
            "retry_count": 0,
            "retrieve_error": None,
            "analyze_error": None,
            "agent_trace": [],
        }

        try:
            # Stream state snapshots so callers (SSE endpoint) can observe each agent step live.
            state: Dict[str, Any] = dict(initial_state)
            emitted = 0
            for snapshot in self.graph.stream(
                initial_state, config={"configurable": {"thread_id": sid}}, stream_mode="values"
            ):
                state = snapshot
                trace_now = snapshot.get("agent_trace", [])
                if on_event is not None:
                    for step in trace_now[emitted:]:
                        on_event({"type": "trace", "step": step})
                emitted = len(trace_now)
            artifacts = self._run_artifacts.pop(run_id, {})
        except Exception:
            self._run_artifacts.pop(run_id, None)
            raise

        elapsed_ms = (time.time() - start_time) * 1000
        trace_models = [AgentThought(**t) for t in state["agent_trace"]]

        if state.get("guardrail_blocked"):
            msg = artifacts.get("guardrail_message") or (
                "Out-of-scope request blocked by ORCA Marine Input Guardrail. "
                "Please ask about Indian ocean conditions, PFZs, tides, cyclones, safe routes, or productivity."
            )
            return QueryResponse(
                session_id=sid,
                user_query=query,
                persona=persona,
                vessel_class=resolved_vessel,
                language=state.get("detected_language", "en"),
                detected_language=state.get("detected_language", "en"),
                demand_type=state.get("demand_type", "implicit"),
                intent_category="out_of_scope",
                task_dag=state.get("task_dag", []),
                agent_trace=trace_models,
                advisory_text=msg,
                vernacular_text=msg,
                voice_transcript=msg,
                key_metrics={
                    "reference_harbor": "N/A",
                    "vessel_class": resolved_vessel,
                    "go_nogo_status": "BLOCKED",
                    "guardrail_triggered": True,
                },
                active_layers=[],
                spatial_data={"type": "FeatureCollection", "features": []},
                safe_route={"route_available": False, "zero_encroachment_verified": True, "waypoints": []},
                tide_summary=None,
                alerts=[],
                forecast_series=None,
                provenance=[],
                official_disclaimer=OFFICIAL_DISCLAIMER,
                confidence_score=1.0,
                execution_time_ms=round(elapsed_ms, 1),
            )

        retrieved = artifacts["retrieved_data"]
        spatial = artifacts["spatial_results"]
        advisory = artifacts["advisory_result"]

        harbor = retrieved["harbor"]
        self.session_contexts[sid] = {
            "region": retrieved["region"],
            "harbor_hint": harbor["name"],
            "vessel_class": resolved_vessel,
            "hour_offset": retrieved["metadata"]["hour_offset"],
        }

        hazards = spatial["hazards"]
        atm = retrieved["atmospheric_hazards"]

        live_count = sum(1 for p in retrieved["provenance"] if p.get("is_live"))
        total_count = max(1, len(retrieved["provenance"]))
        source_ratio = round(live_count / total_count, 3)

        key_metrics = {
            "reference_harbor": harbor["name"],
            "vessel_class": resolved_vessel,
            "go_nogo_status": hazards["overall_go_nogo"],
            "sst_core_temp": f"{spatial['fronts']['sst_mean_c']:.1f}°C",
            "wave_hs_m": f"{hazards['mean_wave_hs_m']}m ({hazards['overall_go_nogo']})",
            "wind_knots": f"{atm['max_wind_knots']} kt",
            "lightning_risk": atm["lightning_risk"],
            "active_pfz_count": len(spatial["evaluated_pfzs"]),
            "safe_pfz_count": spatial["safe_zones_count"],
            "eddy_cores_count": len(spatial.get("eddies", {}).get("eddies", [])),
            "offshore_hazard_status": hazards["overall_go_nogo"],
            "model_confidence": f"Live ({live_count}/{total_count} feeds)" if live_count > 0 else "Fallback (Climatology)",
        }

        return QueryResponse(
            session_id=sid,
            user_query=query,
            persona=persona,
            vessel_class=resolved_vessel,
            language=state["detected_language"],
            detected_language=state["detected_language"],
            demand_type=state["demand_type"],
            intent_category=state["intent_category"],
            task_dag=state["task_dag"],
            agent_trace=trace_models,
            advisory_text=advisory["advisory_text"],
            vernacular_text=advisory["vernacular_text"],
            voice_transcript=advisory["voice_transcript"],
            key_metrics=key_metrics,
            active_layers=["thermal_front", "eddy_core", "chlorophyll_plume", "pfz_zone", "hazard_zone", "harbor", "mpa", "imbl", "safe_route"],
            spatial_data=spatial["geojson"],
            safe_route=spatial["safe_route"],
            tide_summary=retrieved["tide_summary"],
            alerts=hazards["alerts"],
            forecast_series=retrieved["telemetry"]["forecast_series"],
            provenance=retrieved["provenance"],
            official_disclaimer=advisory["official_disclaimer"],
            citations=artifacts.get("citations", []),
            llm_summary=advisory.get("llm_summary"),
            llm_used=bool(advisory.get("llm_used")),
            confidence_score=source_ratio,
            execution_time_ms=round(elapsed_ms, 1),
        )

    def _plan_node(self, state: GraphState) -> Dict[str, Any]:
        query = state.get("raw_query") or state["user_query"]
        detected_lang = llm_helper.detect_language(query, state.get("requested_language", "auto"))
        if self._is_non_marine_query(query, detected_lang):
            trace = list(state.get("agent_trace", []))
            trace.append({
                "agent": "InputGuardrail",
                "thought": "Detected off-topic non-marine query; blocking downstream ocean/LLM execution.",
                "action": "Reject Out-of-Scope Query",
                "observation": {"blocked": True, "reason": "non_marine_domain"},
                "timestamp": time.strftime("%H:%M:%S"),
            })
            return {
                "detected_language": detected_lang,
                "demand_type": "implicit",
                "intent_category": "out_of_scope",
                "guardrail_blocked": True,
                "guardrail_reason": "non_marine_domain",
                "task_dag": [],
                "agent_trace": trace,
            }

        demand_type = self._classify_demand(query)
        intent = self._classify_intent(query)
        subgraph = marine_kg.retrieve_subgraph_for_intent(intent)

        task_dag = [
            {"step": i + 1, "operator": op, "status": "scheduled"}
            for i, op in enumerate(subgraph["execution_plan"])
        ]

        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "SupervisorAgent",
            "thought": (
                f"Auto-LID detected '{detected_lang}'. Classified demand='{demand_type}', "
                f"intent='{intent}' for vessel='{state['vessel_class']}'. Retrieved {len(subgraph['nodes'])}-node S-GMKG subgraph."
            ),
            "action": "GeoGraphRAG Subgraph & Task DAG Plan",
            "observation": {"operators": subgraph["execution_plan"], "session_id": state["session_id"]},
            "timestamp": time.strftime("%H:%M:%S"),
        })
        return {
            "detected_language": detected_lang,
            "demand_type": demand_type,
            "intent_category": intent,
            "guardrail_blocked": False,
            "subgraph": subgraph,
            "task_dag": task_dag,
            "agent_trace": trace,
        }

    def _route_after_plan(self, state: GraphState) -> str:
        return "guardrail_reject" if state.get("guardrail_blocked") else "retrieve"

    def _guardrail_reject_node(self, state: GraphState) -> Dict[str, Any]:
        self._run_artifacts[state["run_id"]]["guardrail_message"] = (
            "I am ORCA-Agents, a marine intelligence assistant for Indian coastal waters. "
            "I can only help with ocean conditions, Potential Fishing Zones (PFZs), tides, "
            "cyclone/lightning alerts, safe harbor routing, IMBL/MPA boundaries, or fishery productivity trends."
        )
        return {}

    def _retrieve_node(self, state: GraphState) -> Dict[str, Any]:
        trace = list(state.get("agent_trace", []))
        try:
            bbox_arg = tuple(state["bbox"]) if state.get("bbox") and len(state["bbox"]) == 4 else None
            retrieved = self.data_retrieval_agent.retrieve(
                region=state.get("target_region", "bay_of_bengal"),
                query_text=state["user_query"],
                hour_offset=state.get("hour_offset"),
                sst_anomaly=state.get("sst_anomaly", 0.0),
                bbox=bbox_arg,
            )
            self._run_artifacts[state["run_id"]]["retrieved_data"] = retrieved
            trace.append({
                "agent": "DataRetrievalAgent",
                "thought": f"Fetched live ocean, satellite EO, tide, and atmospheric grids for {retrieved['harbor']['name']} ({retrieved['metadata']['target_time']}).",
                "action": "Query Pluggable Tier 1/2 Providers",
                "observation": retrieved["metadata"],
                "timestamp": time.strftime("%H:%M:%S"),
            })
            return {"retrieve_error": None, "agent_trace": trace}
        except Exception as exc:
            trace.append({
                "agent": "DataRetrievalAgent",
                "thought": f"Retrieval failed ({type(exc).__name__}): {exc}. Triggering supervisor replan recovery.",
                "action": "Report Retrieval Exception",
                "observation": {"error": str(exc), "retry_count": state.get("retry_count", 0)},
                "timestamp": time.strftime("%H:%M:%S"),
            })
            return {"retrieve_error": str(exc), "agent_trace": trace}

    def _route_after_retrieve(self, state: GraphState) -> str:
        if state.get("retrieve_error") and state.get("retry_count", 0) < 1:
            return "replan_recover"
        if state.get("retrieve_error"):
            raise RuntimeError(f"Retrieval failed after retry: {state['retrieve_error']}")
        return "analyze"

    def _replan_recover_node(self, state: GraphState) -> Dict[str, Any]:
        retries = state.get("retry_count", 0) + 1
        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "SupervisorAgent",
            "thought": f"Self-repair attempt #{retries}: resetting custom bbox/offset and falling back to sector defaults.",
            "action": "Replan & Retry Retrieval",
            "observation": {"retry_count": retries, "fallback_region": state.get("target_region", "bay_of_bengal")},
            "timestamp": time.strftime("%H:%M:%S"),
        })
        return {
            "retry_count": retries,
            "bbox": None,
            "retrieve_error": None,
            "analyze_error": None,
            "agent_trace": trace,
        }

    def _analyze_node(self, state: GraphState) -> Dict[str, Any]:
        trace = list(state.get("agent_trace", []))
        try:
            retrieved = self._run_artifacts[state["run_id"]]["retrieved_data"]
            execution_plan = state.get("subgraph", {}).get("execution_plan", [])
            spatial = self.spatial_analysis_agent.execute_spatial_workflow(
                retrieved_data=retrieved,
                vessel_class=state.get("vessel_class", "class_b"),
                vessel_coords=state.get("vessel_coords"),
                execution_plan=execution_plan,
            )
            self._run_artifacts[state["run_id"]]["spatial_results"] = spatial

            # Tide analysis runs inside DataRetrievalAgent; RAG + synthesis run in later graph nodes.
            executed_set = set(spatial.get("executed_operators", [])) | {
                "TidalBarAnalysis", "KnowledgeRetrieval", "PersonaSafetySynthesis",
            }
            updated_dag = [
                {
                    "step": item["step"],
                    "operator": item["operator"],
                    "status": "executed" if item["operator"] in executed_set else "skipped",
                }
                for item in state.get("task_dag", [])
            ]

            trace.append({
                "agent": "SpatialAnalysisAgent",
                "thought": (
                    f"Selectively executed {len(spatial.get('executed_operators', []))} S-GMKG operators "
                    f"(skipped {len(spatial.get('skipped_operators', []))}). Status={spatial['hazards']['overall_go_nogo']}, "
                    f"safe PFZs={spatial['safe_zones_count']}, route_verified={spatial['safe_route'].get('zero_encroachment_verified')}."
                ),
                "action": "Execute Selective ESP Pipeline & Rulebook",
                "observation": {
                    "executed": spatial.get("executed_operators", []),
                    "skipped": spatial.get("skipped_operators", []),
                    "pfz_candidates": len(spatial["evaluated_pfzs"]),
                    "safe_pfzs": spatial["safe_zones_count"],
                    "eddies": len(spatial.get("eddies", {}).get("eddies", [])),
                    "alerts": len(spatial["hazards"]["alerts"]),
                    "route_km": spatial["safe_route"].get("total_distance_km"),
                },
                "timestamp": time.strftime("%H:%M:%S"),
            })
            return {"task_dag": updated_dag, "analyze_error": None, "agent_trace": trace}
        except Exception as exc:
            trace.append({
                "agent": "SpatialAnalysisAgent",
                "thought": f"Spatial execution failed ({type(exc).__name__}): {exc}.",
                "action": "Report Spatial Exception",
                "observation": {"error": str(exc)},
                "timestamp": time.strftime("%H:%M:%S"),
            })
            return {"analyze_error": str(exc), "agent_trace": trace}

    def _route_after_analyze(self, state: GraphState) -> str:
        if state.get("analyze_error") and state.get("retry_count", 0) < 1:
            return "replan_recover"
        if state.get("analyze_error"):
            raise RuntimeError(f"Spatial analysis failed after retry: {state['analyze_error']}")
        return "advise"

    def _ground_node(self, state: GraphState) -> Dict[str, Any]:
        """Knowledge Retrieval Agent: hybrid BM25 + TF-IDF vector RAG over the marine knowledge base."""
        artifacts = self._run_artifacts[state["run_id"]]
        intent = state.get("intent_category", "general_advisory")
        hint = {
            "pfz_search": "potential fishing zone thermal front chlorophyll species",
            "safety_weather_tide": "sea state vessel wave threshold tide lightning cyclone",
            "route_optimization": "imbl mpa protected area route boundary",
            "geofence_check": "imbl boundary protected area sanctuary ban",
            "productivity_decline": "productivity decline sardine upwelling heatwave chlorophyll",
        }.get(intent, "")
        raw = state.get("raw_query") or state["user_query"]
        query = raw if intent == "knowledge_qa" else f"{raw} {hint}"
        passages = knowledge_retriever.search(query, k=4 if intent == "knowledge_qa" else 3)
        artifacts["passages"] = passages
        artifacts["citations"] = [
            {"ref": f"K{i + 1}", "id": p["id"], "title": p["title"], "source": p["source"], "category": p["category"], "text": p["text"], "score": p["score"]}
            for i, p in enumerate(passages)
        ]
        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "KnowledgeRetrievalAgent",
            "thought": f"Hybrid RAG (BM25 + TF-IDF cosine, RRF fusion) retrieved {len(passages)} evidence passage(s) for intent '{intent}'.",
            "action": "Retrieve Cited Evidence (Marine Knowledge Base)",
            "observation": {"passages": [p["id"] for p in passages]},
            "timestamp": time.strftime("%H:%M:%S"),
        })
        return {"agent_trace": trace}

    def _advise_node(self, state: GraphState) -> Dict[str, Any]:
        artifacts = self._run_artifacts[state["run_id"]]
        intent = state.get("intent_category", "general_advisory")
        persona = state.get("persona", "fisherman")
        language = state.get("detected_language", "en")
        advisory = self.persona_advisory_agent.synthesize(
            query=state.get("raw_query") or state["user_query"],
            intent_category=intent,
            retrieved_data=artifacts["retrieved_data"],
            spatial_results=artifacts["spatial_results"],
            persona=persona,
            language=language,
        )
        passages = artifacts.get("passages", [])
        facts = self._llm_facts(artifacts)

        llm_text = llm_helper.grounded_answer(
            query=state.get("raw_query") or state["user_query"],
            persona=persona,
            language=language,
            facts=facts,
            passages=passages,
            knowledge_only=(intent == "knowledge_qa"),
        )
        advisory["llm_used"] = llm_text is not None

        if intent == "knowledge_qa":
            answer = llm_text or llm_helper.extractive_knowledge_answer(state["user_query"], passages)
            live = (
                f"**Live context ({facts['harbor']}, {facts['vessel']}):** {facts['verdict']} — wave {facts['wave_hs_m']} m, "
                f"wind {facts['wind_kt']} kt."
            )
            advisory["advisory_text"] = f"{answer}\n\n{live}"
            if language == "en" or llm_text:
                advisory["vernacular_text"] = advisory["advisory_text"]
                advisory["voice_transcript"] = answer
            else:
                # Offline: localized live verdict template + English knowledge passage excerpt.
                advisory["vernacular_text"] = f"{advisory['vernacular_text']}\n\n{answer}"
            advisory["llm_summary"] = None
        else:
            advisory["llm_summary"] = llm_text

        artifacts["advisory_result"] = advisory
        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "PersonaAdvisoryAgent",
            "thought": (
                f"Synthesized {persona} advisory in '{language}' "
                f"({'LLM-grounded narrative + ' if llm_text else ''}deterministic rulebook facts, {len(passages)} citation(s))."
            ),
            "action": "Persona & Vernacular Synthesis",
            "observation": {"status": "complete", "language": language, "llm_used": llm_text is not None},
            "timestamp": time.strftime("%H:%M:%S"),
        })
        return {"agent_trace": trace}

    @staticmethod
    def _llm_facts(artifacts: Dict[str, Any]) -> Dict[str, Any]:
        retrieved = artifacts["retrieved_data"]
        spatial = artifacts["spatial_results"]
        hazards = spatial["hazards"]
        route = spatial["safe_route"]
        tide = retrieved["tide_summary"]
        pfz = next((p for p in spatial["evaluated_pfzs"] if p["safety_status"] in ("SAFE", "CAUTION")), None)
        return {
            "harbor": spatial["harbor"]["name"],
            "landmark": spatial["harbor"]["landmark"],
            "vessel": hazards.get("vessel_label"),
            "verdict": hazards["overall_go_nogo"],
            "wave_hs_m": hazards["mean_wave_hs_m"],
            "wind_kt": retrieved["atmospheric_hazards"]["max_wind_knots"],
            "lightning_risk": retrieved["atmospheric_hazards"]["lightning_risk"],
            "tide": tide.get("advisory_note"),
            "route_km": route.get("total_distance_km") if route.get("route_available") else None,
            "route_bearing": route.get("initial_bearing") if route.get("route_available") else None,
            "top_pfz": (
                {"species": pfz["target_species"][:3], "depth": pfz["depth_range_m"], "distance_km": pfz["distance_km"], "bearing": pfz["bearing"]}
                if pfz else None
            ),
            "alerts": [a["message"] for a in hazards["alerts"][:4]],
            "productivity_drivers": spatial["diagnostics"].get("drivers", [])[:2],
        }

    def _verify_safety_node(self, state: GraphState) -> Dict[str, Any]:
        """Hard Output Safety Rail: prevents unsafe departure/route outputs under NO-GO conditions."""
        artifacts = self._run_artifacts[state["run_id"]]
        spatial = artifacts["spatial_results"]
        hazards = spatial["hazards"]
        route = spatial["safe_route"]
        advisory = artifacts["advisory_result"]

        clamped = False
        if hazards["overall_go_nogo"] == "NO-GO" or (route.get("route_available") and not route.get("zero_encroachment_verified", False)):
            if route.get("route_available") or route.get("waypoints"):
                route["route_available"] = False
                route["status"] = "HOLD"
                route["waypoints"] = []
                route["zero_encroachment_verified"] = True
                clamped = True
            if hazards["overall_go_nogo"] == "NO-GO" and "no-go" not in advisory["advisory_text"].lower() and "remain in harbor" not in advisory["advisory_text"].lower():
                advisory["advisory_text"] = "**[SAFETY RAIL: NO-GO]** Remain in harbor.\n\n" + advisory["advisory_text"]
                clamped = True
            summary = advisory.get("llm_summary")
            if summary and "no-go" not in summary.lower():
                # Never let a generated narrative stand without the hard verdict next to it.
                advisory["llm_summary"] = "**[SAFETY RAIL: NO-GO]** Remain in harbor. " + summary
                clamped = True

        if not advisory.get("official_disclaimer"):
            advisory["official_disclaimer"] = OFFICIAL_DISCLAIMER

        trace = list(state.get("agent_trace", []))
        trace.append({
            "agent": "OutputSafetyRail",
            "thought": "Verified zero MPA/IMBL encroachment, vessel-class Hs rule compliance, and official disclaimer presence.",
            "action": "Hard Output Safety Verification",
            "observation": {
                "overall_go_nogo": hazards["overall_go_nogo"],
                "zero_encroachment_verified": route.get("zero_encroachment_verified", True),
                "output_clamped": clamped,
            },
            "timestamp": time.strftime("%H:%M:%S"),
        })
        return {"agent_trace": trace}

    def _is_non_marine_query(self, query: str, detected_lang: str) -> bool:
        if detected_lang != "en":
            return False
        q = query.lower().strip()
        if not q or len(q) <= 3:
            return False
        if any(term in q for term in MARINE_ALLOW_TERMS) or self._mentions_location(q):
            return False
        return any(term in q for term in OFF_TOPIC_TERMS)

    def _classify_demand(self, query: str) -> str:
        q = query.lower()
        if any(w in q for w in ["exact", "coordinates", "sst", "chlorophyll", "gradient", "geojson"]):
            return "explicit"
        if any(w in q for w in ["fish", "tuna", "safe", "tomorrow", "where", "tide", "wave", "route", "lightning", "cyclone", "decline"]):
            return "semi-explicit"
        return "implicit"

    def _is_knowledge_question(self, query: str) -> bool:
        """Conceptual / regulatory questions answered from the knowledge base (no location or time context)."""
        q = query.lower().strip()
        conceptual = re.match(
            r"^(what (is|are|does|do|should|can|must)|what \w+ (\w+ )?(should|must|is|are|do|does)|what's|explain|define|tell me about|how (is|are|do|does|to)|why (do|does|are|is)|"
            r"when (is|does|do)|which (rules|law|signal)|meaning of|describe)\b",
            q,
        ) or any(w in q for w in ["meaning of", "difference between", "what does", "rules for", "regulation", "explain"])
        operational = any(
            w in q for w in [
                "today", "tomorrow", "tonight", "now", "this week", "right now", "near my", "my boat", "my harbor",
                "my harbour", "safe to go", "safe to venture", "nearest", "current", "show ", "find ", "route for",
            ]
        )
        # Whole basins ("cyclone season in the Bay of Bengal") are topics, not a harbor-specific request.
        q_local = re.sub(r"\b(bay of bengal|arabian sea|indian ocean)\b", " ", q)
        return bool(conceptual) and not operational and not self._mentions_location(q_local)

    def _classify_intent(self, query: str) -> str:
        q = query.lower()
        if self._is_knowledge_question(query):
            return "knowledge_qa"
        if any(w in q for w in ["decline", "why has", "reduced", "dropped", "productivity", "anomaly"]):
            return "productivity_decline"
        if any(w in q for w in ["route", "safest path", "navigate", "way to", "corridor"]):
            return "route_optimization"
        if any(w in q for w in ["avoid", "mpa", "imbl", "boundary", "geofence", "restricted", "ban"]):
            return "geofence_check"
        # An explicit fishing-zone request ("nearest safe PFZ") is a PFZ search, safety rules still apply.
        if any(w in q for w in ["pfz", "fishing zone", "fishing ground", "tuna", "mackerel", "sardine", "chlorophyll"]):
            return "pfz_search"
        if any(w in q for w in ["safe", "tide", "wave", "weather", "lightning", "cyclone", "storm", "wind"]):
            return "safety_weather_tide"
        if any(w in q for w in ["pfz", "fishing zone", "tuna", "chlorophyll", "sst", "fish"]):
            return "pfz_search"
        return "general_advisory"

    def _mentions_location(self, query: str) -> bool:
        q = query.lower()
        locs = [
            "vizag", "visakhapatnam", "chennai", "kasimedu", "rameswaram", "tuticorin", "thoothukudi",
            "palk", "mannar", "kochi", "kerala", "mumbai", "mangalore", "mangaluru", "karnataka",
            "veraval", "gujarat", "paradeep", "paradip", "odisha", "digha", "sundarbans",
            "port blair", "andaman", "nicobar", "arabian", "bengal",
            "विशाखापत्तनम", "चेन्नई", "कोच्चि", "मुंबई", "रामेश्वरम", "पारादीप", "वेरावल",
            "விசாகப்பட்டினம்", "சென்னை", "கொச்சி", "ராமேஸ்வரம்", "தூத்துக்குடி",
            "విశాఖపట్నం", "చెన్నై", "കൊച്ചി", "ಮಂಗಳೂರು", "वेरावळ", "ગુજરાત", "ପାରାଦୀପ", "দীঘা",
        ]
        return any(loc in q for loc in locs)

    def _infer_vessel_class(self, query: str) -> Optional[str]:
        q = query.lower()
        if any(w in q for w in ["canoe", "kattumaram", "catamaran", "non-mechanized", "small boat", "class a"]):
            return "class_a"
        if any(w in q for w in ["frp", "outboard", "motorized", "obm", "class b"]):
            return "class_b"
        if any(w in q for w in ["trawler", "mechanized", "deep sea", "class c"]):
            return "class_c"
        return None


supervisor = SupervisorAgent()
