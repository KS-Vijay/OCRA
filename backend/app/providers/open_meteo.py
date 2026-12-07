import math
from typing import Any, Dict, List, Optional, Tuple
import httpx
import numpy as np

from app.config import get_settings
from app.providers.base import ProviderProvenance, TTLCache, utc_now_iso


class OpenMeteoProvider:
    """Tier 1 zero-key live marine & weather telemetry provider via Open-Meteo REST APIs."""

    MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
    WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(self) -> None:
        settings = get_settings()
        self.timeout = settings.http_timeout_seconds
        self.cache = TTLCache(ttl_seconds=settings.provider_cache_ttl_seconds)

    def fetch_sector_telemetry(
        self,
        harbor: Dict[str, Any],
        bbox: Optional[Tuple[float, float, float, float]] = None,
        hour_offset: int = 0,
        sst_anomaly: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Fetches a 4x4 spatial grid (16 sea points) + 72h hourly forecast series
        for waves, swell, SST, ocean currents, sea level, winds, gusts, and CAPE.
        """
        h_lon, h_lat = harbor["coords"]
        # Build offshore 4x4 grid skewed slightly seaward based on coast
        lon_sign = 1.0 if harbor.get("coast", "east") == "east" else -1.0
        if bbox:
            min_lon, min_lat, max_lon, max_lat = bbox
        else:
            min_lon = h_lon + (0.05 if lon_sign > 0 else -0.95)
            max_lon = h_lon + (0.95 if lon_sign > 0 else -0.05)
            min_lat = h_lat - 0.45
            max_lat = h_lat + 0.45

        lons = np.round(np.linspace(min_lon, max_lon, 4), 3).tolist()
        lats = np.round(np.linspace(min_lat, max_lat, 4), 3).tolist()
        grid_points: List[Tuple[float, float]] = [(lon, lat) for lat in lats for lon in lons]

        cache_key = f"om:{harbor['id']}:{min_lon:.2f}:{min_lat:.2f}"
        cached, is_stale = self.cache.get(cache_key, allow_stale=False)
        if cached is not None:
            return self._slice_hour(cached, hour_offset, sst_anomaly, is_stale=False)

        lat_str = ",".join(str(pt[1]) for pt in grid_points)
        lon_str = ",".join(str(pt[0]) for pt in grid_points)

        try:
            with httpx.Client(timeout=self.timeout) as client:
                marine_resp = client.get(
                    self.MARINE_URL,
                    params={
                        "latitude": lat_str,
                        "longitude": lon_str,
                        "hourly": "wave_height,swell_wave_height,swell_wave_period,swell_wave_direction,sea_surface_temperature,ocean_current_velocity,ocean_current_direction,sea_level_height_msl",
                        "forecast_days": 3,
                        "timezone": "Asia/Kolkata",
                    },
                )
                marine_resp.raise_for_status()

                weather_resp = client.get(
                    self.WEATHER_URL,
                    params={
                        "latitude": lat_str,
                        "longitude": lon_str,
                        "hourly": "wind_speed_10m,wind_gusts_10m,wind_direction_10m,cape,weather_code,precipitation,pressure_msl",
                        "wind_speed_unit": "kn",
                        "forecast_days": 3,
                        "timezone": "Asia/Kolkata",
                    },
                )
                weather_resp.raise_for_status()

            marine_json = marine_resp.json()
            weather_json = weather_resp.json()
            marine_list = marine_json if isinstance(marine_json, list) else [marine_json]
            weather_list = weather_json if isinstance(weather_json, list) else [weather_json]

            bundle = {
                "lons": lons,
                "lats": lats,
                "grid_points": grid_points,
                "marine": marine_list,
                "weather": weather_list,
                "acquired_at": utc_now_iso(),
                "is_live": True,
            }
            self.cache.set(cache_key, bundle)
            return self._slice_hour(bundle, hour_offset, sst_anomaly, is_stale=False)

        except Exception as exc:
            stale_bundle, _ = self.cache.get(cache_key, allow_stale=True)
            if stale_bundle is not None:
                return self._slice_hour(stale_bundle, hour_offset, sst_anomaly, is_stale=True, note=f"Cached fallback ({type(exc).__name__})")
            return self._offline_synthetic_fallback(harbor, lons, lats, grid_points, hour_offset, sst_anomaly, str(exc))

    def _slice_hour(
        self,
        bundle: Dict[str, Any],
        hour_offset: int,
        sst_anomaly: float,
        is_stale: bool = False,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        marine_list = bundle["marine"]
        weather_list = bundle["weather"]
        times = marine_list[0].get("hourly", {}).get("time", [])
        idx = min(max(0, hour_offset), max(0, len(times) - 1))

        def _val(series: List[Any], i: int, default: float) -> float:
            if not series or i >= len(series) or series[i] is None:
                return default
            return float(series[i])

        # Build 4x4 matrices (rows = lat, cols = lon)
        shape = (4, 4)
        sst_grid = np.zeros(shape, dtype=float)
        wave_grid = np.zeros(shape, dtype=float)
        swell_grid = np.zeros(shape, dtype=float)
        swell_period_grid = np.zeros(shape, dtype=float)
        current_grid = np.zeros(shape, dtype=float)
        current_dir_grid = np.zeros(shape, dtype=float)
        wind_grid = np.zeros(shape, dtype=float)
        gust_grid = np.zeros(shape, dtype=float)
        wind_dir_grid = np.zeros(shape, dtype=float)
        cape_grid = np.zeros(shape, dtype=float)
        wcode_grid = np.zeros(shape, dtype=int)
        pressure_grid = np.zeros(shape, dtype=float)

        for k in range(min(16, len(marine_list), len(weather_list))):
            r, c = divmod(k, 4)
            mh = marine_list[k].get("hourly", {})
            wh = weather_list[k].get("hourly", {})
            sst_grid[r, c] = _val(mh.get("sea_surface_temperature", []), idx, 28.0) + sst_anomaly
            wave_grid[r, c] = _val(mh.get("wave_height", []), idx, 1.1)
            swell_grid[r, c] = _val(mh.get("swell_wave_height", []), idx, 0.8)
            swell_period_grid[r, c] = _val(mh.get("swell_wave_period", []), idx, 8.0)
            current_grid[r, c] = _val(mh.get("ocean_current_velocity", []), idx, 0.4)
            current_dir_grid[r, c] = _val(mh.get("ocean_current_direction", []), idx, 45.0)
            wind_grid[r, c] = _val(wh.get("wind_speed_10m", []), idx, 12.0)
            gust_grid[r, c] = _val(wh.get("wind_gusts_10m", []), idx, 16.0)
            wind_dir_grid[r, c] = _val(wh.get("wind_direction_10m", []), idx, 190.0)
            cape_grid[r, c] = _val(wh.get("cape", []), idx, 350.0)
            wcode_grid[r, c] = int(_val(wh.get("weather_code", []), idx, 1))
            pressure_grid[r, c] = _val(wh.get("pressure_msl", []), idx, 1010.0)

        # Extract 72h series from representative nearshore-mid point (index 5 = row 1, col 1)
        rep_idx = min(5, len(marine_list) - 1)
        rep_mh = marine_list[rep_idx].get("hourly", {})
        rep_wh = weather_list[rep_idx].get("hourly", {})
        forecast_series = {
            "time": times[:72],
            "wave_height_m": [v if v is not None else 1.0 for v in rep_mh.get("wave_height", [])[:72]],
            "wind_speed_knots": [v if v is not None else 10.0 for v in rep_wh.get("wind_speed_10m", [])[:72]],
            "wind_gusts_knots": [v if v is not None else 14.0 for v in rep_wh.get("wind_gusts_10m", [])[:72]],
            "sst_c": [round((v if v is not None else 28.0) + sst_anomaly, 2) for v in rep_mh.get("sea_surface_temperature", [])[:72]],
            "sea_level_height_msl": [v if v is not None else 0.0 for v in rep_mh.get("sea_level_height_msl", [])[:72]],
            "cape_j_kg": [v if v is not None else 200.0 for v in rep_wh.get("cape", [])[:72]],
            "weather_code": [v if v is not None else 1 for v in rep_wh.get("weather_code", [])[:72]],
        }

        provenance = [
            ProviderProvenance(
                agency="Open-Meteo Marine",
                dataset="marine-api.open-meteo.com/v1/marine",
                access_tier="Tier 1 (Zero-Key REST)",
                acquired_at=bundle["acquired_at"],
                is_live=bundle.get("is_live", True),
                is_stale=is_stale,
                note=note,
            ),
            ProviderProvenance(
                agency="Open-Meteo Weather",
                dataset="api.open-meteo.com/v1/forecast",
                access_tier="Tier 1 (Zero-Key REST)",
                acquired_at=bundle["acquired_at"],
                is_live=bundle.get("is_live", True),
                is_stale=is_stale,
                note=note,
            ),
        ]

        return {
            "lons": bundle["lons"],
            "lats": bundle["lats"],
            "target_time": times[idx] if times else bundle["acquired_at"],
            "hour_offset": idx,
            "sst_grid": sst_grid,
            "wave_grid": wave_grid,
            "swell_grid": swell_grid,
            "swell_period_grid": swell_period_grid,
            "current_grid": current_grid,
            "current_dir_grid": current_dir_grid,
            "wind_grid": wind_grid,
            "gust_grid": gust_grid,
            "wind_dir_grid": wind_dir_grid,
            "cape_grid": cape_grid,
            "wcode_grid": wcode_grid,
            "pressure_grid": pressure_grid,
            "forecast_series": forecast_series,
            "provenance": provenance,
        }

    def _offline_synthetic_fallback(
        self,
        harbor: Dict[str, Any],
        lons: List[float],
        lats: List[float],
        grid_points: List[Tuple[float, float]],
        hour_offset: int,
        sst_anomaly: float,
        err_msg: str,
    ) -> Dict[str, Any]:
        """Deterministic fallback only if live network is unreachable."""
        shape = (4, 4)
        base_sst = 28.2 + sst_anomaly
        sst_grid = np.array([[base_sst - 0.15 * c - 0.08 * r for c in range(4)] for r in range(4)])
        wave_grid = np.array([[0.9 + 0.45 * c + 0.1 * r for c in range(4)] for r in range(4)])
        swell_grid = wave_grid * 0.72
        swell_period_grid = np.full(shape, 8.5)
        current_grid = np.full(shape, 0.45)
        current_dir_grid = np.array([[35.0 + 15.0 * c - 10.0 * r for c in range(4)] for r in range(4)])
        wind_grid = np.array([[10.0 + 3.5 * c for c in range(4)] for _ in range(4)])
        gust_grid = wind_grid + 5.0
        wind_dir_grid = np.full(shape, 200.0)
        cape_grid = np.full(shape, 420.0)
        wcode_grid = np.full(shape, 2, dtype=int)
        pressure_grid = np.full(shape, 1009.0)

        hours = [f"T+{h:02d}h" for h in range(72)]
        forecast_series = {
            "time": hours,
            "wave_height_m": [round(1.1 + 0.25 * math.sin(h / 6.0), 2) for h in range(72)],
            "wind_speed_knots": [round(13.0 + 2.5 * math.sin(h / 8.0), 1) for h in range(72)],
            "wind_gusts_knots": [round(17.5 + 3.0 * math.sin(h / 8.0), 1) for h in range(72)],
            "sst_c": [round(base_sst + 0.2 * math.sin(h / 12.0), 2) for h in range(72)],
            "sea_level_height_msl": [round(0.65 * math.sin(2 * math.pi * h / 12.42), 2) for h in range(72)],
            "cape_j_kg": [420.0 for _ in range(72)],
            "weather_code": [2 for _ in range(72)],
        }
        now = utc_now_iso()
        return {
            "lons": lons,
            "lats": lats,
            "target_time": hours[min(hour_offset, 71)],
            "hour_offset": hour_offset,
            "sst_grid": sst_grid,
            "wave_grid": wave_grid,
            "swell_grid": swell_grid,
            "swell_period_grid": swell_period_grid,
            "current_grid": current_grid,
            "current_dir_grid": current_dir_grid,
            "wind_grid": wind_grid,
            "gust_grid": gust_grid,
            "wind_dir_grid": wind_dir_grid,
            "cape_grid": cape_grid,
            "wcode_grid": wcode_grid,
            "pressure_grid": pressure_grid,
            "forecast_series": forecast_series,
            "provenance": [
                ProviderProvenance(
                    agency="Offline Climatology Fallback",
                    dataset="open-meteo-fallback",
                    access_tier="Fallback",
                    acquired_at=now,
                    is_live=False,
                    is_stale=True,
                    note=f"Live API unreachable: {err_msg[:80]}",
                )
            ],
        }
