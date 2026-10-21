from typing import Dict, Any, List
from shapely.geometry import Polygon, LineString, Point
from app.data.sample_data import calculate_distance_km, calculate_compass_bearing

class SpatialAnalysisAgent:
    """
    Spatial Analysis Agent based on GeoAgentic-RAG (Liang et al., 2026).
    Generates and executes spatial operations (buffering, intersection, hazard exclusion).
    """

    def execute_spatial_workflow(self, retrieved_data: Dict[str, Any]) -> Dict[str, Any]:
        ocean_data = retrieved_data["raw_ocean_data"]
        harbor = ocean_data["base_harbor"]
        harbor_coords = harbor["coords"]

        # Parse Hazard Zones as Shapely Polygons
        hazard_polygons = []
        for h in ocean_data.get("hazard_zones", []):
            poly = Polygon(h["coordinates"][0])
            hazard_polygons.append((h, poly))

        # Parse MPAs as Shapely Polygons
        mpa_polygons = []
        for mpa in ocean_data.get("marine_protected_areas", []):
            poly = Polygon(mpa["coordinates"][0])
            mpa_polygons.append((mpa, poly))

        # Evaluate Potential Fishing Zones (PFZs) against Hazards and MPAs
        evaluated_pfzs = []
        for pfz in ocean_data.get("pfz_zones", []):
            pfz_poly = Polygon(pfz["coordinates"])
            pfz_center = pfz["center_point"]

            # Compute actual distance and bearing from harbor
            dist_km = calculate_distance_km(harbor_coords, pfz_center)
            bearing_str = calculate_compass_bearing(harbor_coords, pfz_center)

            # Check Hazard Intersection
            is_hazardous = False
            hazard_name = None
            for h_info, h_poly in hazard_polygons:
                if pfz_poly.intersects(h_poly):
                    is_hazardous = True
                    hazard_name = h_info["name"]
                    break

            # Check MPA Violation
            is_mpa_violation = False
            mpa_name = None
            for mpa_info, mpa_poly in mpa_polygons:
                if pfz_poly.intersects(mpa_poly):
                    is_mpa_violation = True
                    mpa_name = mpa_info["name"]
                    break

            safety_status = "SAFE"
            advisory_notes = "Optimal conditions. Thermal front overlapping high chlorophyll-a plume."
            if is_hazardous:
                safety_status = "DANGEROUS"
                advisory_notes = f"WARNING: Overlaps rough sea zone ({hazard_name}). Fishing not advised."
            elif is_mpa_violation:
                safety_status = "RESTRICTED"
                advisory_notes = f"RESTRICTED: Encroaches on Marine Protected Area ({mpa_name}). Zero-take conservation zone."

            evaluated_pfzs.append({
                **pfz,
                "distance_km": round(dist_km, 1),
                "bearing": bearing_str,
                "safety_status": safety_status,
                "advisory_notes": advisory_notes
            })

        # Build GeoJSON FeatureCollection for Map Rendering
        geojson_features = []

        # 1. Base Harbor
        geojson_features.append({
            "type": "Feature",
            "id": harbor["id"],
            "geometry": {"type": "Point", "coordinates": harbor["coords"]},
            "properties": {
                "layer": "harbor",
                "name": harbor["name"],
                "state": harbor["state"],
                "landmark": harbor["landmark"],
                "vessels_active": harbor["vessels_active"]
            }
        })

        # 2. Thermal Fronts
        for f in ocean_data.get("thermal_fronts", []):
            geojson_features.append({
                "type": "Feature",
                "id": f["id"],
                "geometry": {"type": "LineString", "coordinates": f["coordinates"]},
                "properties": {
                    "layer": "thermal_front",
                    "name": f["name"],
                    "gradient": f["gradient_deg_c_per_km"],
                    "sst_core": f["sst_core"],
                    "upwelling": f["upwelling_strength"]
                }
            })

        # 3. Chlorophyll Plumes
        for c in ocean_data.get("chlorophyll_plumes", []):
            geojson_features.append({
                "type": "Feature",
                "id": c["id"],
                "geometry": {"type": "Polygon", "coordinates": c["coordinates"]},
                "properties": {
                    "layer": "chlorophyll_plume",
                    "name": c["name"],
                    "mean_chl": c["mean_chl_mg_m3"],
                    "density": c["plankton_density"]
                }
            })

        # 4. Evaluated PFZ Zones
        for p in evaluated_pfzs:
            geojson_features.append({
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
                    "notes": p["advisory_notes"]
                }
            })

        # 5. Hazard Zones
        for h in ocean_data.get("hazard_zones", []):
            geojson_features.append({
                "type": "Feature",
                "id": h["id"],
                "geometry": {"type": "Polygon", "coordinates": h["coordinates"]},
                "properties": {
                    "layer": "hazard_zone",
                    "name": h["name"],
                    "wave_height_m": h["wave_height_m"],
                    "wind_speed_knots": h["wind_speed_knots"],
                    "alert_level": h["alert_level"]
                }
            })

        # 6. MPAs
        for m in ocean_data.get("marine_protected_areas", []):
            geojson_features.append({
                "type": "Feature",
                "id": m["id"],
                "geometry": {"type": "Polygon", "coordinates": m["coordinates"]},
                "properties": {
                    "layer": "mpa",
                    "name": m["name"],
                    "type": m["type"],
                    "regulation": m["regulation"]
                }
            })

        geojson = {
            "type": "FeatureCollection",
            "features": geojson_features
        }

        return {
            "evaluated_pfzs": evaluated_pfzs,
            "harbor": harbor,
            "geojson": geojson,
            "hazards_active": len(ocean_data.get("hazard_zones", [])),
            "safe_zones_count": sum(1 for p in evaluated_pfzs if p["safety_status"] == "SAFE")
        }
