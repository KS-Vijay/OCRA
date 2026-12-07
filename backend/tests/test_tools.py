from datetime import datetime, timezone
import numpy as np

from app.providers.static_ground_truth import IMBL_LINES, MARINE_PROTECTED_AREAS, resolve_harbor
from app.tools.marine_hazards import (
    check_monsoon_fishing_ban,
    check_vessel_geofence_proximity,
    classify_wave_status,
    evaluate_marine_hazards,
)
from app.tools.pfz_generator import generate_evaluated_pfzs
from app.tools.safe_router import compute_safe_route
from app.tools.sst_fronts import extract_thermal_fronts
from app.tools.eddy_detection import detect_okubo_weiss_eddies


def test_vessel_class_wave_thresholds():
    # 1.8m wave: CAUTION for Class A canoe, SAFE for Class B FRP & Class C Trawler
    assert classify_wave_status(1.8, "class_a") == "CAUTION"
    assert classify_wave_status(1.8, "class_b") == "SAFE"
    assert classify_wave_status(1.8, "class_c") == "SAFE"

    # 2.2m wave: NO-GO for Class A, CAUTION for Class B, SAFE for Class C
    assert classify_wave_status(2.2, "class_a") == "NO-GO"
    assert classify_wave_status(2.2, "class_b") == "CAUTION"
    assert classify_wave_status(2.2, "class_c") == "SAFE"

    # 3.2m wave: NO-GO for Class A & B, CAUTION for Class C
    assert classify_wave_status(3.2, "class_a") == "NO-GO"
    assert classify_wave_status(3.2, "class_b") == "NO-GO"
    assert classify_wave_status(3.2, "class_c") == "CAUTION"


def test_monsoon_fishing_ban():
    east_ban_day = datetime(2026, 5, 10, tzinfo=timezone.utc)
    west_ban_day = datetime(2026, 7, 10, tzinfo=timezone.utc)
    assert check_monsoon_fishing_ban("east", "class_c", east_ban_day) is not None
    assert check_monsoon_fishing_ban("east", "class_a", east_ban_day) is None  # Artisanal exempt
    assert check_monsoon_fishing_ban("west", "class_c", west_ban_day) is not None
    assert check_monsoon_fishing_ban("west", "class_c", east_ban_day) is None


def test_imbl_and_mpa_proximity():
    # Point right next to Palk Bay IMBL (~79.54, 9.40) and inside Gulf of Mannar MPA (~79.1, 9.0)
    imbl_alerts = check_vessel_geofence_proximity([79.53, 9.40], MARINE_PROTECTED_AREAS, IMBL_LINES, [])
    assert any(a["type"] == "GEOFENCE_IMBL" and a["severity"] == "CRITICAL" for a in imbl_alerts)

    mpa_alerts = check_vessel_geofence_proximity([79.10, 9.00], MARINE_PROTECTED_AREAS, IMBL_LINES, [])
    assert any(a["type"] == "GEOFENCE_MPA" and a["severity"] == "CRITICAL" for a in mpa_alerts)


def test_astar_safe_route_avoids_nogo_hazard():
    harbor = resolve_harbor("bay_of_bengal", "vizag")
    lons = [83.4, 83.6, 83.8, 84.0]
    lats = [17.3, 17.5, 17.7, 17.9]
    sst = np.array([[28.2, 27.9, 27.6, 27.4]] * 4)
    chl = np.full((4, 4), 1.1)
    # Put a severe 3.5m wave hazard in middle columns (col 1 & 2, rows 1 & 2) while leaving edge corridor safe
    wave = np.full((4, 4), 1.1)
    wave[1, 1] = 3.5
    wave[2, 1] = 3.5
    wind = np.full((4, 4), 14.0)

    fronts = extract_thermal_fronts(lons, lats, sst)
    hazards = evaluate_marine_hazards(
        "bay_of_bengal", harbor, lons, lats, wave, wind, {"alerts": []}, vessel_class="class_b"
    )
    pfzs = generate_evaluated_pfzs(harbor, lons, lats, sst, fronts["gradient_grid_c_per_km"], chl, wave, hazards)
    safe_pfz = next((p for p in pfzs if p["safety_status"] in ("SAFE", "CAUTION")), None)
    assert safe_pfz is not None

    route = compute_safe_route(harbor, safe_pfz, lons, lats, wave, hazards)
    assert route["route_available"] is True
    assert route["zero_encroachment_verified"] is True
    assert len(route["waypoints"]) >= 2


def test_okubo_weiss_eddy_detection():
    lons = [83.0, 83.3, 83.6, 83.9]
    lats = [17.0, 17.3, 17.6, 17.9]
    # Construct rotational cyclonic flow field around grid center (u = -y, v = x)
    lon_g, lat_g = np.meshgrid(lons, lats)
    dx = lon_g - 83.45
    dy = lat_g - 17.45
    u_grid = -dy * 1.5
    v_grid = dx * 1.5
    sla_grid = -(dx ** 2 + dy ** 2) * 0.5
    res = detect_okubo_weiss_eddies(lons, lats, u_grid, v_grid, sla_grid)
    assert res["vorticity_max_scaled"] > 0.0
    assert res["min_okubo_weiss_scaled"] < 0.0
    assert len(res["eddies"]) >= 1
    assert "Cyclonic" in res["eddies"][0]["polarity"]
