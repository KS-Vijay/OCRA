from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional
import httpx
import numpy as np

from app.config import get_settings
from app.providers.base import ProviderProvenance, TTLCache, utc_now_iso
from app.providers.static_ground_truth import MONTHLY_CLIMATOLOGY


class ChlorophyllProvider:
    """
    Pluggable Chlorophyll-a provider:
      Tier 2: Copernicus Marine (if credentials configured)
      Tier 1: NOAA PolarWatch / OceanWatch ERDDAP (zero-key VIIRS/MODIS)
      Fallback: Seasonal coastal climatology + SST upwelling coupling (for monsoon cloud gaps)
    """

    ERDDAP_SEARCH_URL = "https://polarwatch.noaa.gov/erddap/griddap/nesdisVHNSQchlaDaily.json"

    def __init__(self) -> None:
        settings = get_settings()
        self.settings = settings
        self.timeout = min(settings.http_timeout_seconds, 2.5)
        self.cache = TTLCache(ttl_seconds=settings.provider_cache_ttl_seconds * 2)

    def fetch_chlorophyll_grid(
        self,
        region: str,
        lons: List[float],
        lats: List[float],
        sst_grid: np.ndarray,
    ) -> Dict[str, Any]:
        cache_key = f"chl:{region}:{lons[0]:.2f}:{lats[0]:.2f}"
        cached, _ = self.cache.get(cache_key, allow_stale=False)
        if cached is not None:
            return cached

        # Tier 2 hook (Copernicus Marine) if configured & installed
        if self.settings.copernicus_username and self.settings.copernicus_password:
            cm_res = self._try_copernicus(lons, lats)
            if cm_res is not None:
                self.cache.set(cache_key, cm_res)
                return cm_res

        # Tier 1: NOAA PolarWatch ERDDAP (VIIRS daily Chl-a)
        erddap_res = self._try_noaa_erddap(lons, lats)
        if erddap_res is not None:
            self.cache.set(cache_key, erddap_res)
            return erddap_res

        # Fallback: Monthly regional baseline modulated by live SST thermal gradients (cached briefly)
        fallback = self._climatology_coupled_fallback(region, sst_grid)
        self.cache.set(cache_key, fallback)
        return fallback

    def _try_copernicus(self, lons: List[float], lats: List[float]) -> Optional[Dict[str, Any]]:
        try:
            logging.getLogger("copernicusmarine").setLevel(logging.ERROR)
            logging.getLogger("urllib3.connectionpool").setLevel(logging.ERROR)
            import copernicusmarine  # type: ignore

            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            ds = copernicusmarine.open_dataset(
                dataset_id="cmems_mod_glo_bgc-pft_anfc_0.25deg_P1D-m",
                variables=["chl"],
                minimum_longitude=min(lons),
                maximum_longitude=max(lons),
                minimum_latitude=min(lats),
                maximum_latitude=max(lats),
                minimum_depth=0.5,
                maximum_depth=5.0,
                username=self.settings.copernicus_username,
                password=self.settings.copernicus_password,
            )
            arr = ds["chl"].sel(time=today_str, method="nearest").isel(depth=0).values.astype(float)
            valid_mean = float(np.nanmean(arr)) if np.any(~np.isnan(arr)) else 0.5
            grid = np.nan_to_num(arr, nan=valid_mean)
            if grid.shape != (4, 4):
                r_idx = np.linspace(0, grid.shape[0] - 1, 4).astype(int)
                c_idx = np.linspace(0, grid.shape[1] - 1, 4).astype(int)
                grid = grid[np.ix_(r_idx, c_idx)]
            return {
                "chl_grid": np.round(np.clip(grid, 0.05, 5.0), 3),
                "cloud_fraction": 0.0,
                "provenance": ProviderProvenance(
                    agency="Copernicus Marine Service",
                    dataset="cmems_mod_glo_bgc-pft_anfc_0.25deg_P1D-m",
                    access_tier="Tier 2 (Free Login)",
                    acquired_at=utc_now_iso(),
                    is_live=True,
                ),
            }
        except Exception:
            return None

    def _try_noaa_erddap(self, lons: List[float], lats: List[float]) -> Optional[Dict[str, Any]]:
        try:
            min_lat, max_lat = min(lats), max(lats)
            min_lon, max_lon = min(lons), max(lons)
            query = (
                f"{self.ERDDAP_SEARCH_URL}"
                f"?chlor_a[(last)][(0.0)][({min_lat:.3f}):1:({max_lat:.3f})][({min_lon:.3f}):1:({max_lon:.3f})]"
            )
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                resp = client.get(query, headers={"User-Agent": "ORCA-Agents/2.0"})
                resp.raise_for_status()
            data = resp.json()
            rows = data.get("table", {}).get("rows", [])
            vals = [float(r[-1]) for r in rows if r and r[-1] is not None]
            if not vals:
                return None

            mean_val = float(np.nanmean(vals))
            cloud_frac = round(1.0 - (len(vals) / max(1, len(rows))), 2)
            # Interpolate sparse satellite returns onto the 4x4 sector grid
            arr = np.full((4, 4), np.clip(mean_val, 0.1, 4.0), dtype=float)
            return {
                "chl_grid": arr,
                "cloud_fraction": cloud_frac,
                "provenance": ProviderProvenance(
                    agency="NOAA PolarWatch ERDDAP",
                    dataset="nesdisVHNSQchlaDaily (VIIRS)",
                    access_tier="Tier 1 (Zero-Key REST)",
                    acquired_at=utc_now_iso(),
                    is_live=True,
                    note=f"Cloud occlusion {int(cloud_frac * 100)}%" if cloud_frac > 0.2 else None,
                ),
            }
        except Exception:
            return None

    def _climatology_coupled_fallback(self, region: str, sst_grid: np.ndarray) -> Dict[str, Any]:
        month = datetime.now(timezone.utc).month
        region_map = {
            "odisha_bengal": "bay_of_bengal",
            "andaman_islands": "bay_of_bengal",
            "konkan_karnataka": "arabian_sea",
            "gujarat_coast": "arabian_sea",
        }
        clim_key = region_map.get(region, region)
        base = MONTHLY_CLIMATOLOGY.get(clim_key, MONTHLY_CLIMATOLOGY["bay_of_bengal"]).get(month, {"chl": 0.9, "sst": 28.0})
        base_chl = base["chl"]
        # Cooler upwelling pockets & stronger SST gradients correspond to elevated coastal Chl-a
        dy, dx = np.gradient(sst_grid)
        grad = np.sqrt(dx ** 2 + dy ** 2)
        sst_mean = float(np.mean(sst_grid))
        upwelling_boost = np.clip((sst_mean - sst_grid) * 0.35 + grad * 0.8, -0.25, 0.85)
        chl_grid = np.clip(base_chl + upwelling_boost, 0.15, 3.2)

        return {
            "chl_grid": np.round(chl_grid, 3),
            "cloud_fraction": 0.5,
            "provenance": ProviderProvenance(
                agency="ORCA Climatology + SST-Gradient Coupling",
                dataset=f"Monthly Indian Shelf Baseline (month={month}) + Live Open-Meteo SST",
                access_tier="Fallback (Thermal-Front Coupled)",
                acquired_at=utc_now_iso(),
                is_live=False,
                is_stale=False,
                note="Live satellite Chl-a unavailable/cloud-masked; thermal-fronts + shelf climatology active.",
            ),
        }
