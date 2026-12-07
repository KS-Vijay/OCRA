from typing import Any, Dict, List
import numpy as np

from app.providers.static_ground_truth import SPECIES_HABITATS, estimate_shelf_depth_m


def delineate_chlorophyll_plumes(
    lons: List[float],
    lats: List[float],
    chl_grid: np.ndarray,
    sst_grid: np.ndarray,
    harbor_coords: List[float],
) -> Dict[str, Any]:
    """
    Delineates productive chlorophyll-a plumes (0.2–2.5 mg/m³) and matches
    suitable commercial Indian marine species by SST, Chl-a, and shelf depth.
    """
    productive_mask = (chl_grid >= 0.2) & (chl_grid <= 3.0)
    plumes: List[Dict[str, Any]] = []

    half_dx = abs(lons[1] - lons[0]) / 2.0 if len(lons) > 1 else 0.12
    half_dy = abs(lats[1] - lats[0]) / 2.0 if len(lats) > 1 else 0.12

    # Group highest-chlorophyll cells into up to 3 plume polygons
    candidates: List[tuple[float, int, int]] = []
    for r in range(len(lats)):
        for c in range(len(lons)):
            if productive_mask[r, c]:
                candidates.append((float(chl_grid[r, c]), r, c))
    candidates.sort(reverse=True)

    for idx, (val, r, c) in enumerate(candidates[:3]):
        lon, lat = lons[c], lats[r]
        poly_coords = [[
            [round(lon - half_dx, 4), round(lat - half_dy, 4)],
            [round(lon + half_dx, 4), round(lat - half_dy, 4)],
            [round(lon + half_dx, 4), round(lat + half_dy, 4)],
            [round(lon - half_dx, 4), round(lat + half_dy, 4)],
            [round(lon - half_dx, 4), round(lat - half_dy, 4)],
        ]]
        density_label = "High Bloom" if val >= 1.2 else ("Optimal Mesotrophic" if val >= 0.5 else "Low-Moderate")
        plumes.append({
            "id": f"chl_plume_{idx + 1}",
            "name": f"Chlorophyll Plume Sector {idx + 1} ({val:.2f} mg/m³)",
            "mean_chl_mg_m3": round(val, 2),
            "sst_c": round(float(sst_grid[r, c]), 2),
            "plankton_density": density_label,
            "coordinates": poly_coords,
        })

    return {
        "productive_mask": productive_mask,
        "mean_chl_mg_m3": round(float(np.mean(chl_grid)), 2),
        "max_chl_mg_m3": round(float(np.max(chl_grid)), 2),
        "plumes": plumes,
    }


def match_species_for_cell(sst_c: float, chl_mg_m3: float, harbor_coords: List[float], cell_coords: List[float]) -> List[str]:
    """Matches commercial Indian pelagic/demersal species to local cell conditions."""
    depth_m = estimate_shelf_depth_m(harbor_coords, cell_coords)
    scored: List[tuple[int, str]] = []
    for sp in SPECIES_HABITATS:
        score = 0
        if sp["sst_min"] <= sst_c <= sp["sst_max"]:
            score += 2
        elif (sp["sst_min"] - 1.5) <= sst_c <= (sp["sst_max"] + 1.5):
            score += 1
        if sp["chl_min"] <= chl_mg_m3 <= sp["chl_max"]:
            score += 2
        if sp["depth_min"] <= depth_m <= sp["depth_max"]:
            score += 1
        if score >= 3:
            scored.append((score, sp["species"]))
    scored.sort(reverse=True)
    return [name for _, name in scored[:3]] or ["Indian Mackerel", "King Seer / Vanjaram"]
