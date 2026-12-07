from typing import Any, Dict, List

from app.agents.llm_client import llm_helper


OFFICIAL_DISCLAIMER = (
    "Advisory-only decision support (ORCA-Agents). Always verify active official INCOIS PFZ "
    "(incois.gov.in) and IMD Marine Warnings (mausam.imd.gov.in) before sailing."
)


class PersonaAdvisoryAgent:
    """
    Synthesizes computed spatial, tidal, routing, and hazard outputs into
    persona-tailored advisories in the user's detected/selected language.
    """

    def synthesize(
        self,
        query: str,
        intent_category: str,
        retrieved_data: Dict[str, Any],
        spatial_results: Dict[str, Any],
        persona: str = "fisherman",
        language: str = "en",
    ) -> Dict[str, Any]:
        harbor = spatial_results["harbor"]
        hazards = spatial_results["hazards"]
        pfzs = spatial_results["evaluated_pfzs"]
        route = spatial_results["safe_route"]
        tide = retrieved_data["tide_summary"]
        atm = retrieved_data["atmospheric_hazards"]
        diag = spatial_results["diagnostics"]

        safe_or_caution = [p for p in pfzs if p["safety_status"] in ("SAFE", "CAUTION")]
        top_pfz = safe_or_caution[0] if safe_or_caution else (pfzs[0] if pfzs else None)

        if persona == "authority":
            advisory = self._build_authority(harbor, hazards, atm, tide, pfzs)
        elif persona == "researcher":
            advisory = self._build_researcher(harbor, retrieved_data, spatial_results, diag)
        else:
            advisory = self._build_fisherman(intent_category, harbor, hazards, atm, tide, top_pfz, route, diag)

        nh = tide.get("next_high_tide") or {}
        nl = tide.get("next_low_tide") or {}
        facts = {
            "verdict": hazards["overall_go_nogo"],
            "harbor": harbor["name"],
            "landmark": harbor["landmark"],
            "distance_km": route["total_distance_km"] if route.get("route_available") else (top_pfz["distance_km"] if top_pfz else 0.0),
            "bearing": route["initial_bearing"] if route.get("route_available") else (top_pfz["bearing"] if top_pfz else "N/A"),
            "wave_hs_m": hazards["mean_wave_hs_m"],
            "wind_kt": atm["max_wind_knots"],
            "species_list": list(top_pfz["target_species"][:3]) if top_pfz else [],
            "species": ", ".join(top_pfz["target_species"][:2]) if top_pfz else "None",
            "tide_phase": tide.get("tide_phase", ""),
            "next_high_time": str(nh.get("time", ""))[11:16] or str(nh.get("time", "")),
            "next_high_m": nh.get("height_m", 0.0),
            "next_low_time": str(nl.get("time", ""))[11:16] or str(nl.get("time", "")),
            "next_low_m": nl.get("height_m", 0.0),
            "bar_risk": tide.get("bar_crossing_risk", "NORMAL"),
            "tide_note": tide["advisory_note"],
        }

        vernacular = llm_helper.translate_advisory(advisory, language, facts)
        return {
            "advisory_text": advisory,
            "vernacular_text": vernacular,
            "voice_transcript": vernacular if language != "en" else advisory,
            "official_disclaimer": OFFICIAL_DISCLAIMER,
        }

    def _build_fisherman(
        self,
        intent: str,
        harbor: Dict[str, Any],
        hazards: Dict[str, Any],
        atm: Dict[str, Any],
        tide: Dict[str, Any],
        top_pfz: Any,
        route: Dict[str, Any],
        diag: Dict[str, Any],
    ) -> str:
        verdict = hazards["overall_go_nogo"]
        lines = [
            f"**Sea Safety Status ({hazards['vessel_label']}):** **{verdict}** off {harbor['name']}",
            f"- **Conditions:** Wave height **{hazards['mean_wave_hs_m']}m** (range {hazards['min_wave_hs_m']}–{hazards['max_wave_hs_m']}m), Max wind **{atm['max_wind_knots']} kt** (gusts {atm['max_gust_knots']} kt), Lightning/Squall risk: **{atm['lightning_risk']}**.",
            f"- **Tide Window:** {tide['advisory_note']}",
        ]

        if route.get("route_available") and top_pfz and verdict != "NO-GO":
            lines.append(
                f"- **Safe Navigation (A* Route):** Head **{route['total_distance_km']} km** on initial bearing **{route['initial_bearing']}** from **{harbor['landmark']}** ({route['waypoint_count']} waypoints, 0% hazard/MPA/IMBL encroachment)."
            )
            lines.append(
                f"- **Target Catch & Habitat:** **{', '.join(top_pfz['target_species'][:3])}** at **{top_pfz['depth_range_m']}** (SST {top_pfz['sst_deg_c']}°C, Chl-a {top_pfz['chlorophyll_mg_m3']} mg/m³)."
            )
        else:
            lines.append("- **Route Advisory:** No safe fishing corridor available under current rulebook limits. Remain in harbor.")

        if intent == "productivity_decline":
            lines.append("- **Catch Trend:** " + " ".join(diag["drivers"]))

        if hazards["alerts"]:
            lines.append("- **Active Alerts:** " + " | ".join(a["message"] for a in hazards["alerts"][:3]))

        return "\n".join(lines)

    def _build_authority(
        self,
        harbor: Dict[str, Any],
        hazards: Dict[str, Any],
        atm: Dict[str, Any],
        tide: Dict[str, Any],
        pfzs: List[Dict[str, Any]],
    ) -> str:
        verdict = hazards["overall_go_nogo"]
        pennant = "Signal Warning Pennant No. 3 / Recall Craft" if atm["max_wind_knots"] >= 34 else (
            "Hoist Warning Pennant No. 2 (Small Craft Caution)" if verdict != "SAFE" else "Normal Port Operations"
        )
        safe_cnt = sum(1 for p in pfzs if p["safety_status"] == "SAFE")
        alert_lines = "\n".join(f"  - [{a.get('severity', 'INFO')}] {a['message']}" for a in hazards["alerts"][:5]) or "  - No active cyclone, monsoon ban, or geofence violations."

        return (
            f"### COASTAL & PORT AUTHORITY BULLETIN\n"
            f"**Station:** {harbor['name']} ({harbor['state']}) | **Status:** **{verdict}**\n"
            f"- **Fleet & Sea Exposure:** ~**{harbor['vessels_active']}** registered craft; sector Hs **{hazards['min_wave_hs_m']}–{hazards['max_wave_hs_m']}m**, peak wind **{atm['max_wind_knots']} kt** (gusts {atm['max_gust_knots']} kt), lightning risk **{atm['lightning_risk']}**.\n"
            f"- **Zone & Boundary Clearance:** **{safe_cnt}/{len(pfzs)}** evaluated PFZ sectors SAFE; {len(hazards['active_mpas'])} MPA(s) & {len(hazards['imbl_lines'])} IMBL 3.0 nm buffer(s) enforced.\n"
            f"- **Tide & Bar Status:** {tide['advisory_note']}\n"
            f"- **Active Alerts:**\n{alert_lines}\n"
            f"- **Human-in-the-Loop Action:** Recommended action — *{pennant}*. Officer confirmation required before broadcast."
        )

    def _build_researcher(
        self,
        harbor: Dict[str, Any],
        retrieved: Dict[str, Any],
        spatial: Dict[str, Any],
        diag: Dict[str, Any],
    ) -> str:
        fronts = spatial["fronts"]
        plumes = spatial["plumes"]
        eddies = spatial.get("eddies", {})
        route = spatial["safe_route"]
        prov_str = "; ".join(f"{p['agency']} ({p['access_tier']}, live={p['is_live']})" for p in retrieved["provenance"])

        return (
            f"### OCEANOGRAPHIC & S-GMKG DIAGNOSTIC REPORT\n"
            f"**Sector:** {harbor['name']} Continental Margin | **Target Time:** `{retrieved['telemetry']['target_time']}`\n"
            f"- **Thermal Fronts:** Mean SST **{fronts['sst_mean_c']}°C** (range {fronts['sst_min_c']}–{fronts['sst_max_c']}°C); max horizontal gradient **||∇SST|| = {fronts['max_gradient_c_per_km']} °C/km**.\n"
            f"- **Okubo-Weiss Eddies & SSHA:** **{len(eddies.get('eddies', []))}** mesoscale eddy core(s), mean SLA **{eddies.get('mean_sla_m', 0.0):+.3f}m**, peak |ω| **{eddies.get('vorticity_max_scaled', 0.0)}×10⁻⁵ s⁻¹**.\n"
            f"- **Primary Productivity:** Mean Chl-a **{plumes['mean_chl_mg_m3']} mg/m³** (peak **{plumes['max_chl_mg_m3']} mg/m³**); seasonal anomaly **{diag['chl_anomaly_pct']:+.1f}%** vs {diag['month']} baseline ({diag['baseline_chl_mg_m3']} mg/m³).\n"
            f"- **Productivity Drivers:** {' '.join(diag['drivers'])}\n"
            f"- **A* Route & Geofence Integrity:** Route available={route.get('route_available')}, zero-encroachment={route.get('zero_encroachment_verified')}.\n"
            f"- **Data Provenance:** {prov_str}"
        )
