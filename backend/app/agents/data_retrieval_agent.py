import concurrent.futures
from typing import Any, Dict, List, Optional, Tuple

from app.providers import (
    ChlorophyllProvider,
    CycloneLightningProvider,
    OpenMeteoProvider,
    SatelliteEOProvider,
    TideProvider,
)
from app.providers.static_ground_truth import resolve_harbor


class DataRetrievalAgent:
    """
    Data Retrieval Agent (GeoAgentic-RAG):
    Resolves harbor/sector bounds and temporal window, then fetches real-time
    waves, SST, currents, tides, Chlorophyll-a, and cyclone/lightning telemetry
    via pluggable Tier 1/2/3 providers.
    """

    def __init__(self) -> None:
        self.open_meteo = OpenMeteoProvider()
        self.chlorophyll = ChlorophyllProvider()
        self.tides = TideProvider()
        self.atmospheric = CycloneLightningProvider()
        self.satellite_eo = SatelliteEOProvider()

    def retrieve(
        self,
        region: str = "bay_of_bengal",
        query_text: str = "",
        hour_offset: Optional[int] = None,
        sst_anomaly: float = 0.0,
        bbox: Optional[Tuple[float, float, float, float]] = None,
    ) -> Dict[str, Any]:
        harbor = resolve_harbor(region, query_text)
        effective_region = harbor["region"]
        offset = hour_offset if hour_offset is not None else self._infer_hour_offset(query_text)

        telemetry = self.open_meteo.fetch_sector_telemetry(
            harbor=harbor,
            bbox=bbox,
            hour_offset=offset,
            sst_anomaly=sst_anomaly,
        )
        base_sst = telemetry["sst_grid"]
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
            f_sat = (
                ex.submit(
                    self.satellite_eo.fetch_satellite_sst,
                    effective_region,
                    telemetry["lons"],
                    telemetry["lats"],
                    base_sst,
                    sst_anomaly,
                )
                if offset == 0
                else None
            )
            f_ssha = ex.submit(
                self.satellite_eo.fetch_ssha_geostrophic,
                effective_region,
                telemetry["lons"],
                telemetry["lats"],
                telemetry["current_grid"],
                telemetry["current_dir_grid"],
            )
            f_chl = ex.submit(
                self.chlorophyll.fetch_chlorophyll_grid,
                effective_region,
                telemetry["lons"],
                telemetry["lats"],
                base_sst,
            )
            f_tide = ex.submit(
                self.tides.analyze_tides,
                harbor,
                telemetry["forecast_series"],
                float(telemetry["wave_grid"].mean()),
            )
            f_atm = ex.submit(
                self.atmospheric.evaluate_atmospheric_hazards,
                harbor,
                telemetry["wind_grid"],
                telemetry["gust_grid"],
                telemetry["cape_grid"],
                telemetry["wcode_grid"],
                telemetry["pressure_grid"],
            )

            sat_sst_prov = None
            if f_sat is not None:
                sat_sst = f_sat.result()
                telemetry["sst_grid"] = sat_sst["sst_grid"]
                sat_sst_prov = sat_sst["provenance"]
            ssha_data = f_ssha.result()
            chl_data = f_chl.result()
            tide_summary = f_tide.result()
            atm_hazards = f_atm.result()

        prov_items = list(telemetry["provenance"])
        if sat_sst_prov is not None:
            prov_items.append(sat_sst_prov)
        prov_items.extend([chl_data["provenance"], ssha_data["provenance"], tide_summary["provenance"]])
        prov_items.extend(atm_hazards["provenance"])

        all_provenance: List[Dict[str, Any]] = [p.model_dump() for p in prov_items]

        return {
            "region": effective_region,
            "harbor": harbor,
            "telemetry": telemetry,
            "ssha": ssha_data,
            "chlorophyll": chl_data,
            "tide_summary": tide_summary,
            "atmospheric_hazards": atm_hazards,
            "provenance": all_provenance,
            "metadata": {
                "target_harbor": harbor["name"],
                "region_selected": effective_region,
                "target_time": telemetry["target_time"],
                "hour_offset": offset,
                "live_feeds": sum(1 for p in all_provenance if p.get("is_live")),
                "total_feeds": len(all_provenance),
            },
        }

    def _infer_hour_offset(self, query_text: str) -> int:
        q = query_text.lower()
        if "day after tomorrow" in q:
            return 42
        if "tomorrow evening" in q or "tomorrow night" in q:
            return 30
        if "tomorrow" in q or "naalai" in q or "repu" in q or "kal" in q:
            return 20
        if "tonight" in q or "evening" in q:
            return 10
        return 0
