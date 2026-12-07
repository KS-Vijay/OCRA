from datetime import datetime, timezone
from typing import Any, Dict, List
import httpx
import numpy as np

from app.config import get_settings
from app.providers.base import ProviderProvenance, TTLCache, utc_now_iso
from app.providers.static_ground_truth import calculate_distance_km


class CycloneLightningProvider:
    """
    Cyclone & Convective Lightning / Squall Alert Provider:
      Tier 3: IMD API + IITM Damini (when IMD_API_KEY configured)
      Tier 1: GDACS Tropical Cyclone API + Open-Meteo CAPE & WMO weather_code (95/96/99)
    """

    GDACS_TC_URL = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?eventlist=TC"

    def __init__(self) -> None:
        settings = get_settings()
        self.settings = settings
        self.timeout = min(settings.http_timeout_seconds, 8.0)
        self.cache = TTLCache(ttl_seconds=settings.provider_cache_ttl_seconds)

    def evaluate_atmospheric_hazards(
        self,
        harbor: Dict[str, Any],
        wind_grid: np.ndarray,
        gust_grid: np.ndarray,
        cape_grid: np.ndarray,
        wcode_grid: np.ndarray,
        pressure_grid: np.ndarray,
    ) -> Dict[str, Any]:
        alerts: List[Dict[str, Any]] = []
        provenance: List[ProviderProvenance] = []

        # 1. Live Tropical Cyclone Feed (GDACS global TC events filtered to Indian Ocean)
        cyclones = self._fetch_indian_ocean_cyclones(harbor["coords"])
        provenance.append(
            ProviderProvenance(
                agency="GDACS Global Disaster Alert",
                dataset="gdacsapi Tropical Cyclone Feed (Indian Ocean filter)",
                access_tier="Tier 1 (Zero-Key REST)",
                acquired_at=utc_now_iso(),
                is_live=cyclones["is_live"],
                note=cyclones.get("note"),
            )
        )
        alerts.extend(cyclones["alerts"])

        # 2. IMD Wind Intensity Scale check across sector grid
        max_wind_kt = float(np.max(wind_grid))
        max_gust_kt = float(np.max(gust_grid))
        min_pressure = float(np.min(pressure_grid))

        if max_wind_kt >= 64:
            imd_class = "Very Severe / Super Cyclonic Storm"
            severity = "CRITICAL"
            action = "Total maritime suspension; catastrophic storm surge buffer."
        elif max_wind_kt >= 48:
            imd_class = "Severe Cyclonic Storm"
            severity = "CRITICAL"
            action = "Great Danger Signal; recall all craft & initiate coastal evacuation."
        elif max_wind_kt >= 34:
            imd_class = "Cyclonic Storm"
            severity = "HIGH"
            action = "Port Warning Signal No. 3; recall all vessels to harbor."
        elif max_wind_kt >= 28:
            imd_class = "Deep Depression"
            severity = "HIGH"
            action = "Fishermen warned not to venture into open sea."
        elif max_wind_kt >= 17:
            imd_class = "Depression / Fresh Breeze"
            severity = "MODERATE"
            action = "Small craft advisory (Class A/B); monitor sea bulletin."
        else:
            imd_class = "Normal / Low Pressure"
            severity = "LOW"
            action = "Normal maritime wind operations."

        if severity in ("MODERATE", "HIGH", "CRITICAL"):
            alerts.append({
                "type": "WIND_CYCLONE",
                "severity": severity,
                "classification": imd_class,
                "max_wind_knots": round(max_wind_kt, 1),
                "max_gust_knots": round(max_gust_kt, 1),
                "min_pressure_hpa": round(min_pressure, 1),
                "message": f"{imd_class}: sustained winds up to {max_wind_kt:.1f} kt (gusts {max_gust_kt:.1f} kt). {action}",
            })

        # 3. Lightning / Convective Squall Proxy (Open-Meteo WMO 95/96/99 + CAPE)
        max_cape = float(np.max(cape_grid))
        thunder_cells = int(np.sum(np.isin(wcode_grid, [95, 96, 99])))

        if thunder_cells > 0 or max_cape >= 1500:
            alerts.append({
                "type": "LIGHTNING_SQUALL",
                "severity": "HIGH" if thunder_cells > 0 else "MODERATE",
                "classification": "Active Thunderstorm / High-CAPE Convective Squall Risk",
                "max_cape_j_kg": round(max_cape, 0),
                "thunderstorm_grid_cells": thunder_cells,
                "message": (
                    f"Convective lightning/squall risk detected (CAPE {max_cape:.0f} J/kg, "
                    f"{thunder_cells}/16 grid cells signaling WMO thunderstorm). "
                    "Advise Class A/B open boats to shelter and avoid exposed metal masts/gear."
                ),
            })
        elif max_cape >= 900:
            alerts.append({
                "type": "LIGHTNING_SQUALL",
                "severity": "MODERATE",
                "classification": "Moderate Convective Instability (Squall Watch)",
                "max_cape_j_kg": round(max_cape, 0),
                "thunderstorm_grid_cells": thunder_cells,
                "message": f"Elevated convective energy (CAPE {max_cape:.0f} J/kg). Watch for sudden afternoon squalls.",
            })

        provenance.append(
            ProviderProvenance(
                agency="Open-Meteo Convective Proxy",
                dataset="CAPE + WMO weather_code (95/96/99)",
                access_tier="Tier 1 (Zero-Key REST)",
                acquired_at=utc_now_iso(),
                is_live=True,
                note="Proxy for thunderstorm/lightning risk; swaps to IITM Damini / IMD Nowcast when Tier 3 keys are enabled.",
            )
        )

        return {
            "imd_wind_class": imd_class,
            "wind_severity": severity,
            "max_wind_knots": round(max_wind_kt, 1),
            "max_gust_knots": round(max_gust_kt, 1),
            "max_cape_j_kg": round(max_cape, 0),
            "thunderstorm_cells": thunder_cells,
            "lightning_risk": "HIGH" if thunder_cells > 0 or max_cape >= 1500 else ("MODERATE" if max_cape >= 900 else "LOW"),
            "alerts": alerts,
            "provenance": provenance,
        }

    @staticmethod
    def _is_active_event(props: Dict[str, Any], max_age_hours: float = 36.0) -> bool:
        is_current = props.get("iscurrent")
        if isinstance(is_current, str):
            is_current = is_current.strip().lower() == "true"
        if is_current is True:
            return True
        todate = props.get("todate")
        if not todate:
            return False
        try:
            end = datetime.fromisoformat(str(todate).replace("Z", "+00:00"))
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            return (datetime.now(timezone.utc) - end).total_seconds() <= max_age_hours * 3600
        except ValueError:
            return False

    def _fetch_indian_ocean_cyclones(self, harbor_coords: List[float]) -> Dict[str, Any]:
        cached, _ = self.cache.get("gdacs_tc", allow_stale=False)
        if cached is None:
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.get(self.GDACS_TC_URL, headers={"User-Agent": "ORCA-Agents/2.0"})
                    resp.raise_for_status()
                cached = resp.json()
                self.cache.set("gdacs_tc", cached)
            except Exception as exc:
                return {"is_live": False, "alerts": [], "note": f"GDACS feed check failed ({type(exc).__name__})"}

        alerts: List[Dict[str, Any]] = []
        for feat in cached.get("features", []):
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates")
            props = feat.get("properties") or {}
            if not coords or len(coords) < 2:
                continue
            if not self._is_active_event(props):
                # GDACS search returns the whole season; only current systems are hazards.
                continue
            lon, lat = float(coords[0]), float(coords[1])
            # Filter to North Indian Ocean / Bay of Bengal / Arabian Sea basin
            if 50.0 <= lon <= 100.0 and -5.0 <= lat <= 30.0:
                dist_km = calculate_distance_km(harbor_coords, [lon, lat])
                if dist_km <= 1200.0:
                    alerts.append({
                        "type": "TROPICAL_CYCLONE",
                        "severity": "CRITICAL" if dist_km < 500 else "HIGH",
                        "classification": props.get("alertlevel", "Cyclone Alert"),
                        "name": props.get("name", "Indian Ocean Tropical System"),
                        "distance_km": round(dist_km, 1),
                        "message": f"Active cyclone system '{props.get('name', 'TC')}' tracked {dist_km:.0f} km from harbor ({props.get('alertlevel', 'Alert')}).",
                    })

        return {"is_live": True, "alerts": alerts}
