from datetime import datetime, timedelta, timezone
import logging
import os
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional
import httpx
import numpy as np

from app.config import get_settings
from app.providers.base import ProviderProvenance, TTLCache, utc_now_iso


class SatelliteEOProvider:
    """
    Satellite Earth Observation (EO) Provider:
      - Tier 3: ISRO / SAC MOSDAC Live INSAT-3DR / INSAT-3DS SST (`3RIMG_L2B_SST`)
      - Tier 1: NASA JPL MUR v4.1 L4 Satellite SST via NOAA CoastWatch ERDDAP (zero-key / cloud fill)
      - Tier 2: Copernicus Marine DUACS NRT Satellite Altimetry (SSHA `sla` + `ugos`/`vgos`)
      - Graceful fallback to Open-Meteo ocean currents & SST when cloud/network gaps occur
    """

    MUR_SST_URL = "https://coastwatch.pfeg.noaa.gov/erddap/griddap/jplMURSST41.json"
    MOSDAC_TOKEN_URL = "https://mosdac.gov.in/download_api/gettoken"
    MOSDAC_SEARCH_URL = "https://mosdac.gov.in/apios/datasets.json"
    MOSDAC_DOWNLOAD_URL = "https://mosdac.gov.in/download_api/download"
    MOSDAC_LOGOUT_URL = "https://mosdac.gov.in/download_api/logout"

    _MOSDAC_LOCK = threading.Lock()
    _MOSDAC_DISC_CACHE: Optional[Dict[str, Any]] = None

    def __init__(self) -> None:
        settings = get_settings()
        self.settings = settings
        self.timeout = min(settings.http_timeout_seconds, 4.5)
        self._mur_retry_after = 0.0
        self.cache = TTLCache(ttl_seconds=max(settings.provider_cache_ttl_seconds, 3600))

    @staticmethod
    def _interpolate_to_grid(
        arr_lon: np.ndarray,
        arr_lat: np.ndarray,
        arr_val: np.ndarray,
        lons: List[float],
        lats: List[float],
    ) -> np.ndarray:
        grid = np.zeros((len(lats), len(lons)), dtype=float)
        for r_idx, la in enumerate(lats):
            for c_idx, lo in enumerate(lons):
                d2 = (arr_lon - lo) ** 2 + (arr_lat - la) ** 2
                nearest = np.argsort(d2)[:3]
                w = 1.0 / np.maximum(d2[nearest], 1e-6)
                grid[r_idx, c_idx] = float(np.sum(w * arr_val[nearest]) / np.sum(w))
        return np.round(grid, 2)

    def _get_mosdac_india_sst_disc(self) -> Optional[Dict[str, Any]]:
        if not (self.settings.mosdac_username and self.settings.mosdac_password):
            return None
        with self._MOSDAC_LOCK:
            now_ts = time.time()
            if (
                self._MOSDAC_DISC_CACHE is not None
                and (now_ts - self._MOSDAC_DISC_CACHE["fetched_ts"]) < 3600
            ):
                return self._MOSDAC_DISC_CACHE

            tmp_path = None
            logged_in = False
            try:
                import h5py  # type: ignore

                with httpx.Client(timeout=20.0, follow_redirects=True) as client:
                    search_r = client.get(
                        self.MOSDAC_SEARCH_URL,
                        params={"datasetId": "3RIMG_L2B_SST", "count": 1},
                    )
                    search_r.raise_for_status()
                    entries = search_r.json().get("entries", [])
                    if not entries:
                        return None
                    item = entries[0]

                    tok_r = client.post(
                        self.MOSDAC_TOKEN_URL,
                        json={
                            "username": self.settings.mosdac_username,
                            "password": self.settings.mosdac_password,
                        },
                    )
                    tok_r.raise_for_status()
                    tok = tok_r.json()["access_token"]
                    logged_in = True

                    dl = client.get(
                        self.MOSDAC_DOWNLOAD_URL,
                        headers={"Authorization": f"Bearer {tok}"},
                        params={"id": item["id"]},
                    )
                    dl.raise_for_status()

                with tempfile.NamedTemporaryFile(suffix=".h5", delete=False) as tf:
                    tf.write(dl.content)
                    tmp_path = tf.name

                with h5py.File(tmp_path, "r") as hf:
                    lat_raw = hf["Latitude"][:]
                    lon_raw = hf["Longitude"][:]
                    sst_raw = hf["SST"][0]
                    sst_reg = hf["SST_REG"][0]

                lat = np.where(lat_raw == 32767, np.nan, lat_raw * 0.01)
                lon = np.where(lon_raw == 32767, np.nan, lon_raw * 0.01)
                sst_c = np.where(
                    sst_raw > 250.0,
                    sst_raw - 273.15,
                    np.where(sst_reg > 250.0, sst_reg - 273.15, np.nan),
                )
                india_mask = (
                    (lon >= 58.0) & (lon <= 102.0) & (lat >= 0.0) & (lat <= 28.0) & ~np.isnan(sst_c)
                )
                if int(np.sum(india_mask)) < 20:
                    return None

                bundle = {
                    "lons": lon[india_mask].astype(float),
                    "lats": lat[india_mask].astype(float),
                    "sst_c": sst_c[india_mask].astype(float),
                    "identifier": item["identifier"],
                    "updated": item.get("updated") or utc_now_iso(),
                    "fetched_ts": now_ts,
                }
                SatelliteEOProvider._MOSDAC_DISC_CACHE = bundle
                return bundle
            except Exception:
                return None
            finally:
                if logged_in:
                    try:
                        httpx.post(
                            self.MOSDAC_LOGOUT_URL,
                            json={"username": self.settings.mosdac_username},
                            timeout=5.0,
                        )
                    except Exception:
                        pass
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

    def _try_mosdac_sector_sst(
        self, lons: List[float], lats: List[float]
    ) -> Optional[Dict[str, Any]]:
        disc = self._get_mosdac_india_sst_disc()
        if disc is None:
            return None
        min_lon, max_lon = min(lons) - 0.3, max(lons) + 0.3
        min_lat, max_lat = min(lats) - 0.3, max(lats) + 0.3
        m = (
            (disc["lons"] >= min_lon)
            & (disc["lons"] <= max_lon)
            & (disc["lats"] >= min_lat)
            & (disc["lats"] <= max_lat)
        )
        if int(np.sum(m)) < 4:
            return None

        grid = self._interpolate_to_grid(
            disc["lons"][m], disc["lats"][m], disc["sst_c"][m], lons, lats
        )
        prov = ProviderProvenance(
            agency="ISRO / SAC MOSDAC (INSAT-3DR)",
            dataset=f"3RIMG_L2B_SST ({disc['identifier']})",
            access_tier="Tier 3 (Official Indian Govt API)",
            acquired_at=disc["updated"],
            is_live=True,
        )
        return {"sst_grid": grid, "provenance": prov}

    def fetch_satellite_sst(
        self,
        region: str,
        lons: List[float],
        lats: List[float],
        base_sst_grid: np.ndarray,
        sst_anomaly: float = 0.0,
    ) -> Dict[str, Any]:
        """Fetch live Tier 3 ISRO INSAT-3DR SST or Tier 1 NASA JPL MUR L4 SST on the sector bounds."""
        cache_key = f"satsst:{region}:{lons[0]:.2f}:{lats[0]:.2f}"
        cached, _ = self.cache.get(cache_key, allow_stale=False)
        if cached is not None:
            return {
                "sst_grid": cached["sst_grid"] + sst_anomaly,
                "provenance": cached["provenance"],
            }

        mosdac_res = self._try_mosdac_sector_sst(lons, lats)
        if mosdac_res is not None:
            self.cache.set(cache_key, mosdac_res)
            return {
                "sst_grid": mosdac_res["sst_grid"] + sst_anomaly,
                "provenance": mosdac_res["provenance"],
            }

        fallback_prov = ProviderProvenance(
            agency="NASA JPL MUR SST (unreachable) → Open-Meteo SST model",
            dataset="jplMURSST41 requested; model SST grid used instead",
            access_tier="Tier 1 fallback",
            acquired_at=utc_now_iso(),
            is_live=False,
            is_stale=True,
            note="ERDDAP did not respond; retried after a cool-down.",
        )
        if time.time() < self._mur_retry_after:
            return {"sst_grid": base_sst_grid, "provenance": fallback_prov}

        try:
            min_lon, max_lon = min(lons), max(lons)
            min_lat, max_lat = min(lats), max(lats)
            query = (
                f"?analysed_sst[(last)][({min_lat:.2f}):10:({max_lat:.2f})]"
                f"[({min_lon:.2f}):10:({max_lon:.2f})]"
            )
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(self.MUR_SST_URL + query)
                resp.raise_for_status()
                payload = resp.json()

            rows = payload.get("table", {}).get("rows", [])
            pts = [(float(r[2]), float(r[1]), float(r[3])) for r in rows if r[3] is not None]
            if len(pts) >= 4:
                arr_lon = np.array([p[0] for p in pts])
                arr_lat = np.array([p[1] for p in pts])
                arr_val = np.array([p[2] for p in pts])
                grid = self._interpolate_to_grid(arr_lon, arr_lat, arr_val, lons, lats)

                prov = ProviderProvenance(
                    agency="NASA JPL / NOAA CoastWatch ERDDAP",
                    dataset="jplMURSST41 (L4 1km Global Satellite SST)",
                    access_tier="Tier 1 (Zero-Key Satellite EO)",
                    acquired_at=utc_now_iso(),
                    is_live=True,
                )
                self.cache.set(cache_key, {"sst_grid": grid, "provenance": prov})
                return {"sst_grid": grid + sst_anomaly, "provenance": prov}
        except Exception:
            # Negative-cache the outage so each request does not wait on the same timeout again.
            self._mur_retry_after = time.time() + 600

        # base_sst_grid already carries the scenario anomaly from the Open-Meteo provider.
        return {"sst_grid": base_sst_grid, "provenance": fallback_prov}

    def fetch_ssha_geostrophic(
        self,
        region: str,
        lons: List[float],
        lats: List[float],
        current_grid: np.ndarray,
        current_dir_grid: np.ndarray,
    ) -> Dict[str, Any]:
        """Fetch DUACS NRT Satellite Altimetry (SLA + ugos/vgos) or derive (u, v) from Open-Meteo currents."""
        cache_key = f"ssha:{region}:{lons[0]:.2f}:{lats[0]:.2f}"
        cached, _ = self.cache.get(cache_key, allow_stale=False)
        if cached is not None:
            return cached

        if self.settings.copernicus_username and self.settings.copernicus_password:
            cm_res = self._try_copernicus_duacs(lons, lats)
            if cm_res is not None:
                self.cache.set(cache_key, cm_res)
                return cm_res

        # Derive velocity components (m/s) and weak coastal SLA proxy from Open-Meteo currents
        rad = np.radians(current_dir_grid)
        u_grid = np.round(current_grid * np.sin(rad), 4)
        v_grid = np.round(current_grid * np.cos(rad), 4)
        sla_grid = np.round((current_grid - float(np.mean(current_grid))) * 0.15, 4)

        fallback = {
            "u_grid": u_grid,
            "v_grid": v_grid,
            "sla_grid": sla_grid,
            "provenance": ProviderProvenance(
                agency="Open-Meteo Marine Current Field",
                dataset="ocean_current_velocity + direction (Okubo-Weiss proxy)",
                access_tier="Tier 1 (Zero-Key REST)",
                acquired_at=utc_now_iso(),
                is_live=True,
            ),
        }
        self.cache.set(cache_key, fallback)
        return fallback

    def _try_copernicus_duacs(self, lons: List[float], lats: List[float]) -> Optional[Dict[str, Any]]:
        try:
            logging.getLogger("copernicusmarine").setLevel(logging.ERROR)
            logging.getLogger("urllib3.connectionpool").setLevel(logging.ERROR)
            import copernicusmarine  # type: ignore

            end_dt = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
            start_dt = end_dt - timedelta(days=2)
            ds = copernicusmarine.open_dataset(
                dataset_id="cmems_obs-sl_glo_phy-ssh_nrt_allsat-l4-duacs-0.125deg_P1D",
                variables=["sla", "ugos", "vgos"],
                minimum_longitude=min(lons) - 0.15,
                maximum_longitude=max(lons) + 0.15,
                minimum_latitude=min(lats) - 0.15,
                maximum_latitude=max(lats) + 0.15,
                start_datetime=start_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                end_datetime=end_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                username=self.settings.copernicus_username,
                password=self.settings.copernicus_password,
            )

            def _interp_4x4(var_name: str, fill_val: float) -> np.ndarray:
                da = ds[var_name].isel(time=-1)
                sub = da.interp(
                    latitude=lats,
                    longitude=lons,
                    method="linear",
                    kwargs={"fill_value": "extrapolate"},
                )
                vals = np.asarray(sub.values, dtype=float)
                if np.all(np.isnan(vals)):
                    return np.full((len(lats), len(lons)), fill_val, dtype=float)
                mean_v = float(np.nanmean(vals))
                return np.nan_to_num(vals, nan=mean_v)

            sla_grid = np.round(_interp_4x4("sla", 0.05), 4)
            u_grid = np.round(_interp_4x4("ugos", 0.25), 4)
            v_grid = np.round(_interp_4x4("vgos", 0.15), 4)
            ds.close()

            return {
                "u_grid": u_grid,
                "v_grid": v_grid,
                "sla_grid": sla_grid,
                "provenance": ProviderProvenance(
                    agency="Copernicus Marine Service (DUACS Altimetry)",
                    dataset="cmems_obs-sl_glo_phy-ssh_nrt_allsat-l4-duacs-0.125deg_P1D",
                    access_tier="Tier 2 (Copernicus Satellite Altimetry)",
                    acquired_at=utc_now_iso(),
                    is_live=True,
                ),
            }
        except Exception:
            return None
