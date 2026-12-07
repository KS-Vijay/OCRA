from datetime import datetime, timezone
from typing import Any, Dict, List

from app.providers.static_ground_truth import MONTHLY_CLIMATOLOGY


def diagnose_productivity_trend(
    region: str,
    current_sst_c: float,
    current_chl_mg_m3: float,
    max_gradient_c_per_km: float,
) -> Dict[str, Any]:
    """
    Compares live sector SST, Chl-a, and thermal-front upwelling strength against
    regional monthly climatology normals to diagnose productivity changes.
    """
    now_month = datetime.now(timezone.utc).month
    region_map = {
        "odisha_bengal": "bay_of_bengal",
        "andaman_islands": "bay_of_bengal",
        "konkan_karnataka": "arabian_sea",
        "gujarat_coast": "arabian_sea",
    }
    clim_key = region_map.get(region, region)
    region_clim = MONTHLY_CLIMATOLOGY.get(clim_key, MONTHLY_CLIMATOLOGY["bay_of_bengal"])
    baseline = region_clim.get(now_month, {"sst": 28.0, "chl": 0.9, "upwelling": 0.6})

    sst_anom = round(current_sst_c - baseline["sst"], 2)
    chl_anom = round(current_chl_mg_m3 - baseline["chl"], 2)
    chl_pct = round(((current_chl_mg_m3 - baseline["chl"]) / max(0.1, baseline["chl"])) * 100.0, 1)
    est_upwelling = round(min(1.0, max(0.1, max_gradient_c_per_km * 4.5)), 2)
    upwelling_anom = round(est_upwelling - baseline["upwelling"], 2)

    drivers: List[str] = []
    if sst_anom >= 0.6:
        drivers.append(f"Positive SST warming anomaly (+{sst_anom:.2f}°C above seasonal normal), strengthening upper-ocean stratification and pushing pelagic schools deeper.")
    elif sst_anom <= -0.6:
        drivers.append(f"Negative SST cooling anomaly ({sst_anom:.2f}°C), indicating active coastal upwelling.")
    else:
        drivers.append(f"SST is within normal seasonal range ({sst_anom:+.2f}°C vs climatology).")

    if chl_anom <= -0.2:
        drivers.append(f"Chlorophyll-a productivity is {abs(chl_pct):.0f}% below baseline ({current_chl_mg_m3:.2f} vs {baseline['chl']:.2f} mg/m³), reducing baitfish forage density.")
    elif chl_anom >= 0.2:
        drivers.append(f"Chlorophyll-a enrichment is {chl_pct:+.0f}% above seasonal baseline ({current_chl_mg_m3:.2f} mg/m³), supporting strong planktivorous forage.")

    if upwelling_anom <= -0.15:
        drivers.append("Weakened thermal front / upwelling gradient limits nutrient injection into the euphotic shelf zone.")

    # Build 6-month climatology vs current comparison series for frontend anomaly chart
    months_order = [((now_month - 1 - k) % 12) + 1 for k in range(5, -1, -1)]
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    chart_labels = [month_names[m - 1] for m in months_order]
    baseline_sst_series = [region_clim[m]["sst"] for m in months_order]
    baseline_chl_series = [region_clim[m]["chl"] for m in months_order]

    return {
        "month": month_names[now_month - 1],
        "baseline_sst_c": baseline["sst"],
        "observed_sst_c": current_sst_c,
        "sst_anomaly_c": sst_anom,
        "baseline_chl_mg_m3": baseline["chl"],
        "observed_chl_mg_m3": current_chl_mg_m3,
        "chl_anomaly_pct": chl_pct,
        "upwelling_anomaly": upwelling_anom,
        "drivers": drivers,
        "comparison_series": {
            "labels": chart_labels,
            "baseline_sst_c": baseline_sst_series,
            "baseline_chl_mg_m3": baseline_chl_series,
            "current_sst_point": current_sst_c,
            "current_chl_point": current_chl_mg_m3,
        },
    }
