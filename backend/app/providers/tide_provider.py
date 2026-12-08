from datetime import datetime, timedelta, timezone
import os
import threading
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from app.config import get_settings
from app.providers.base import ProviderProvenance, TTLCache, utc_now_iso


class TideProvider:
    """
    Tidal state & high/low tide extraction provider:
      Tier 2: pyTMD harmonic atlas (FES2022/2014 if configured, or local NASA GOT4.10_nc)
      Tier 1: Open-Meteo Marine sea_level_height_msl hourly curve (includes astronomical tide + surge)
    """

    DEFAULT_TIDE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "tide_models"))
    _MODEL_LOCK = threading.Lock()
    _MODEL_REGISTRY: Dict[Tuple[str, str], Tuple[Any, Any]] = {}

    def __init__(self) -> None:
        self.settings = get_settings()
        self.cache = TTLCache(ttl_seconds=self.settings.provider_cache_ttl_seconds)

    def analyze_tides(
        self,
        harbor: Dict[str, Any],
        forecast_series: Dict[str, Any],
        current_wave_hs: float,
    ) -> Dict[str, Any]:
        times: List[str] = forecast_series.get("time", [])
        levels: List[float] = forecast_series.get("sea_level_height_msl", [])

        pytmd_res = self._try_pytmd(harbor, times)
        if pytmd_res is not None:
            levels = pytmd_res["levels"]
            forecast_series["harmonic_tide_m"] = [round(v, 3) for v in levels]
            prov = pytmd_res["provenance"]
        else:
            prov = self._open_meteo_provenance()

        if not levels or len(levels) < 4:
            return {
                "current_level_m": 0.0,
                "tide_phase": "Unknown",
                "high_tides": [],
                "low_tides": [],
                "bar_crossing_risk": "LOW",
                "advisory_note": "Tide series unavailable.",
                "provenance": prov,
            }

        arr = np.array(levels[:48], dtype=float)
        high_tides: List[Dict[str, Any]] = []
        low_tides: List[Dict[str, Any]] = []

        for i in range(1, len(arr) - 1):
            t_label = times[i] if i < len(times) else f"+{i}h"
            if arr[i] >= arr[i - 1] and arr[i] > arr[i + 1]:
                high_tides.append({"time": t_label, "height_m": round(float(arr[i]), 2)})
            elif arr[i] <= arr[i - 1] and arr[i] < arr[i + 1]:
                low_tides.append({"time": t_label, "height_m": round(float(arr[i]), 2)})

        delta_now = float(arr[1] - arr[0])
        if delta_now > 0.03:
            tide_phase = "Flood (Rising)"
        elif delta_now < -0.03:
            tide_phase = "Ebb (Falling)"
        else:
            tide_phase = "Slack Water"

        tidal_range = float(np.max(arr) - np.min(arr))
        is_strong_ebb = tide_phase == "Ebb (Falling)" and tidal_range > 1.2
        if is_strong_ebb and current_wave_hs > 1.5:
            bar_risk = "CAUTION (Strong ebb + opposing swell at harbor entrance)"
        elif float(np.max(arr)) > 1.6 and current_wave_hs > 2.0:
            bar_risk = "ELEVATED (High water + rough sea surge)"
        else:
            bar_risk = "NORMAL"

        next_high = high_tides[0] if high_tides else {"time": "N/A", "height_m": round(float(np.max(arr)), 2)}
        next_low = low_tides[0] if low_tides else {"time": "N/A", "height_m": round(float(np.min(arr)), 2)}

        return {
            "current_level_m": round(float(arr[0]), 2),
            "tide_phase": tide_phase,
            "tidal_range_m": round(tidal_range, 2),
            "next_high_tide": next_high,
            "next_low_tide": next_low,
            "high_tides": high_tides[:4],
            "low_tides": low_tides[:4],
            "bar_crossing_risk": bar_risk,
            "advisory_note": (
                f"Phase: {tide_phase}. Next High: {next_high['time']} ({next_high['height_m']}m MSL), "
                f"Next Low: {next_low['time']} ({next_low['height_m']}m MSL). Bar risk: {bar_risk}."
            ),
            "provenance": prov,
        }

    def _try_pytmd(self, harbor: Dict[str, Any], times: List[str]) -> Optional[Dict[str, Any]]:
        model_dir = self.settings.fes_model_dir or self.DEFAULT_TIDE_DIR
        if not os.path.isdir(model_dir):
            return None

        # Pick highest-resolution installed complete model directory
        model_name = None
        for folder, name in [("fes2022b", "FES2022"), ("fes2014", "FES2014"), ("GOT5.5", "GOT5.5"), ("GOT4.10c", "GOT4.10_nc")]:
            candidate = os.path.join(model_dir, folder)
            if not os.path.isdir(candidate):
                continue
            if folder == "fes2022b":
                sub = os.path.join(candidate, "ocean_tide_20241025")
                if not os.path.isdir(sub) or len([f for f in os.listdir(sub) if ".nc" in f]) < 34:
                    continue
            model_name = name
            break
        if not model_name or not times:
            return None

        cache_key = f"pytmd:{harbor['id']}:{model_name}:{times[0]}"
        cached, _ = self.cache.get(cache_key, allow_stale=False)
        if cached is not None:
            return cached

        try:
            import pyTMD.io  # type: ignore
            import timescale  # type: ignore

            # Convert Asia/Kolkata (+05:30) Open-Meteo timestamps to UTC naive datetime64[s]
            ist_offset = timedelta(hours=5, minutes=30)
            now_utc = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0, tzinfo=None)
            dt_list = []
            for idx, t in enumerate(times[:72]):
                if isinstance(t, str) and len(t) >= 16 and t[4] == "-":
                    dt_ist = datetime.fromisoformat(t[:16])
                    dt_list.append(dt_ist - ist_offset)
                else:
                    dt_list.append(now_utc + timedelta(hours=idx))

            dt_arr = np.array(dt_list, dtype="datetime64[s]")
            lon_f, lat_f = float(harbor["coords"][0]), float(harbor["coords"][1])

            reg_key = (os.path.abspath(model_dir), model_name)
            with self._MODEL_LOCK:
                if reg_key not in self._MODEL_REGISTRY:
                    m = pyTMD.io.model(model_dir).from_database(model_name)
                    ds = m.open_dataset(group="z", chunks=None, append_node=False)
                    self._MODEL_REGISTRY[reg_key] = (m, ds)
                m, ds = self._MODEL_REGISTRY[reg_key]

            ts = timescale.from_datetime(dt_arr)
            nodal_corrections = m.corrections
            deltat = (
                np.zeros_like(ts.tt_ut1)
                if nodal_corrections in ("OTIS", "ATLAS", "TMD3", "netcdf")
                else ts.tt_ut1
            )
            x_arr, y_arr = np.array([lon_f]), np.array([lat_f])
            X, Y = ds.tmd.coords_as(x_arr, y_arr, type="time series", time=dt_arr, crs=4326)
            sub = ds.tmd.crop([lon_f, lon_f, lat_f, lat_f], buffer=1.0)
            local = sub.tmd.interp(X, Y, method="linear", extrapolate=True, cutoff=100.0)
            tpred = local.tmd.predict(ts.tide, deltat=deltat, corrections=nodal_corrections)
            tpred += local.tmd.infer(ts.tide, deltat=deltat, corrections=nodal_corrections, minor=m.minor)
            elev = tpred.values.ravel().astype(float)

            if np.all(np.isnan(elev)):
                return None
            levels = [round(float(v), 3) for v in np.nan_to_num(elev, nan=0.0)]

            agency = (
                "AVISO+ CNES / LEGOS / NOVELTIS / CLS (pyTMD)"
                if model_name.startswith("FES")
                else "NASA GSFC / pyTMD Harmonic Engine"
            )
            res = {
                "levels": levels,
                "provenance": ProviderProvenance(
                    agency=agency,
                    dataset=f"{model_name} (Local Harmonic Constituents)",
                    access_tier="Tier 2 (Local Harmonic Model)",
                    acquired_at=utc_now_iso(),
                    is_live=False,
                    note="Astronomical harmonic prediction computed locally from offline constituents (not a live tide-gauge feed); combine with Open-Meteo wave/wind surge.",
                ),
            }
            self.cache.set(cache_key, res)
            return res
        except Exception:
            return None

    def _open_meteo_provenance(self) -> ProviderProvenance:
        return ProviderProvenance(
            agency="Open-Meteo Marine",
            dataset="sea_level_height_msl (~8 km hydrodynamic model)",
            access_tier="Tier 1 (Zero-Key REST)",
            acquired_at=utc_now_iso(),
            is_live=True,
            note="Referenced to global Mean Sea Level (MSL); verify local harbor LAT chart datum before narrow bar crossings.",
        )
