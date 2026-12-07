from functools import lru_cache
import os
from typing import Dict
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


class Settings(BaseSettings):
    """Application configuration with optional Tier 2/3 provider credentials."""

    model_config = SettingsConfigDict(env_file=(_BACKEND_ENV, ".env"), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ORCA-Agents Marine Intelligence Platform"
    app_version: str = "2.1.0"

    # LLM (Tiered: Gemini if key present, else deterministic rulebook fallback)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    # Grounded LLM narrative on top of the deterministic advisory (only when a key is configured)
    llm_grounded_answers: bool = True

    # Persistence (SQLite audit log for queries, feedback & bulletins). Empty = backend/app/data/orca_audit.db
    database_path: str = ""

    # Tier 2: Free registration / local models
    copernicus_username: str = ""
    copernicus_password: str = ""
    fes_model_dir: str = ""

    # Tier 3: Official Government MoU APIs (drop-in upgrade)
    imd_api_key: str = ""
    incois_pfz_api_url: str = ""
    mosdac_username: str = ""
    mosdac_password: str = ""

    # Cache & timeouts
    provider_cache_ttl_seconds: int = 900
    http_timeout_seconds: float = 12.0


REGION_BOUNDS: Dict[str, Dict[str, object]] = {
    "bay_of_bengal": {
        "label": "Andhra & TN North (Visakhapatnam / Chennai)",
        "bbox": (82.8, 16.9, 84.4, 18.3),
        "default_harbor_id": "port_vizag",
        "coast": "east",
    },
    "palk_bay": {
        "label": "Palk Bay & Gulf of Mannar (Rameswaram / Tuticorin)",
        "bbox": (78.8, 8.7, 79.9, 9.7),
        "default_harbor_id": "port_rameswaram",
        "coast": "east",
    },
    "odisha_bengal": {
        "label": "Odisha & West Bengal (Paradeep / Digha)",
        "bbox": (86.5, 20.0, 88.2, 21.6),
        "default_harbor_id": "port_paradeep",
        "coast": "east",
    },
    "arabian_sea": {
        "label": "Malabar / Kerala Coast (Kochi)",
        "bbox": (75.4, 9.3, 76.6, 10.6),
        "default_harbor_id": "port_kochi",
        "coast": "west",
    },
    "konkan_karnataka": {
        "label": "Konkan & Karnataka (Mumbai / Mangaluru)",
        "bbox": (72.2, 18.4, 73.1, 19.3),
        "default_harbor_id": "port_mumbai",
        "coast": "west",
    },
    "gujarat_coast": {
        "label": "Gujarat & Sir Creek (Veraval / Okha)",
        "bbox": (69.5, 20.3, 70.7, 21.3),
        "default_harbor_id": "port_veraval",
        "coast": "west",
    },
    "andaman_islands": {
        "label": "Andaman & Nicobar Islands (Port Blair)",
        "bbox": (92.4, 11.2, 93.4, 12.1),
        "default_harbor_id": "port_port_blair",
        "coast": "east",
    },
}


@lru_cache
def get_settings() -> Settings:
    return Settings()
