from typing import Any, Dict, List
import numpy as np
from shapely.geometry import Polygon

from app.providers.static_ground_truth import (
    calculate_compass_bearing,
    calculate_distance_km,
    estimate_shelf_depth_m,
)
from app.tools.chlorophyll_plumes import match_species_for_cell


def generate_evaluated_pfzs(
    harbor: Dict[str, Any],
    lons: List[float],
    lats: List[float],
    sst_grid: np.ndarray,
    grad_grid: np.ndarray,
    chl_grid: np.ndarray,
    wave_grid: np.ndarray,
    hazards_info: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Ranks 4x4 sector cells by PFZ suitability (SST thermal gradient + Chl-a productivity +
    continental shelf depth <= 200m), then enforces hard Shapely exclusion checks
    against No-Go seas, MPAs, IMBL buffers, and operational boundaries.
    """
    harbor_coords = harbor["coords"]
    half_dx = abs(lons[1] - lons[0]) / 2.0 if len(lons) > 1 else 0.12
    half_dy = abs(lats[1] - lats[0]) / 2.0 if len(lats) > 1 else 0.12

    nogo_polys = hazards_info.get("nogo_polygons", [])
    caution_polys = hazards_info.get("caution_polygons", [])
    mpa_polys = hazards_info.get("mpa_polygons", [])
    imbl_polys = hazards_info.get("imbl_polygons", [])
    op_polys = hazards_info.get("operational_polygons", [])

    scored_cells: List[tuple[float, int, int]] = []
    for r in range(len(lats)):
        for c in range(len(lons)):
            grad = float(grad_grid[r, c])
            chl = float(chl_grid[r, c])
            sst = float(sst_grid[r, c])
            depth_m = estimate_shelf_depth_m(harbor_coords, [lons[c], lats[r]])

            # Biological + physical PFZ suitability score
            chl_score = min(1.0, chl / 1.5) if chl >= 0.2 else 0.1
            grad_score = min(1.0, grad / 0.12)
            sst_score = 1.0 if 24.5 <= sst <= 29.8 else 0.4
            depth_score = 1.0 if depth_m <= 200 else 0.2
            score = 0.35 * grad_score + 0.35 * chl_score + 0.15 * sst_score + 0.15 * depth_score
            scored_cells.append((score, r, c))

    scored_cells.sort(reverse=True)
    evaluated_pfzs: List[Dict[str, Any]] = []

    for idx, (score, r, c) in enumerate(scored_cells[:4]):
        lon, lat = lons[c], lats[r]
        center = [round(lon, 4), round(lat, 4)]
        poly_coords = [
            [round(lon - half_dx * 0.85, 4), round(lat - half_dy * 0.85, 4)],
            [round(lon + half_dx * 0.85, 4), round(lat - half_dy * 0.85, 4)],
            [round(lon + half_dx * 0.85, 4), round(lat + half_dy * 0.85, 4)],
            [round(lon - half_dx * 0.85, 4), round(lat + half_dy * 0.85, 4)],
            [round(lon - half_dx * 0.85, 4), round(lat - half_dy * 0.85, 4)],
        ]
        pfz_poly = Polygon(poly_coords)

        dist_km = calculate_distance_km(harbor_coords, center)
        bearing = calculate_compass_bearing(harbor_coords, center)
        depth_m = estimate_shelf_depth_m(harbor_coords, center)
        sst_val = round(float(sst_grid[r, c]), 2)
        chl_val = round(float(chl_grid[r, c]), 2)
        wave_val = round(float(wave_grid[r, c]), 2)

        safety_status = "SAFE"
        notes = f"Optimal shelf zone (||∇SST||={float(grad_grid[r, c]):.2f}°C/km, Chl-a={chl_val} mg/m³)."

        for m_name, m_poly in mpa_polys:
            if pfz_poly.intersects(m_poly):
                safety_status = "RESTRICTED"
                notes = f"RESTRICTED: Intersects {m_name}. Zero-take enforcement."
                break
        if safety_status == "SAFE":
            for i_name, i_poly in imbl_polys:
                if pfz_poly.intersects(i_poly):
                    safety_status = "RESTRICTED"
                    notes = f"RESTRICTED: Inside 3.0 nm buffer of {i_name}."
                    break
        if safety_status == "SAFE":
            for o_name, o_poly in op_polys:
                if pfz_poly.intersects(o_poly):
                    safety_status = "RESTRICTED"
                    notes = f"RESTRICTED: Overlaps {o_name}."
                    break
        if safety_status == "SAFE":
            for h_name, h_poly in nogo_polys:
                if pfz_poly.intersects(h_poly):
                    safety_status = "DANGEROUS"
                    notes = f"NO-GO for {hazards_info['vessel_class']}: {h_name}."
                    break
        if safety_status == "SAFE":
            for c_name, c_poly in caution_polys:
                if pfz_poly.intersects(c_poly):
                    safety_status = "CAUTION"
                    notes = f"CAUTION for {hazards_info['vessel_class']}: {c_name}."
                    break

        species = match_species_for_cell(sst_val, chl_val, harbor_coords, center)

        evaluated_pfzs.append({
            "id": f"pfz_sector_{idx + 1}",
            "name": f"PFZ Sector {idx + 1} ({species[0]})",
            "target_species": species,
            "depth_range_m": f"{max(5, int(depth_m - 12))}m – {int(depth_m + 15)}m",
            "sst_deg_c": sst_val,
            "chlorophyll_mg_m3": chl_val,
            "wave_height_m": wave_val,
            "suitability_score": round(score, 3),
            "center_point": center,
            "distance_km": round(dist_km, 1),
            "bearing": bearing,
            "safety_status": safety_status,
            "advisory_notes": notes,
            "coordinates": poly_coords,
        })

    # Order SAFE zones first, then CAUTION, while keeping suitability ranking within status
    priority = {"SAFE": 0, "CAUTION": 1, "DANGEROUS": 2, "RESTRICTED": 3}
    evaluated_pfzs.sort(key=lambda z: (priority.get(z["safety_status"], 9), -z["suitability_score"]))
    return evaluated_pfzs
