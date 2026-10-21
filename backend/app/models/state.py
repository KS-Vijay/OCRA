from typing import List, Dict, Optional, Literal, Tuple, Any
from pydantic import BaseModel, Field

PersonaType = Literal["fisherman", "authority", "researcher"]
LanguageType = Literal["en", "ta", "te", "ml", "hi"]

class AgentThought(BaseModel):
    agent: str
    thought: str
    action: str
    observation: Any
    timestamp: str

class QueryRequest(BaseModel):
    query: str
    persona: PersonaType = "fisherman"
    language: LanguageType = "en"
    target_region: Optional[str] = "bay_of_bengal"  # 'bay_of_bengal', 'arabian_sea', 'palk_bay'
    bbox: Optional[List[float]] = None  # [min_lon, min_lat, max_lon, max_lat]

class SpatialFeature(BaseModel):
    id: str
    type: str = "Feature"
    geometry: Dict[str, Any]
    properties: Dict[str, Any]

class ScenarioSimulationRequest(BaseModel):
    scenario_type: Literal["sst_warming", "cyclone_shift", "monsoon_surge"]
    intensity_delta: float = 1.5  # e.g. +1.5 deg C or +50 km shift
    target_region: str = "bay_of_bengal"

class QueryResponse(BaseModel):
    session_id: str
    user_query: str
    persona: PersonaType
    language: LanguageType
    demand_type: Literal["explicit", "semi-explicit", "implicit"]
    task_dag: List[Dict[str, Any]]
    agent_trace: List[AgentThought]
    advisory_text: str
    vernacular_text: Optional[str] = None
    voice_transcript: Optional[str] = None
    key_metrics: Dict[str, Any]
    active_layers: List[str]
    spatial_data: Dict[str, Any]  # GeoJSON FeatureCollection
    confidence_score: float
    execution_time_ms: float
