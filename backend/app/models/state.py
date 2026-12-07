from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

PersonaType = Literal["fisherman", "authority", "researcher"]
VesselClassType = Literal["class_a", "class_b", "class_c"]
LanguageType = Literal["auto", "en", "ta", "te", "ml", "hi", "gu", "mr", "kn", "or", "bn"]


class AgentThought(BaseModel):
    agent: str
    thought: str
    action: str
    observation: Any
    timestamp: str


class QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None
    persona: PersonaType = "fisherman"
    vessel_class: Optional[VesselClassType] = None
    language: LanguageType = "auto"
    target_region: Optional[str] = "bay_of_bengal"
    hour_offset: Optional[int] = None
    bbox: Optional[List[float]] = None
    vessel_coords: Optional[List[float]] = None  # [lon, lat] for live GPS geofence proximity check


class SpatialFeature(BaseModel):
    id: str
    type: str = "Feature"
    geometry: Dict[str, Any]
    properties: Dict[str, Any]


class ScenarioSimulationRequest(BaseModel):
    scenario_type: Literal["sst_warming", "cyclone_shift", "monsoon_surge"]
    intensity_delta: float = 1.5
    target_region: str = "bay_of_bengal"
    vessel_class: VesselClassType = "class_b"


class QueryResponse(BaseModel):
    session_id: str
    user_query: str
    persona: PersonaType
    vessel_class: VesselClassType
    language: str
    detected_language: str
    demand_type: Literal["explicit", "semi-explicit", "implicit"]
    intent_category: str
    task_dag: List[Dict[str, Any]]
    agent_trace: List[AgentThought]
    advisory_text: str
    vernacular_text: Optional[str] = None
    voice_transcript: Optional[str] = None
    key_metrics: Dict[str, Any]
    active_layers: List[str]
    spatial_data: Dict[str, Any]
    safe_route: Optional[Dict[str, Any]] = None
    tide_summary: Optional[Dict[str, Any]] = None
    alerts: List[Dict[str, Any]] = Field(default_factory=list)
    forecast_series: Optional[Dict[str, Any]] = None
    provenance: List[Dict[str, Any]] = Field(default_factory=list)
    official_disclaimer: str
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    llm_summary: Optional[str] = None
    llm_used: bool = False
    confidence_score: float
    execution_time_ms: float
