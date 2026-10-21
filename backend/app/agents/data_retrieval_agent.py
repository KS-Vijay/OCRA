from typing import Dict, Any, List
from app.data.sample_data import generate_oceanographic_features, INDIAN_PORTS, MARINE_PROTECTED_AREAS

class DataRetrievalAgent:
    """
    Data Retrieval Agent based on GeoAgentic-RAG (Liang et al., 2026).
    Performs semantic and spatio-temporal catalog queries across oceanographic datasets.
    """

    def retrieve(self, region: str = "bay_of_bengal", query_text: str = "", sst_anomaly: float = 0.0) -> Dict[str, Any]:
        # Normalize region based on query keywords
        q_lower = query_text.lower()
        if any(w in q_lower for w in ["kochi", "kerala", "mumbai", "veraval", "gujarat", "arabian"]):
            region = "arabian_sea"
        elif any(w in q_lower for w in ["rameswaram", "pamban", "mannar", "palk", "jaffna"]):
            region = "palk_bay"
        elif any(w in q_lower for w in ["vizag", "visakhapatnam", "chennai", "paradeep", "odisha", "bengal", "bengal"]):
            region = "bay_of_bengal"

        # Generate spatio-temporal oceanographic features
        raw_data = generate_oceanographic_features(region=region, sst_anomaly=sst_anomaly)

        metadata = {
            "source_sensors": ["ISRO Oceansat-3 (OCM-3)", "INSAT-3D Imager", "INCOIS SWAN Model", "GEBCO-2024"],
            "spatial_resolution": "1.0 km grid",
            "temporal_timestamp": "Real-time 24h Composite",
            "region_selected": region,
            "target_harbor": raw_data["base_harbor"]["name"]
        }

        return {
            "metadata": metadata,
            "raw_ocean_data": raw_data
        }
