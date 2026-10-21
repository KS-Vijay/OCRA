import math
from typing import Dict, List, Any

# Major Indian Fishing Harbors, Landing Centers & Coastal Lighthouses
INDIAN_PORTS = [
    {
        "id": "port_vizag",
        "name": "Visakhapatnam Fishing Harbor",
        "state": "Andhra Pradesh",
        "region": "bay_of_bengal",
        "coords": [83.2985, 17.6980],  # [lon, lat]
        "landmark": "Dolphin's Nose Lighthouse (bearing 165°)",
        "vessels_active": 420,
        "primary_catch": ["Yellowfin Tuna", "Ribbonfish", "Tiger Prawns", "Mackerel"]
    },
    {
        "id": "port_chennai",
        "name": "Chennai Kasimedu Harbor",
        "state": "Tamil Nadu",
        "region": "bay_of_bengal",
        "coords": [80.2980, 13.1250],
        "landmark": "Chennai Lighthouse & Ennore Shoals",
        "vessels_active": 650,
        "primary_catch": ["King Seer", "Sardines", "Squid", "Crabs"]
    },
    {
        "id": "port_rameswaram",
        "name": "Rameswaram / Mandapam Jetty",
        "state": "Tamil Nadu",
        "region": "palk_bay",
        "coords": [79.3129, 9.2876],
        "landmark": "Pamban Bridge Lighthouse",
        "vessels_active": 310,
        "primary_catch": ["Blue Swimmer Crab", "Squid", "Silver Pomfret"]
    },
    {
        "id": "port_kochi",
        "name": "Kochi Thoppumpady Harbor",
        "state": "Kerala",
        "region": "arabian_sea",
        "coords": [76.2673, 9.9312],
        "landmark": "Fort Kochi Lighthouse",
        "vessels_active": 580,
        "primary_catch": ["Indian Oil Sardine", "Mackerel", "Tuna", "Deep-sea shrimp"]
    },
    {
        "id": "port_mumbai",
        "name": "Mumbai Sassoon Dock",
        "state": "Maharashtra",
        "region": "arabian_sea",
        "coords": [72.8250, 18.9167],
        "landmark": "Prongs Reef Lighthouse",
        "vessels_active": 490,
        "primary_catch": ["Bombay Duck", "White Pomfret", "Ribbonfish", "Prawns"]
    },
    {
        "id": "port_veraval",
        "name": "Veraval Harbor",
        "state": "Gujarat",
        "region": "arabian_sea",
        "coords": [70.3667, 20.9000],
        "landmark": "Veraval Light & Somnath Point",
        "vessels_active": 720,
        "primary_catch": ["Silver Pomfret", "Hilsa", "Cuttlefish", "Croaker"]
    },
    {
        "id": "port_paradeep",
        "name": "Paradeep Harbor",
        "state": "Odisha",
        "region": "bay_of_bengal",
        "coords": [86.6667, 20.2667],
        "landmark": "Paradeep Lighthouse",
        "vessels_active": 380,
        "primary_catch": ["Hilsa", "Black Pomfret", "Tiger Prawn"]
    }
]

# Ecologically Sensitive & No-Take Marine Protected Areas (MPAs)
MARINE_PROTECTED_AREAS = [
    {
        "id": "mpa_gulf_of_mannar",
        "name": "Gulf of Mannar Marine Biosphere Reserve",
        "region": "palk_bay",
        "type": "No-Take Marine National Park (21 Islands)",
        "coordinates": [
            [[78.80, 8.80], [79.40, 8.80], [79.40, 9.25], [78.80, 9.25], [78.80, 8.80]]
        ],
        "regulation": "Strictly prohibited for commercial trawling. Coral reef conservation."
    },
    {
        "id": "mpa_gahirmatha",
        "name": "Gahirmatha Marine Sanctuary",
        "region": "bay_of_bengal",
        "type": "Olive Ridley Sea Turtle Breeding Zone",
        "coordinates": [
            [[86.75, 20.40], [87.15, 20.40], [87.15, 20.80], [86.75, 20.80], [86.75, 20.40]]
        ],
        "regulation": "Seasonal fishing prohibition in force (November to May)."
    },
    {
        "id": "mpa_malvan",
        "name": "Malvan Marine Sanctuary",
        "region": "arabian_sea",
        "type": "Coastal Coral & Pearl Oyster Reserve",
        "coordinates": [
            [[73.40, 15.95], [73.55, 15.95], [73.55, 16.10], [73.40, 16.10], [73.40, 15.95]]
        ],
        "regulation": "Core zone restricted to artisanal non-mechanized craft only."
    }
]

# Oceanographic Indicator Grid Generator
def generate_oceanographic_features(region: str = "bay_of_bengal", sst_anomaly: float = 0.0) -> Dict[str, Any]:
    """
    Generates synthetic but scientifically calibrated oceanographic features:
    - SST (°C) thermal fronts
    - Chlorophyll-a (mg/m³) plumes
    - Potential Fishing Zones (PFZ)
    - Active wave hazard zones & wind fields
    """
    if region == "arabian_sea":
        base_lon, base_lat = 72.0, 18.0
        harbor = INDIAN_PORTS[3]  # Kochi / Mumbai
    elif region == "palk_bay":
        base_lon, base_lat = 79.5, 9.3
        harbor = INDIAN_PORTS[2]  # Rameswaram
    else:  # bay_of_bengal default (Vizag - Chennai sector)
        base_lon, base_lat = 83.5, 17.5
        harbor = INDIAN_PORTS[0]  # Vizag

    # 1. Thermal Front Lines (SST Gradient > 0.5 °C/km)
    base_sst = 28.4 + sst_anomaly
    thermal_fronts = [
        {
            "id": "front_1",
            "name": f"Offshore Thermal Front A ({base_sst:.1f}°C to {base_sst-1.2:.1f}°C)",
            "gradient_deg_c_per_km": 0.62,
            "sst_core": round(base_sst, 1),
            "upwelling_strength": "High",
            "coordinates": [
                [base_lon + 0.25, base_lat - 0.20],
                [base_lon + 0.40, base_lat - 0.05],
                [base_lon + 0.55, base_lat + 0.15],
                [base_lon + 0.70, base_lat + 0.35]
            ]
        },
        {
            "id": "front_2",
            "name": f"Slope Edge Front B ({base_sst-0.4:.1f}°C to {base_sst-1.6:.1f}°C)",
            "gradient_deg_c_per_km": 0.54,
            "sst_core": round(base_sst - 0.5, 1),
            "upwelling_strength": "Moderate",
            "coordinates": [
                [base_lon + 0.15, base_lat + 0.30],
                [base_lon + 0.35, base_lat + 0.45],
                [base_lon + 0.60, base_lat + 0.60]
            ]
        }
    ]

    # 2. Chlorophyll-a Plumes (0.35 - 1.80 mg/m³)
    chlorophyll_plumes = [
        {
            "id": "chl_plume_alpha",
            "name": "High Phytoplankton Upwelling Plume Alpha",
            "mean_chl_mg_m3": 1.45,
            "plankton_density": "Optimal (Diatom bloom)",
            "coordinates": [
                [
                    [base_lon + 0.30, base_lat - 0.15],
                    [base_lon + 0.60, base_lat - 0.10],
                    [base_lon + 0.65, base_lat + 0.20],
                    [base_lon + 0.35, base_lat + 0.15],
                    [base_lon + 0.30, base_lat - 0.15]
                ]
            ]
        },
        {
            "id": "chl_plume_beta",
            "name": "Coastal Shelf Enrichment Plume Beta",
            "mean_chl_mg_m3": 0.85,
            "plankton_density": "Moderate",
            "coordinates": [
                [
                    [base_lon + 0.10, base_lat + 0.25],
                    [base_lon + 0.40, base_lat + 0.35],
                    [base_lon + 0.45, base_lat + 0.55],
                    [base_lon + 0.15, base_lat + 0.45],
                    [base_lon + 0.10, base_lat + 0.25]
                ]
            ]
        }
    ]

    # 3. Synthesized Potential Fishing Zones (PFZs)
    # Intersects thermal fronts with chlorophyll bloom & 50m-200m shelf
    pfz_zones = [
        {
            "id": "pfz_zone_prime",
            "name": "PFZ Advisory Sector 1 (Tuna & Seerfish Aggregation)",
            "target_species": ["Yellowfin Tuna", "Skipjack", "Carangids", "Seerfish"],
            "depth_range_m": "65m - 120m",
            "sst_deg_c": round(base_sst - 0.6, 1),
            "chlorophyll_mg_m3": 1.38,
            "confidence": 0.94,
            "bearing_from_harbor": f"32 km bearing 108° (ESE) from {harbor['name']}",
            "center_point": [base_lon + 0.45, base_lat + 0.05],
            "coordinates": [
                [base_lon + 0.35, base_lat - 0.05],
                [base_lon + 0.55, base_lat + 0.00],
                [base_lon + 0.52, base_lat + 0.18],
                [base_lon + 0.38, base_lat + 0.12],
                [base_lon + 0.35, base_lat - 0.05]
            ]
        },
        {
            "id": "pfz_zone_secondary",
            "name": "PFZ Advisory Sector 2 (Mackerel & Ribbonfish Shoal)",
            "target_species": ["Indian Mackerel", "Ribbonfish", "Squid"],
            "depth_range_m": "40m - 75m",
            "sst_deg_c": round(base_sst - 0.3, 1),
            "chlorophyll_mg_m3": 0.92,
            "confidence": 0.88,
            "bearing_from_harbor": f"45 km bearing 065° (ENE) from {harbor['name']}",
            "center_point": [base_lon + 0.30, base_lat + 0.40],
            "coordinates": [
                [base_lon + 0.20, base_lat + 0.32],
                [base_lon + 0.38, base_lat + 0.38],
                [base_lon + 0.40, base_lat + 0.50],
                [base_lon + 0.22, base_lat + 0.44],
                [base_lon + 0.20, base_lat + 0.32]
            ]
        }
    ]

    # 4. Marine Hazard Zones (High Waves Hs > 2.5m or Gale Cones)
    hazard_zones = [
        {
            "id": "hazard_rough_seas",
            "name": "Rough Sea Warning Zone (Wave Hs: 2.8m - 3.2m)",
            "alert_level": "WARNING",
            "wave_height_m": 3.0,
            "wind_speed_knots": 28,
            "wind_direction": "SSW (205°)",
            "coordinates": [
                [
                    [base_lon + 0.80, base_lat - 0.40],
                    [base_lon + 1.25, base_lat - 0.40],
                    [base_lon + 1.25, base_lat + 0.20],
                    [base_lon + 0.80, base_lat + 0.20],
                    [base_lon + 0.80, base_lat - 0.40]
                ]
            ]
        }
    ]

    return {
        "region": region,
        "base_harbor": harbor,
        "thermal_fronts": thermal_fronts,
        "chlorophyll_plumes": chlorophyll_plumes,
        "pfz_zones": pfz_zones,
        "hazard_zones": hazard_zones,
        "marine_protected_areas": [m for m in MARINE_PROTECTED_AREAS if m["region"] == region or region == "bay_of_bengal"]
    }

def calculate_distance_km(coord1: List[float], coord2: List[float]) -> float:
    """Haversine distance in km between two [lon, lat] points."""
    lon1, lat1 = math.radians(coord1[0]), math.radians(coord1[1])
    lon2, lat2 = math.radians(coord2[0]), math.radians(coord2[1])
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return 6371.0 * c

def calculate_compass_bearing(coord1: List[float], coord2: List[float]) -> str:
    """Calculates compass quadrant bearing from coord1 to coord2."""
    lon1, lat1 = math.radians(coord1[0]), math.radians(coord1[1])
    lon2, lat2 = math.radians(coord2[0]), math.radians(coord2[1])
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - (math.sin(lat1) * math.cos(lat2) * math.cos(dlon))
    initial_bearing = math.degrees(math.atan2(x, y))
    compass_bearing = (initial_bearing + 360) % 360
    
    directions = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
                  "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    idx = round(compass_bearing / 22.5) % 16
    return f"{compass_bearing:.0f}° ({directions[idx]})"
