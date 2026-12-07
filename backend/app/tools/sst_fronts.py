import math
from typing import Any, Dict, List
import numpy as np


def extract_thermal_fronts(
    lons: List[float],
    lats: List[float],
    sst_grid: np.ndarray,
    min_gradient_threshold: float = 0.03,
) -> Dict[str, Any]:
    """
    Computes horizontal SST gradient magnitude ||∇SST|| (°C/km) using spherical
    grid spacing and extracts thermal front LineStrings across peak gradient cells.
    """
    mean_lat = float(np.mean(lats))
    dlon_deg = abs(lons[1] - lons[0]) if len(lons) > 1 else 0.25
    dlat_deg = abs(lats[1] - lats[0]) if len(lats) > 1 else 0.25
    dx_km = max(1.0, dlon_deg * 111.32 * math.cos(math.radians(mean_lat)))
    dy_km = max(1.0, dlat_deg * 111.32)

    d_sst_dy, d_sst_dx = np.gradient(sst_grid, dy_km, dx_km)
    grad_mag = np.sqrt(d_sst_dx ** 2 + d_sst_dy ** 2)

    max_grad = float(np.max(grad_mag))
    mean_grad = float(np.mean(grad_mag))

    # Extract top gradient cells to form front segments
    flat_indices = np.argsort(grad_mag.ravel())[::-1]
    front_coords: List[List[float]] = []
    for flat_idx in flat_indices[:4]:
        r, c = divmod(int(flat_idx), len(lons))
        front_coords.append([round(lons[c], 4), round(lats[r], 4)])

    # Sort coordinates roughly south-to-north so polyline is coherent
    front_coords.sort(key=lambda pt: (pt[1], pt[0]))

    front_strength = "Strong" if max_grad >= 0.08 else ("Moderate" if max_grad >= min_gradient_threshold else "Weak")
    fronts = [
        {
            "id": "thermal_front_primary",
            "name": f"SST Thermal Gradient Front ({float(np.min(sst_grid)):.1f}°C – {float(np.max(sst_grid)):.1f}°C)",
            "gradient_deg_c_per_km": round(max_grad, 3),
            "sst_core": round(float(np.mean(sst_grid)), 2),
            "upwelling_strength": front_strength,
            "coordinates": front_coords,
        }
    ]

    return {
        "gradient_grid_c_per_km": grad_mag,
        "max_gradient_c_per_km": round(max_grad, 3),
        "mean_gradient_c_per_km": round(mean_grad, 3),
        "sst_mean_c": round(float(np.mean(sst_grid)), 2),
        "sst_min_c": round(float(np.min(sst_grid)), 2),
        "sst_max_c": round(float(np.max(sst_grid)), 2),
        "fronts": fronts,
    }
