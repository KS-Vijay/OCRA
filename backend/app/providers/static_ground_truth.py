import math
from typing import Any, Dict, List

INDIAN_PORTS: List[Dict[str, Any]] = [
    {
        "id": "port_vizag",
        "name": "Visakhapatnam Fishing Harbor",
        "state": "Andhra Pradesh",
        "region": "bay_of_bengal",
        "coast": "east",
        "coords": [83.2985, 17.6980],
        "landmark": "Dolphin's Nose Lighthouse",
        "vessels_active": 420,
        "primary_catch": ["Yellowfin Tuna", "King Seer / Vanjaram", "Indian Mackerel", "Tiger Prawn"],
    },
    {
        "id": "port_chennai",
        "name": "Chennai Kasimedu Harbor",
        "state": "Tamil Nadu",
        "region": "bay_of_bengal",
        "coast": "east",
        "coords": [80.2980, 13.1250],
        "landmark": "Chennai Lighthouse & Ennore Shoals",
        "vessels_active": 650,
        "primary_catch": ["King Seer / Vanjaram", "Indian Oil Sardine", "Silver Pomfret"],
    },
    {
        "id": "port_rameswaram",
        "name": "Rameswaram / Mandapam Jetty",
        "state": "Tamil Nadu",
        "region": "palk_bay",
        "coast": "east",
        "coords": [79.3129, 9.2876],
        "landmark": "Pamban Bridge Lighthouse",
        "vessels_active": 310,
        "primary_catch": ["Silver Pomfret", "King Seer / Vanjaram", "Tiger Prawn"],
    },
    {
        "id": "port_kochi",
        "name": "Kochi Thoppumpady Harbor",
        "state": "Kerala",
        "region": "arabian_sea",
        "coast": "west",
        "coords": [76.2673, 9.9312],
        "landmark": "Fort Kochi Lighthouse",
        "vessels_active": 580,
        "primary_catch": ["Indian Oil Sardine", "Indian Mackerel", "Yellowfin Tuna", "Tiger Prawn"],
    },
    {
        "id": "port_mumbai",
        "name": "Mumbai Sassoon Dock",
        "state": "Maharashtra",
        "region": "konkan_karnataka",
        "coast": "west",
        "coords": [72.8250, 18.9167],
        "landmark": "Prongs Reef Lighthouse",
        "vessels_active": 490,
        "primary_catch": ["Silver Pomfret", "Indian Mackerel", "Tiger Prawn"],
    },
    {
        "id": "port_mangaluru",
        "name": "Mangaluru Bunder Harbor",
        "state": "Karnataka",
        "region": "konkan_karnataka",
        "coast": "west",
        "coords": [74.8280, 12.8530],
        "landmark": "Kaup / Suratkal Lighthouse",
        "vessels_active": 540,
        "primary_catch": ["Indian Oil Sardine", "Indian Mackerel", "King Seer / Vanjaram"],
    },
    {
        "id": "port_veraval",
        "name": "Veraval Harbor",
        "state": "Gujarat",
        "region": "gujarat_coast",
        "coast": "west",
        "coords": [70.3667, 20.9000],
        "landmark": "Veraval Lighthouse & Somnath Point",
        "vessels_active": 720,
        "primary_catch": ["Silver Pomfret", "King Seer / Vanjaram", "Tiger Prawn"],
    },
    {
        "id": "port_paradeep",
        "name": "Paradeep Harbor",
        "state": "Odisha",
        "region": "odisha_bengal",
        "coast": "east",
        "coords": [86.6667, 20.2667],
        "landmark": "Paradeep Lighthouse",
        "vessels_active": 380,
        "primary_catch": ["Silver Pomfret", "Tiger Prawn", "Indian Mackerel"],
    },
    {
        "id": "port_digha",
        "name": "Digha / Sankarpur Fishing Harbor",
        "state": "West Bengal",
        "region": "odisha_bengal",
        "coast": "east",
        "coords": [87.5620, 21.6350],
        "landmark": "Dariapur Lighthouse",
        "vessels_active": 460,
        "primary_catch": ["Silver Pomfret", "Tiger Prawn", "Indian Mackerel"],
    },
    {
        "id": "port_tuticorin",
        "name": "Thoothukudi (Tuticorin) Harbor",
        "state": "Tamil Nadu",
        "region": "palk_bay",
        "coast": "east",
        "coords": [78.1580, 8.7950],
        "landmark": "Hare Island Lighthouse",
        "vessels_active": 410,
        "primary_catch": ["King Seer / Vanjaram", "Yellowfin Tuna", "Silver Pomfret"],
    },
    {
        "id": "port_port_blair",
        "name": "Port Blair Junglighat Jetty",
        "state": "Andaman & Nicobar Islands",
        "region": "andaman_islands",
        "coast": "east",
        "coords": [92.7280, 11.6560],
        "landmark": "North Point / Ross Island Light",
        "vessels_active": 240,
        "primary_catch": ["Yellowfin Tuna", "King Seer / Vanjaram", "Indian Mackerel"],
    },
]

MARINE_PROTECTED_AREAS: List[Dict[str, Any]] = [
    {
        "id": "mpa_gulf_of_mannar",
        "name": "Gulf of Mannar Marine Biosphere Reserve",
        "region": "palk_bay",
        "type": "No-Take Marine National Park (21 Islands)",
        "coordinates": [[[78.80, 8.80], [79.40, 8.80], [79.40, 9.25], [78.80, 9.25], [78.80, 8.80]]],
        "active_months": list(range(1, 13)),
        "regulation": "Commercial trawling strictly prohibited year-round (21-island core zone).",
    },
    {
        "id": "mpa_gahirmatha",
        "name": "Gahirmatha Marine Sanctuary (Odisha)",
        "region": "odisha_bengal",
        "type": "Olive Ridley Sea Turtle Mass Nesting Buffer (5 km seaward)",
        "coordinates": [[[86.75, 20.40], [87.15, 20.40], [87.15, 20.80], [86.75, 20.80], [86.75, 20.40]]],
        "active_months": [11, 12, 1, 2, 3, 4, 5],
        "regulation": "5 km seaward buffer prohibited Nov 1 – May 31 for Olive Ridley mass nesting.",
    },
    {
        "id": "mpa_sundarbans",
        "name": "Sundarbans Biosphere Core Sanctuary (West Bengal)",
        "region": "odisha_bengal",
        "type": "Mangrove & Estuarine Biodiversity Core Zone",
        "coordinates": [[[88.50, 21.55], [89.05, 21.55], [89.05, 21.95], [88.50, 21.95], [88.50, 21.55]]],
        "active_months": list(range(1, 13)),
        "regulation": "Core sanctuary waters prohibited without Forest Dept permit.",
    },
    {
        "id": "mpa_malvan",
        "name": "Malvan Marine Sanctuary (Maharashtra)",
        "region": "konkan_karnataka",
        "type": "Coastal Coral & Pearl Oyster Reserve",
        "coordinates": [[[73.40, 15.95], [73.55, 15.95], [73.55, 16.10], [73.40, 16.10], [73.40, 15.95]]],
        "active_months": list(range(1, 13)),
        "regulation": "Core zone restricted to non-mechanized craft only.",
    },
    {
        "id": "mpa_wandoor",
        "name": "Mahatma Gandhi Marine National Park (Wandoor, Andaman)",
        "region": "andaman_islands",
        "type": "Coral Reef Archipelago No-Take Zone",
        "coordinates": [[[92.50, 11.48], [92.65, 11.48], [92.65, 11.62], [92.50, 11.62], [92.50, 11.48]]],
        "active_months": list(range(1, 13)),
        "regulation": "Strictly no-take coral conservation park.",
    },
    {
        "id": "mpa_coringa",
        "name": "Coringa Mangroves & Coastal Sanctuary",
        "region": "bay_of_bengal",
        "type": "Estuarine Mangrove Nursery Buffer",
        "coordinates": [[[82.25, 16.75], [82.48, 16.75], [82.48, 16.95], [82.25, 16.95], [82.25, 16.75]]],
        "active_months": list(range(1, 13)),
        "regulation": "Mechanized trawling prohibited in estuarine nursery waters.",
    },
]

IMBL_LINES: List[Dict[str, Any]] = [
    {
        "id": "imbl_palk_bay",
        "name": "India–Sri Lanka IMBL (Palk Bay & Gulf of Mannar)",
        "region": "palk_bay",
        "buffer_nm": 3.0,
        "coordinates": [[79.48, 9.68], [79.55, 9.42], [79.52, 9.15], [79.40, 8.85], [79.15, 8.55]],
        "regulation": "3.0 nautical mile precautionary alert buffer before international maritime boundary.",
    },
    {
        "id": "imbl_sir_creek",
        "name": "India–Pakistan IMBL Buffer (Sir Creek / Gujarat)",
        "region": "gujarat_coast",
        "buffer_nm": 3.0,
        "coordinates": [[68.10, 23.60], [67.85, 23.25], [67.50, 22.80]],
        "regulation": "Precautionary border buffer along Pakistan maritime demarcation line.",
    },
    {
        "id": "imbl_sundarbans",
        "name": "India–Bangladesh IMBL Buffer (Bay of Bengal North)",
        "region": "odisha_bengal",
        "buffer_nm": 3.0,
        "coordinates": [[89.15, 21.65], [89.20, 21.10], [89.28, 20.50]],
        "regulation": "3.0 nautical mile precautionary alert buffer along eastern maritime boundary.",
    },
]

OPERATIONAL_EXCLUSIONS: List[Dict[str, Any]] = [
    {
        "id": "op_vizag_channel",
        "name": "Visakhapatnam Port Deep-Draft Approach Channel",
        "region": "bay_of_bengal",
        "type": "Port Traffic Separation Scheme",
        "coordinates": [[[83.31, 17.66], [83.39, 17.64], [83.39, 17.68], [83.31, 17.70], [83.31, 17.66]]],
        "regulation": "No stationary gillnetting or anchoring inside commercial shipping lane.",
    }
]

SPECIES_HABITATS: List[Dict[str, Any]] = [
    {"species": "Yellowfin Tuna", "scientific": "Thunnus albacares", "sst_min": 24.0, "sst_max": 28.0, "depth_min": 60, "depth_max": 140, "chl_min": 0.2, "chl_max": 0.6},
    {"species": "King Seer / Vanjaram", "scientific": "Scomberomorus commerson", "sst_min": 26.0, "sst_max": 29.5, "depth_min": 15, "depth_max": 60, "chl_min": 0.3, "chl_max": 1.2},
    {"species": "Indian Oil Sardine", "scientific": "Sardinella longiceps", "sst_min": 25.0, "sst_max": 29.0, "depth_min": 10, "depth_max": 40, "chl_min": 0.8, "chl_max": 2.5},
    {"species": "Indian Mackerel", "scientific": "Rastrelliger kanagurta", "sst_min": 27.0, "sst_max": 30.0, "depth_min": 15, "depth_max": 50, "chl_min": 0.5, "chl_max": 1.8},
    {"species": "Tiger Prawn", "scientific": "Penaeus monodon", "sst_min": 26.0, "sst_max": 31.0, "depth_min": 5, "depth_max": 45, "chl_min": 1.0, "chl_max": 5.0},
    {"species": "Silver Pomfret", "scientific": "Pampus argenteus", "sst_min": 25.0, "sst_max": 28.5, "depth_min": 20, "depth_max": 75, "chl_min": 0.4, "chl_max": 1.2},
]

MONTHLY_CLIMATOLOGY: Dict[str, Dict[int, Dict[str, float]]] = {
    "bay_of_bengal": {
        1: {"sst": 26.8, "chl": 0.85, "upwelling": 0.62},
        2: {"sst": 27.3, "chl": 0.78, "upwelling": 0.58},
        3: {"sst": 28.1, "chl": 0.65, "upwelling": 0.55},
        4: {"sst": 29.2, "chl": 0.52, "upwelling": 0.48},
        5: {"sst": 29.8, "chl": 0.48, "upwelling": 0.42},
        6: {"sst": 29.0, "chl": 0.95, "upwelling": 0.70},
        7: {"sst": 28.6, "chl": 1.25, "upwelling": 0.78},
        8: {"sst": 28.5, "chl": 1.32, "upwelling": 0.81},
        9: {"sst": 28.7, "chl": 1.15, "upwelling": 0.72},
        10: {"sst": 28.5, "chl": 0.98, "upwelling": 0.64},
        11: {"sst": 27.9, "chl": 1.12, "upwelling": 0.69},
        12: {"sst": 27.1, "chl": 0.95, "upwelling": 0.66},
    },
    "arabian_sea": {
        1: {"sst": 27.4, "chl": 1.05, "upwelling": 0.68},
        2: {"sst": 27.8, "chl": 0.92, "upwelling": 0.61},
        3: {"sst": 28.6, "chl": 0.74, "upwelling": 0.52},
        4: {"sst": 29.4, "chl": 0.58, "upwelling": 0.44},
        5: {"sst": 29.9, "chl": 0.62, "upwelling": 0.49},
        6: {"sst": 28.2, "chl": 1.85, "upwelling": 0.88},
        7: {"sst": 27.1, "chl": 2.15, "upwelling": 0.94},
        8: {"sst": 26.8, "chl": 2.25, "upwelling": 0.95},
        9: {"sst": 27.4, "chl": 1.75, "upwelling": 0.82},
        10: {"sst": 28.2, "chl": 1.20, "upwelling": 0.67},
        11: {"sst": 28.1, "chl": 1.10, "upwelling": 0.64},
        12: {"sst": 27.6, "chl": 1.08, "upwelling": 0.66},
    },
    "palk_bay": {
        1: {"sst": 27.0, "chl": 0.92, "upwelling": 0.55},
        2: {"sst": 27.6, "chl": 0.80, "upwelling": 0.50},
        3: {"sst": 28.5, "chl": 0.68, "upwelling": 0.46},
        4: {"sst": 29.4, "chl": 0.55, "upwelling": 0.41},
        5: {"sst": 29.5, "chl": 0.62, "upwelling": 0.45},
        6: {"sst": 28.6, "chl": 0.88, "upwelling": 0.60},
        7: {"sst": 28.2, "chl": 1.02, "upwelling": 0.65},
        8: {"sst": 28.3, "chl": 1.05, "upwelling": 0.66},
        9: {"sst": 28.6, "chl": 0.95, "upwelling": 0.61},
        10: {"sst": 28.4, "chl": 0.98, "upwelling": 0.58},
        11: {"sst": 27.7, "chl": 1.18, "upwelling": 0.64},
        12: {"sst": 27.1, "chl": 1.04, "upwelling": 0.59},
    },
}


def resolve_harbor(region: str, query_text: str = "") -> Dict[str, Any]:
    """Selects the closest matching Indian fishing harbor for the query or region."""
    q = query_text.lower()
    keyword_map = {
        "port_vizag": ["vizag", "visakhapatnam", "dolphin", "andhra", "विशाखापत्तनम", "விசாகப்பட்டினம்", "విశాఖపట్నం"],
        "port_chennai": ["chennai", "kasimedu", "ennore", "चेन्नई", "சென்னை", "காசிமேடு", "చెన్నై"],
        "port_rameswaram": ["rameswaram", "mandapam", "pamban", "palk", "mannar", "रामेश्वरम", "ராமேஸ்வரம்", "மன்னார்"],
        "port_tuticorin": ["tuticorin", "thoothukudi", "தூத்துக்குடி"],
        "port_kochi": ["kochi", "cochin", "kerala", "thoppumpady", "कोच्चि", "கொச்சி", "കൊച്ചി", "కేరళ"],
        "port_mumbai": ["mumbai", "sassoon", "maharashtra", "malvan", "मुंबई", "ਮੁੰबई", "कोकण"],
        "port_mangaluru": ["mangalore", "mangaluru", "karnataka", "karwar", "ಮಂಗಳೂರು", "ಕರ್ನಾಟಕ"],
        "port_veraval": ["veraval", "gujarat", "somnath", "okha", "porbandar", "sir creek", "वेरावल", "વેરાવળ", "ગુજરાત"],
        "port_paradeep": ["paradeep", "paradip", "odisha", "gahirmatha", "पारादीप", "ପାରାଦୀପ", "ଓଡ଼ିଶା"],
        "port_digha": ["digha", "sankarpur", "west bengal", "sundarbans", "দীঘা", "পশ্চিমবঙ্গ"],
        "port_port_blair": ["port blair", "andaman", "nicobar", "wandoor"],
    }
    for port_id, kws in keyword_map.items():
        if any(kw in q for kw in kws):
            for p in INDIAN_PORTS:
                if p["id"] == port_id:
                    return p

    for p in INDIAN_PORTS:
        if p["region"] == region:
            return p
    return INDIAN_PORTS[0]


def calculate_distance_km(coord1: List[float], coord2: List[float]) -> float:
    """Haversine distance in km between two [lon, lat] points."""
    lon1, lat1 = math.radians(coord1[0]), math.radians(coord1[1])
    lon2, lat2 = math.radians(coord2[0]), math.radians(coord2[1])
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def calculate_compass_bearing(coord1: List[float], coord2: List[float]) -> str:
    """Calculates compass bearing in degrees and 16-wind cardinal label from coord1 to coord2."""
    lon1, lat1 = math.radians(coord1[0]), math.radians(coord1[1])
    lon2, lat2 = math.radians(coord2[0]), math.radians(coord2[1])
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - (math.sin(lat1) * math.cos(lat2) * math.cos(dlon))
    compass_bearing = (math.degrees(math.atan2(x, y)) + 360) % 360
    directions = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    idx = round(compass_bearing / 22.5) % 16
    return f"{compass_bearing:.0f}° ({directions[idx]})"


def estimate_shelf_depth_m(harbor_coords: List[float], point_coords: List[float]) -> float:
    """Estimates continental shelf depth (m) based on offshore distance from coast/harbor."""
    dist_km = calculate_distance_km(harbor_coords, point_coords)
    return round(min(220.0, max(5.0, 4.0 + dist_km * 2.1)), 1)
