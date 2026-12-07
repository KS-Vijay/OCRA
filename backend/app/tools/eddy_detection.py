import math
from typing import Any, Dict, List
import numpy as np


def detect_okubo_weiss_eddies(
    lons: List[float],
    lats: List[float],
    u_grid: np.ndarray,
    v_grid: np.ndarray,
    sla_grid: np.ndarray,
) -> Dict[str, Any]:
    """
    Computes the Okubo-Weiss parameter W = s_n^2 + s_s^2 - omega^2 on geospatial ocean velocity fields:
      - Normal strain: s_n = du/dx - dv/dy
      - Shear strain:  s_s = dv/dx + du/dy
      - Relative vorticity: omega = dv/dx - du/dy
    Negative W (< -0.2 * std(W)) identifies vorticity-dominated mesoscale eddy cores
    associated with pelagic upwelling (cyclonic) or convergence (anticyclonic).
    """
    mean_lat = float(np.mean(lats))
    dx_m = max(1000.0, abs(lons[1] - lons[0]) * 111_000.0 * math.cos(math.radians(mean_lat)))
    dy_m = max(1000.0, abs(lats[1] - lats[0]) * 111_000.0)

    du_dy, du_dx = np.gradient(u_grid, dy_m, dx_m)
    dv_dy, dv_dx = np.gradient(v_grid, dy_m, dx_m)

    s_n = du_dx - dv_dy
    s_s = dv_dx + du_dy
    omega = dv_dx - du_dy
    okubo_weiss = s_n ** 2 + s_s ** 2 - omega ** 2

    std_w = float(np.std(okubo_weiss))
    thresh = -0.2 * std_w if std_w > 0 else -1e-12

    eddies: List[Dict[str, Any]] = []
    for r_idx, la in enumerate(lats):
        for c_idx, lo in enumerate(lons):
            w_val = float(okubo_weiss[r_idx, c_idx])
            vort = float(omega[r_idx, c_idx])
            sla_val = float(sla_grid[r_idx, c_idx])
            if w_val < thresh and abs(vort) > 1e-7:
                polarity = "Cyclonic (Upwelling Eddy)" if vort > 0 else "Anticyclonic (Convergence Eddy)"
                eddies.append({
                    "id": f"eddy_{r_idx}_{c_idx}",
                    "name": f"{polarity} Core",
                    "polarity": polarity,
                    "coords": [round(float(lo), 4), round(float(la), 4)],
                    "okubo_weiss_s2": round(w_val * 1e10, 3),  # scaled x10^-10 s^-2
                    "vorticity_s1": round(vort * 1e5, 3),      # scaled x10^-5 s^-1
                    "sla_m": round(sla_val, 3),
                })

    eddies.sort(key=lambda e: e["okubo_weiss_s2"])
    return {
        "eddies": eddies[:4],
        "mean_sla_m": round(float(np.mean(sla_grid)), 3),
        "min_okubo_weiss_scaled": round(float(np.min(okubo_weiss)) * 1e10, 3),
        "vorticity_max_scaled": round(float(np.max(np.abs(omega))) * 1e5, 3),
    }
