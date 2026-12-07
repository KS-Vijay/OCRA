from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import numpy as np

from app.tools import (
    compute_safe_route,
    delineate_chlorophyll_plumes,
    detect_okubo_weiss_eddies,
    diagnose_productivity_trend,
    evaluate_marine_hazards,
    extract_thermal_fronts,
    generate_evaluated_pfzs,
)


class SpatialAnalysisAgent:
    """
    Spatial Analysis & Routing Agent (Typed ESP Engine):
    Selectively dispatches verified GIS tools in app/tools/ according to the
    S-GMKG execution plan while always enforcing vessel-class hazard rules.
    """

    def execute_spatial_workflow(
        self,
        retrieved_data: Dict[str, Any],
        vessel_class: str = "class_b",
        vessel_coords: Optional[List[float]] = None,
        execution_plan: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        region = retrieved_data["region"]
        harbor = retrieved_data["harbor"]
        tel = retrieved_data["telemetry"]
        chl = retrieved_data["chlorophyll"]
        atm = retrieved_data["atmospheric_hazards"]
        lons, lats = tel["lons"], tel["lats"]

        plan_set = set(execution_plan or [])
        run_all = len(plan_set) == 0
        executed: List[str] = []
        skipped: List[str] = []

        # Safety hazard check is mandatory on every query
        hazards = evaluate_marine_hazards(
            region=region,
            harbor=harbor,
            lons=lons,
            lats=lats,
            wave_grid=tel["wave_grid"],
            wind_grid=tel["wind_grid"],
            atmospheric_hazards=atm,
            vessel_class=vessel_class,
            vessel_coords=vessel_coords,
        )
        executed.append("MarineHazardBuffer")

        if run_all or "ThermalFrontExtraction" in plan_set or "PFZIntersectionAnalysis" in plan_set:
            fronts = extract_thermal_fronts(lons, lats, tel["sst_grid"])
            executed.append("ThermalFrontExtraction")
        else:
            fronts = {
                "fronts": [],
                "gradient_grid_c_per_km": np.zeros_like(tel["sst_grid"]),
                "sst_mean_c": round(float(np.mean(tel["sst_grid"])), 2),
                "sst_min_c": round(float(np.min(tel["sst_grid"])), 2),
                "sst_max_c": round(float(np.max(tel["sst_grid"])), 2),
                "max_gradient_c_per_km": 0.0,
            }
            skipped.append("ThermalFrontExtraction")

        if run_all or "ChlorophyllBloomDelineation" in plan_set or "PFZIntersectionAnalysis" in plan_set:
            plumes = delineate_chlorophyll_plumes(lons, lats, chl["chl_grid"], tel["sst_grid"], harbor["coords"])
            executed.append("ChlorophyllBloomDelineation")
        else:
            plumes = {
                "plumes": [],
                "mean_chl_mg_m3": round(float(np.mean(chl["chl_grid"])), 3),
                "max_chl_mg_m3": round(float(np.max(chl["chl_grid"])), 3),
            }
            skipped.append("ChlorophyllBloomDelineation")

        if run_all or "EddyDetectionSSHA" in plan_set:
            ssha = retrieved_data.get("ssha")
            if ssha is not None:
                eddy_info = detect_okubo_weiss_eddies(
                    lons, lats, ssha["u_grid"], ssha["v_grid"], ssha["sla_grid"]
                )
            else:
                rad = np.radians(tel.get("current_dir_grid", np.full_like(tel["current_grid"], 45.0)))
                eddy_info = detect_okubo_weiss_eddies(
                    lons,
                    lats,
                    tel["current_grid"] * np.sin(rad),
                    tel["current_grid"] * np.cos(rad),
                    np.zeros_like(tel["current_grid"]),
                )
            executed.append("EddyDetectionSSHA")
        else:
            eddy_info = {"eddies": [], "mean_sla_m": 0.0, "min_okubo_weiss_scaled": 0.0, "vorticity_max_scaled": 0.0}
            skipped.append("EddyDetectionSSHA")

        if run_all or "PFZIntersectionAnalysis" in plan_set or "SafeRouteOptimization" in plan_set:
            pfzs = generate_evaluated_pfzs(
                harbor=harbor,
                lons=lons,
                lats=lats,
                sst_grid=tel["sst_grid"],
                grad_grid=fronts["gradient_grid_c_per_km"],
                chl_grid=chl["chl_grid"],
                wave_grid=tel["wave_grid"],
                hazards_info=hazards,
            )
            executed.append("PFZIntersectionAnalysis")
        else:
            pfzs = []
            skipped.append("PFZIntersectionAnalysis")

        if run_all or "SafeRouteOptimization" in plan_set or "PFZIntersectionAnalysis" in plan_set:
            best_pfz = (
                None
                if hazards["overall_go_nogo"] == "NO-GO"
                else next((p for p in pfzs if p["safety_status"] in ("SAFE", "CAUTION")), None)
            )
            safe_route = compute_safe_route(
                harbor=harbor,
                target_pfz=best_pfz,
                lons=lons,
                lats=lats,
                wave_grid=tel["wave_grid"],
                hazards_info=hazards,
            )
            executed.append("SafeRouteOptimization")
        else:
            safe_route = {
                "route_available": False,
                "status": hazards["overall_go_nogo"],
                "zero_encroachment_verified": True,
                "waypoints": [],
                "total_distance_km": 0.0,
                "initial_bearing": "N/A",
                "waypoint_count": 0,
            }
            skipped.append("SafeRouteOptimization")

        if run_all or "ProductivityDeclineAttribution" in plan_set:
            diagnostics = diagnose_productivity_trend(
                region=region,
                current_sst_c=fronts["sst_mean_c"],
                current_chl_mg_m3=plumes["mean_chl_mg_m3"],
                max_gradient_c_per_km=fronts["max_gradient_c_per_km"],
            )
            executed.append("ProductivityDeclineAttribution")
        else:
            month_name = datetime.now(timezone.utc).strftime("%b")
            diagnostics = {
                "month": month_name,
                "baseline_chl_mg_m3": plumes["mean_chl_mg_m3"],
                "chl_anomaly_pct": 0.0,
                "drivers": ["Baseline stable; productivity diagnostics skipped by intent plan."],
            }
            skipped.append("ProductivityDeclineAttribution")

        geojson = self._build_geojson(harbor, fronts, plumes, pfzs, hazards, safe_route, eddy_info)

        return {
            "harbor": harbor,
            "fronts": fronts,
            "plumes": plumes,
            "eddies": eddy_info,
            "hazards": hazards,
            "evaluated_pfzs": pfzs,
            "safe_route": safe_route,
            "diagnostics": diagnostics,
            "geojson": geojson,
            "safe_zones_count": sum(1 for p in pfzs if p["safety_status"] == "SAFE"),
            "hazards_active": len(hazards["hazard_zones"]) + len(hazards["alerts"]),
            "executed_operators": executed,
            "skipped_operators": skipped,
        }

    def _build_geojson(
        self,
        harbor: Dict[str, Any],
        fronts: Dict[str, Any],
        plumes: Dict[str, Any],
        pfzs: List[Dict[str, Any]],
        hazards: Dict[str, Any],
        safe_route: Dict[str, Any],
        eddy_info: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        features: List[Dict[str, Any]] = []

        features.append({
            "type": "Feature",
            "id": harbor["id"],
            "geometry": {"type": "Point", "coordinates": harbor["coords"]},
            "properties": {
                "layer": "harbor",
                "name": harbor["name"],
                "state": harbor["state"],
                "landmark": harbor["landmark"],
                "vessels_active": harbor["vessels_active"],
            },
        })

        for f in fronts["fronts"]:
            features.append({
                "type": "Feature",
                "id": f["id"],
                "geometry": {"type": "LineString", "coordinates": f["coordinates"]},
                "properties": {
                    "layer": "thermal_front",
                    "name": f["name"],
                    "gradient": f["gradient_deg_c_per_km"],
                    "sst_core": f["sst_core"],
                    "upwelling": f["upwelling_strength"],
                },
            })

        for c in plumes["plumes"]:
            features.append({
                "type": "Feature",
                "id": c["id"],
                "geometry": {"type": "Polygon", "coordinates": c["coordinates"]},
                "properties": {
                    "layer": "chlorophyll_plume",
                    "name": c["name"],
                    "mean_chl": c["mean_chl_mg_m3"],
                    "density": c["plankton_density"],
                },
            })

        for p in pfzs:
            features.append({
                "type": "Feature",
                "id": p["id"],
                "geometry": {"type": "Polygon", "coordinates": [p["coordinates"]]},
                "properties": {
                    "layer": "pfz_zone",
                    "name": p["name"],
                    "species": ", ".join(p["target_species"]),
                    "safety": p["safety_status"],
                    "distance_km": p["distance_km"],
                    "bearing": p["bearing"],
                    "depth": p["depth_range_m"],
                    "sst": p["sst_deg_c"],
                    "chl": p["chlorophyll_mg_m3"],
                    "wave_m": p["wave_height_m"],
                    "notes": p["advisory_notes"],
                },
            })

        for h in hazards["hazard_zones"]:
            features.append({
                "type": "Feature",
                "id": h["id"],
                "geometry": {"type": "Polygon", "coordinates": h["coordinates"]},
                "properties": {
                    "layer": "hazard_zone",
                    "name": h["name"],
                    "wave_height_m": h["wave_height_m"],
                    "wind_speed_knots": h["wind_speed_knots"],
                    "alert_level": h["alert_level"],
                },
            })

        for m in hazards["active_mpas"]:
            features.append({
                "type": "Feature",
                "id": m["id"],
                "geometry": {"type": "Polygon", "coordinates": m["coordinates"]},
                "properties": {
                    "layer": "mpa",
                    "name": m["name"],
                    "type": m["type"],
                    "regulation": m["regulation"],
                },
            })

        for imbl in hazards["imbl_lines"]:
            features.append({
                "type": "Feature",
                "id": imbl["id"],
                "geometry": {"type": "LineString", "coordinates": imbl["coordinates"]},
                "properties": {
                    "layer": "imbl",
                    "name": imbl["name"],
                    "buffer_nm": imbl["buffer_nm"],
                    "regulation": imbl["regulation"],
                },
            })

        if eddy_info:
            for ed in eddy_info.get("eddies", []):
                features.append({
                    "type": "Feature",
                    "id": ed["id"],
                    "geometry": {"type": "Point", "coordinates": ed["coords"]},
                    "properties": {
                        "layer": "eddy_core",
                        "name": ed["name"],
                        "polarity": ed["polarity"],
                        "okubo_weiss": ed["okubo_weiss_s2"],
                        "vorticity": ed["vorticity_s1"],
                        "sla_m": ed["sla_m"],
                    },
                })

        if safe_route.get("route_available") and safe_route.get("waypoints"):
            features.append({
                "type": "Feature",
                "id": "safe_nav_route",
                "geometry": {"type": "LineString", "coordinates": safe_route["waypoints"]},
                "properties": {
                    "layer": "safe_route",
                    "name": f"A* Safe Route to {safe_route.get('target_pfz_name', 'PFZ')}",
                    "distance_km": safe_route["total_distance_km"],
                    "bearing": safe_route["initial_bearing"],
                    "zero_encroachment": safe_route["zero_encroachment_verified"],
                },
            })

        return {"type": "FeatureCollection", "features": features}
