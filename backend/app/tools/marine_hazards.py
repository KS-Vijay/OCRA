from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from shapely.geometry import LineString, Point, Polygon

from app.providers.static_ground_truth import (
    IMBL_LINES,
    MARINE_PROTECTED_AREAS,
    OPERATIONAL_EXCLUSIONS,
    calculate_distance_km,
)

# Section 5.1: Vessel-Class Significant Wave Height (Hs) Thresholds (meters)
VESSEL_WAVE_LIMITS: Dict[str, Dict[str, float]] = {
    "class_a": {"safe_max_m": 1.25, "caution_max_m": 2.0, "label": "Class A: Traditional (Kattumaram/Canoe)"},
    "class_b": {"safe_max_m": 2.0, "caution_max_m": 2.5, "label": "Class B: Motorized FRP (9.9–25 HP OBM)"},
    "class_c": {"safe_max_m": 2.5, "caution_max_m": 4.0, "label": "Class C: Mechanized Trawler (>100 HP)"},
}


def check_monsoon_fishing_ban(coast: str, vessel_class: str, current_date: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """
    Section 5.4: Uniform Monsoon Fishing Ban (Ministry of Fisheries, GoI).
      East Coast: April 15 – June 14 (61 days)
      West Coast: June 1 – July 31 (61 days)
    Applies strictly to mechanized trawlers (Class C).
    """
    if vessel_class != "class_c":
        return None
    dt = current_date or datetime.now(timezone.utc)
    md = (dt.month, dt.day)
    if coast == "east" and (4, 15) <= md <= (6, 14):
        return {
            "type": "MONSOON_BAN",
            "severity": "CRITICAL",
            "message": "Uniform East Coast Monsoon Fishing Ban (Apr 15 – Jun 14) in force: mechanized trawling prohibited.",
        }
    if coast == "west" and (6, 1) <= md <= (7, 31):
        return {
            "type": "MONSOON_BAN",
            "severity": "CRITICAL",
            "message": "Uniform West Coast Monsoon Fishing Ban (Jun 1 – Jul 31) in force: mechanized trawling prohibited.",
        }
    return None


def classify_wave_status(wave_hs_m: float, vessel_class: str) -> str:
    limits = VESSEL_WAVE_LIMITS.get(vessel_class, VESSEL_WAVE_LIMITS["class_b"])
    if wave_hs_m < limits["safe_max_m"]:
        return "SAFE"
    if wave_hs_m < limits["caution_max_m"]:
        return "CAUTION"
    return "NO-GO"


def evaluate_marine_hazards(
    region: str,
    harbor: Dict[str, Any],
    lons: List[float],
    lats: List[float],
    wave_grid: np.ndarray,
    wind_grid: np.ndarray,
    atmospheric_hazards: Dict[str, Any],
    vessel_class: str = "class_b",
    vessel_coords: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """
    Hard Safety Constraint & Geofencing Rulebook Engine (Section 5).
    Computes vessel-class No-Go polygons, active MPAs, IMBL 3.0 nm buffers,
    operational exclusions, monsoon bans, and optional GPS proximity warnings.
    """
    limits = VESSEL_WAVE_LIMITS.get(vessel_class, VESSEL_WAVE_LIMITS["class_b"])
    nogo_wave_m = limits["caution_max_m"]
    caution_wave_m = limits["safe_max_m"]

    half_dx = abs(lons[1] - lons[0]) / 2.0 if len(lons) > 1 else 0.12
    half_dy = abs(lats[1] - lats[0]) / 2.0 if len(lats) > 1 else 0.12

    hazard_zones: List[Dict[str, Any]] = []
    nogo_polygons: List[Tuple[str, Polygon]] = []
    caution_polygons: List[Tuple[str, Polygon]] = []

    for r in range(len(lats)):
        for c in range(len(lons)):
            hs = float(wave_grid[r, c])
            wk = float(wind_grid[r, c])
            lon, lat = lons[c], lats[r]
            cell_poly = Polygon([
                [lon - half_dx, lat - half_dy],
                [lon + half_dx, lat - half_dy],
                [lon + half_dx, lat + half_dy],
                [lon - half_dx, lat + half_dy],
                [lon - half_dx, lat - half_dy],
            ])
            # Hard No-Go if waves >= vessel No-Go OR IMD Deep Depression winds >= 28 kt
            if hs >= nogo_wave_m or wk >= 28.0:
                hz = {
                    "id": f"hazard_nogo_{r}_{c}",
                    "name": f"No-Go Rough Sea Zone (Hs {hs:.2f}m, Wind {wk:.0f} kt)",
                    "alert_level": "NO-GO",
                    "wave_height_m": round(hs, 2),
                    "wind_speed_knots": round(wk, 1),
                    "coordinates": [list(map(list, cell_poly.exterior.coords))],
                }
                hazard_zones.append(hz)
                nogo_polygons.append((hz["name"], cell_poly))
            elif hs >= caution_wave_m or wk >= 17.0:
                caution_polygons.append((f"Moderate Sea Caution (Hs {hs:.2f}m)", cell_poly))

    # Active MPAs for region + current month
    now_month = datetime.now(timezone.utc).month
    active_mpas: List[Dict[str, Any]] = []
    mpa_polygons: List[Tuple[str, Polygon]] = []
    for mpa in MARINE_PROTECTED_AREAS:
        if mpa["region"] == region or region == "bay_of_bengal":
            if now_month in mpa.get("active_months", list(range(1, 13))):
                active_mpas.append(mpa)
                mpa_polygons.append((mpa["name"], Polygon(mpa["coordinates"][0])))

    # IMBL 3.0 nm precautionary buffers (~0.05 deg)
    imbl_features: List[Dict[str, Any]] = []
    imbl_polygons: List[Tuple[str, Polygon]] = []
    for imbl in IMBL_LINES:
        if imbl["region"] == region or (region == "bay_of_bengal" and imbl["region"] == "palk_bay"):
            imbl_features.append(imbl)
            line = LineString(imbl["coordinates"])
            buf_poly = line.buffer(0.05)  # ~3.0 nautical miles
            imbl_polygons.append((imbl["name"], buf_poly))

    # Operational boundaries (port approach channels, etc.)
    op_polygons: List[Tuple[str, Polygon]] = []
    op_features: List[Dict[str, Any]] = []
    for op in OPERATIONAL_EXCLUSIONS:
        if op["region"] == region:
            op_features.append(op)
            op_polygons.append((op["name"], Polygon(op["coordinates"][0])))

    # Overall harbor/sector status
    mean_hs = float(np.mean(wave_grid))
    max_hs = float(np.max(wave_grid))
    min_hs = float(np.min(wave_grid))
    overall_wave_status = classify_wave_status(mean_hs, vessel_class)

    rulebook_alerts = list(atmospheric_hazards.get("alerts", []))
    ban_alert = check_monsoon_fishing_ban(harbor.get("coast", "east"), vessel_class)
    if ban_alert:
        rulebook_alerts.insert(0, ban_alert)

    if vessel_coords:
        rulebook_alerts.extend(check_vessel_geofence_proximity(vessel_coords, active_mpas, imbl_features, op_features))

    if overall_wave_status == "NO-GO" or any(a.get("severity") == "CRITICAL" for a in rulebook_alerts):
        overall_go_nogo = "NO-GO"
    elif overall_wave_status == "CAUTION" or any(a.get("severity") == "HIGH" for a in rulebook_alerts):
        overall_go_nogo = "CAUTION"
    else:
        overall_go_nogo = "SAFE"

    return {
        "vessel_class": vessel_class,
        "vessel_label": limits["label"],
        "overall_go_nogo": overall_go_nogo,
        "mean_wave_hs_m": round(mean_hs, 2),
        "min_wave_hs_m": round(min_hs, 2),
        "max_wave_hs_m": round(max_hs, 2),
        "hazard_zones": hazard_zones,
        "nogo_polygons": nogo_polygons,
        "caution_polygons": caution_polygons,
        "active_mpas": active_mpas,
        "mpa_polygons": mpa_polygons,
        "imbl_lines": imbl_features,
        "imbl_polygons": imbl_polygons,
        "operational_exclusions": op_features,
        "operational_polygons": op_polygons,
        "alerts": rulebook_alerts,
    }


def check_vessel_geofence_proximity(
    vessel_coords: List[float],
    mpas: List[Dict[str, Any]],
    imbls: List[Dict[str, Any]],
    op_zones: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Checks live GPS position [lon, lat] against MPAs, IMBL 3.0 nm buffer, and operational zones."""
    pt = Point(vessel_coords[0], vessel_coords[1])
    prox_alerts: List[Dict[str, Any]] = []

    for mpa in mpas:
        poly = Polygon(mpa["coordinates"][0])
        dist_km = pt.distance(poly) * 111.0
        if poly.contains(pt):
            prox_alerts.append({
                "type": "GEOFENCE_MPA",
                "severity": "CRITICAL",
                "message": f"GEOFENCE BREACH: Vessel inside {mpa['name']}. Exit restricted sanctuary immediately.",
            })
        elif dist_km <= 5.0:
            prox_alerts.append({
                "type": "GEOFENCE_MPA",
                "severity": "HIGH",
                "message": f"PROXIMITY WARNING: {dist_km:.1f} km from {mpa['name']}. Do not enter no-take zone.",
            })

    for imbl in imbls:
        line = LineString(imbl["coordinates"])
        # Approximate nearest point distance in km/nm
        nearest = line.interpolate(line.project(pt))
        dist_km = calculate_distance_km(vessel_coords, [nearest.x, nearest.y])
        dist_nm = dist_km / 1.852
        if dist_nm <= 3.0:
            prox_alerts.append({
                "type": "GEOFENCE_IMBL",
                "severity": "CRITICAL",
                "message": f"IMBL ALERT: Vessel is {dist_nm:.1f} nm from {imbl['name']} (inside 3.0 nm precautionary buffer). Alter course shoreward.",
            })

    for op in op_zones:
        poly = Polygon(op["coordinates"][0])
        if poly.contains(pt):
            prox_alerts.append({
                "type": "GEOFENCE_OPERATIONAL",
                "severity": "HIGH",
                "message": f"OPERATIONAL ZONE ALERT: Vessel inside {op['name']}. Keep shipping channel clear.",
            })

    return prox_alerts
