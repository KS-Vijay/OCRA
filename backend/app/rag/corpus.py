"""
Marine Advisory Knowledge Base (RAG corpus).

Curated, citation-tagged passages on Indian marine regulations, ocean science,
sea-state safety and fishery ecology. Each passage is a retrievable chunk with a
source label so every grounded answer can cite where its statement came from.

The passages are written as plain-language summaries of public guidance and
well-established oceanographic concepts. They are advisory-only and do not
replace official INCOIS / IMD / Fisheries Department notices.
"""
from typing import Dict, List

KB_DOCUMENTS: List[Dict[str, str]] = [
    # ---------------- Regulations & boundaries ----------------
    {
        "id": "reg_monsoon_ban",
        "title": "Uniform annual fishing ban (monsoon closure)",
        "category": "Regulation",
        "source": "Dept. of Fisheries, GoI: uniform fishing ban order (summary)",
        "text": (
            "India enforces a uniform 61-day annual fishing ban for mechanized and motorized trawlers in the "
            "Exclusive Economic Zone. On the East Coast (including Andaman & Nicobar) the ban runs from 15 April "
            "to 14 June. On the West Coast (including Lakshadweep) it runs from 1 June to 31 July. The ban protects "
            "spawning stocks and also coincides with rough monsoon seas. Traditional non-motorized craft are generally "
            "exempt, but states may add their own rules. ORCA treats Class C trawlers as NO-GO during the ban window."
        ),
    },
    {
        "id": "reg_imbl_srilanka",
        "title": "India–Sri Lanka IMBL in Palk Bay and Gulf of Mannar",
        "category": "Boundary",
        "source": "India–Sri Lanka maritime boundary agreements, 1974 & 1976 (summary)",
        "text": (
            "The International Maritime Boundary Line (IMBL) between India and Sri Lanka runs through Palk Bay and "
            "the Gulf of Mannar and was settled by agreements in 1974 and 1976. Fishing boats from Rameswaram, "
            "Mandapam and Thoothukudi operate very close to this line, and crossing it can lead to arrest and boat "
            "seizure. ORCA applies a 3.0 nautical mile precautionary alert buffer before the IMBL and never routes "
            "a vessel inside that buffer."
        ),
    },
    {
        "id": "reg_imbl_pak_bd",
        "title": "Western and eastern IMBL buffers (Sir Creek, Bangladesh)",
        "category": "Boundary",
        "source": "ORCA geofence rulebook",
        "text": (
            "On the Gujarat coast near Sir Creek, the maritime boundary with Pakistan is not fully demarcated and "
            "fishermen from Okha, Porbandar and Veraval face arrest risk when they drift north-west. In the northern "
            "Bay of Bengal, the India–Bangladesh boundary was settled by the 2014 arbitral award. ORCA treats both as "
            "IMBL geofences with a precautionary alert buffer and raises GPS proximity alarms when a vessel approaches."
        ),
    },
    {
        "id": "reg_gulf_mannar",
        "title": "Gulf of Mannar Marine National Park & Biosphere Reserve",
        "category": "Protected Area",
        "source": "Tamil Nadu Forest Dept. / MoEFCC protected area notification (summary)",
        "text": (
            "The Gulf of Mannar Marine National Park covers 21 islands between Rameswaram and Thoothukudi and lies "
            "within the larger Gulf of Mannar Biosphere Reserve. It protects coral reefs, seagrass beds and the dugong. "
            "Commercial trawling inside the core zone is prohibited. ORCA marks it as a no-take MPA and the A* router "
            "assigns infinite cost to its cells."
        ),
    },
    {
        "id": "reg_gahirmatha",
        "title": "Gahirmatha Marine Sanctuary and Olive Ridley nesting",
        "category": "Protected Area",
        "source": "Odisha Forest Dept. sanctuary rules (summary)",
        "text": (
            "Gahirmatha Marine Sanctuary off Odisha is one of the world's largest mass-nesting (arribada) sites of the "
            "Olive Ridley sea turtle. During the nesting season (roughly November to May) fishing is restricted in a "
            "seaward buffer, and trawlers must use Turtle Excluder Devices (TEDs) nearby. ORCA flags this sanctuary as "
            "a seasonal restricted zone for Paradeep and Dhamra fleets."
        ),
    },
    {
        "id": "reg_other_mpas",
        "title": "Other coastal sanctuaries: Malvan, Wandoor, Sundarbans, Coringa",
        "category": "Protected Area",
        "source": "ORCA geofence rulebook",
        "text": (
            "Malvan Marine Sanctuary in Maharashtra protects coral and rocky reef habitat; Mahatma Gandhi Marine "
            "National Park at Wandoor near Port Blair protects coral reefs; the Sundarbans core zone in West Bengal "
            "protects mangrove estuaries; and Coringa near Kakinada protects a mangrove nursery. Mechanized fishing is "
            "restricted or prohibited in these core zones, and ORCA excludes them from routes and PFZ recommendations."
        ),
    },
    {
        "id": "reg_port_channels",
        "title": "Port approach channels and shipping lanes",
        "category": "Regulation",
        "source": "ORCA geofence rulebook",
        "text": (
            "Deep-draft approach channels of major ports such as Visakhapatnam carry large merchant ships with limited "
            "manoeuvrability. Stationary gillnetting and anchoring inside these lanes is unsafe and usually prohibited. "
            "ORCA marks port traffic separation zones as operational exclusions and steers routes around them."
        ),
    },
    # ---------------- Sea state & meteorology ----------------
    {
        "id": "sea_state_douglas",
        "title": "WMO sea state code (wave height categories)",
        "category": "Sea State",
        "source": "WMO Sea State Code (Douglas scale)",
        "text": (
            "The WMO sea state code describes significant wave height (Hs): 0 calm-glassy (0 m), 1 calm-rippled "
            "(0–0.1 m), 2 smooth (0.1–0.5 m), 3 slight (0.5–1.25 m), 4 moderate (1.25–2.5 m), 5 rough (2.5–4 m), "
            "6 very rough (4–6 m), 7 high (6–9 m), 8 very high (9–14 m) and 9 phenomenal (over 14 m). Small "
            "traditional craft become unsafe from the 'moderate' category, while larger trawlers can work into 'rough' seas."
        ),
    },
    {
        "id": "sea_vessel_thresholds",
        "title": "ORCA vessel-class wave and wind thresholds",
        "category": "Safety Rulebook",
        "source": "ORCA hard safety rulebook",
        "text": (
            "ORCA uses three vessel classes. Class A (canoe / kattumaram, non-motorized): SAFE below 1.25 m Hs, NO-GO "
            "at 2.0 m or more. Class B (motorized FRP boat with outboard engine): SAFE below 2.0 m, NO-GO at 2.5 m or "
            "more. Class C (mechanized trawler over 100 HP): SAFE below 2.5 m, NO-GO at 4.0 m or more. Values between "
            "the two limits are CAUTION. Sustained winds of 28 knots or more trigger a NO-GO for all small craft. "
            "These rules are enforced by a hard output safety rail that cannot be overridden by the language model."
        ),
    },
    {
        "id": "met_cyclone_categories",
        "title": "IMD classification of cyclonic disturbances",
        "category": "Meteorology",
        "source": "India Meteorological Department classification (summary)",
        "text": (
            "IMD classifies low-pressure systems in the North Indian Ocean by maximum sustained wind: Depression "
            "17–27 knots, Deep Depression 28–33 knots, Cyclonic Storm 34–47 knots, Severe Cyclonic Storm 48–63 knots, "
            "Very Severe Cyclonic Storm 64–89 knots, Extremely Severe Cyclonic Storm 90–119 knots and Super Cyclonic "
            "Storm 120 knots or more. Fishermen are advised not to venture into the sea once a depression is forecast "
            "to intensify near their coast."
        ),
    },
    {
        "id": "met_port_signals",
        "title": "Port warning signals",
        "category": "Meteorology",
        "source": "IMD port warning signal system (summary)",
        "text": (
            "Indian ports hoist storm warning signals numbered I to XI. Signals I and II are distant cautionary and "
            "warning signals; III and IV are local cautionary and warning signals; V to VIII indicate danger with the "
            "storm expected to cross the coast near the port; IX and X indicate great danger; and XI indicates that "
            "communication with the warning centre has failed. Port authorities use ORCA bulletins as decision support "
            "before choosing which signal to hoist; the final decision always rests with the officer."
        ),
    },
    {
        "id": "met_cyclone_seasons",
        "title": "Cyclone seasons around India",
        "category": "Meteorology",
        "source": "North Indian Ocean climatology (summary)",
        "text": (
            "The North Indian Ocean has two cyclone seasons: pre-monsoon (April to June) and post-monsoon (October to "
            "December). The Bay of Bengal produces more and stronger cyclones than the Arabian Sea, so Odisha, Andhra "
            "Pradesh, Tamil Nadu and West Bengal coasts face higher landfall risk in October–November. The Arabian Sea "
            "has seen more intense cyclones in recent decades as it warms."
        ),
    },
    {
        "id": "met_lightning",
        "title": "Lightning and squall risk at sea",
        "category": "Meteorology",
        "source": "ORCA atmospheric hazard model",
        "text": (
            "Thunderstorms and squalls are a leading cause of small-boat accidents along the Indian coast, especially "
            "during monsoon onset and the post-monsoon season. ORCA estimates lightning and squall risk from convective "
            "available potential energy (CAPE), WMO thunderstorm weather codes and wind gusts. A HIGH lightning risk "
            "lowers the verdict to CAUTION or NO-GO for open boats, which have no shelter from strikes."
        ),
    },
    {
        "id": "tide_bar_crossing",
        "title": "Tides and harbour bar crossing",
        "category": "Tides",
        "source": "ORCA tidal analysis operator",
        "text": (
            "Many Indian fishing harbours sit behind river mouths or sand bars. Crossing the bar is most dangerous "
            "on an ebb (falling) tide against an incoming swell, because opposing current steepens the waves. ORCA "
            "computes high/low tide times, the current phase (flood, ebb or slack) and flags bar-crossing risk when "
            "an ebb coincides with swell above about 1.5 m. Departing or returning near high water is usually safest."
        ),
    },
    {
        "id": "tide_regimes",
        "title": "Tidal regimes along the Indian coast",
        "category": "Tides",
        "source": "Indian coastal tide climatology (summary)",
        "text": (
            "Most of the Indian coastline has semi-diurnal or mixed semi-diurnal tides: two high and two low waters "
            "each day. Tidal range is small on the south-east coast (often under 1 m around Chennai) and large in the "
            "Gulf of Khambhat and Gulf of Kutch, where spring ranges can exceed 8–10 m. Large ranges create strong "
            "tidal currents that matter for small craft."
        ),
    },
    # ---------------- Ocean science & PFZ method ----------------
    {
        "id": "sci_pfz_method",
        "title": "How Potential Fishing Zones (PFZ) are identified",
        "category": "Ocean Science",
        "source": "INCOIS PFZ methodology (public summary)",
        "text": (
            "Potential Fishing Zone advisories combine satellite sea surface temperature (SST) and ocean colour "
            "(chlorophyll-a). Fish such as sardine, mackerel and tuna aggregate near thermal fronts and productive "
            "chlorophyll patches, where food is concentrated. Zones are described to fishermen by bearing, distance and "
            "depth from a known landmark such as a lighthouse. INCOIS issues official PFZ advisories in local languages; "
            "ORCA reproduces the method transparently and always points users to the official advisory."
        ),
    },
    {
        "id": "sci_thermal_fronts",
        "title": "Thermal fronts",
        "category": "Ocean Science",
        "source": "Oceanographic front detection literature (summary)",
        "text": (
            "A thermal front is a narrow band where sea surface temperature changes quickly over a short distance. ORCA "
            "computes the horizontal gradient magnitude of SST in degrees Celsius per kilometre on a spherical grid. "
            "Fronts mark the meeting of water masses, often with upwelling of nutrient-rich water, and are favoured "
            "feeding grounds for pelagic fish. Gradients above roughly 0.15 °C/km are treated as front candidates."
        ),
    },
    {
        "id": "sci_chlorophyll",
        "title": "Chlorophyll-a and primary productivity",
        "category": "Ocean Science",
        "source": "Ocean colour remote sensing (summary)",
        "text": (
            "Chlorophyll-a concentration measured by ocean-colour satellites indicates phytoplankton biomass, the base "
            "of the marine food web. Moderate values (about 0.2 to 3 mg/m³) mark productive water that attracts "
            "plankton-feeding fish. Very high values near river mouths can indicate turbid or eutrophic water and "
            "algal blooms, which may cause low oxygen. Cloud cover during the monsoon often blocks ocean-colour data."
        ),
    },
    {
        "id": "sci_eddies",
        "title": "Mesoscale eddies and the Okubo–Weiss parameter",
        "category": "Ocean Science",
        "source": "Okubo (1970); Weiss (1991)",
        "text": (
            "Mesoscale eddies are rotating water masses tens to hundreds of kilometres across. The Okubo–Weiss "
            "parameter W = sn² + ss² − ω² separates rotation-dominated regions (W < 0, eddy cores) from strain-dominated "
            "regions. ORCA computes W from altimetry-derived geostrophic currents. Cyclonic eddies in the northern "
            "hemisphere can lift nutrients toward the surface and are linked to higher productivity, while "
            "anticyclonic eddies are often warmer and less productive."
        ),
    },
    {
        "id": "sci_upwelling_kerala",
        "title": "South-west monsoon upwelling off Kerala and Karnataka",
        "category": "Ocean Science",
        "source": "Arabian Sea upwelling studies (summary)",
        "text": (
            "During the south-west monsoon (roughly June to September), alongshore winds drive coastal upwelling off "
            "Kerala, Karnataka and southern Maharashtra. Cool, nutrient-rich water rises, chlorophyll increases sharply "
            "and the Indian oil sardine and Indian mackerel fisheries benefit. Weak monsoons or warm anomalies reduce "
            "upwelling and can cause poor sardine years."
        ),
    },
    {
        "id": "sci_marine_heatwaves",
        "title": "Marine heatwaves and warming in Indian seas",
        "category": "Climate",
        "source": "Indian Ocean warming studies (summary)",
        "text": (
            "The tropical Indian Ocean is one of the fastest-warming ocean regions. Marine heatwaves, periods of "
            "unusually high SST lasting days to weeks, can bleach corals in the Gulf of Mannar, Lakshadweep and "
            "Andaman, displace pelagic fish to deeper or cooler water, and reduce chlorophyll. ORCA's What-If simulator "
            "applies an SST anomaly to live grids to show how PFZ suitability changes under warming."
        ),
    },
    {
        "id": "sci_productivity_decline",
        "title": "Why fish catch can decline in a region",
        "category": "Ecology",
        "source": "ORCA productivity attribution operator",
        "text": (
            "A fall in catch can have several drivers: warmer than normal SST that pushes fish away, lower chlorophyll "
            "(less food), weaker fronts and upwelling, overfishing, juvenile catch, habitat damage and pollution. ORCA "
            "compares current SST and chlorophyll with a monthly climatology baseline and reports anomalies as likely "
            "physical drivers; it cannot measure fishing pressure, which needs landing data from fisheries departments."
        ),
    },
    # ---------------- Species ----------------
    {
        "id": "sp_oil_sardine",
        "title": "Indian oil sardine (Sardinella longiceps)",
        "category": "Species",
        "source": "CMFRI fishery profiles (summary)",
        "text": (
            "The Indian oil sardine (mathi / chaala in Kerala, tarli in Maharashtra) is a plankton-feeding pelagic fish "
            "of the south-west coast. It thrives in cool upwelled water with high chlorophyll and is very sensitive to "
            "warming and to El Niño years. Its landings swing strongly from year to year, which makes it a key "
            "indicator species for ORCA's productivity diagnostics."
        ),
    },
    {
        "id": "sp_mackerel",
        "title": "Indian mackerel (Rastrelliger kanagurta)",
        "category": "Species",
        "source": "CMFRI fishery profiles (summary)",
        "text": (
            "Indian mackerel (ayala / bangda) is a shoaling pelagic fish found along both coasts in shelf waters, "
            "feeding on plankton near productive fronts. It is caught by ring seines, gillnets and trawlers and is an "
            "affordable protein for coastal communities."
        ),
    },
    {
        "id": "sp_tuna",
        "title": "Yellowfin tuna (Thunnus albacares)",
        "category": "Species",
        "source": "IOTC species summary",
        "text": (
            "Yellowfin tuna is an oceanic predator found in warm offshore waters beyond the continental shelf, often "
            "near thermal fronts and eddy edges where prey concentrates. In India it is targeted by longliners and "
            "gillnetters from Visakhapatnam, Kochi, Thoothukudi and the Andaman Islands. Reaching tuna grounds usually "
            "needs Class B or Class C vessels with good sea conditions."
        ),
    },
    {
        "id": "sp_seer_pomfret_prawn",
        "title": "King seer, silver pomfret and tiger prawn",
        "category": "Species",
        "source": "CMFRI fishery profiles (summary)",
        "text": (
            "King seer (vanjaram / surmai / neymeen) is a high-value predator of coastal shelf waters. Silver pomfret "
            "(paplet / vaval) lives over muddy shelf bottoms and is fished heavily off Gujarat and Maharashtra. Tiger "
            "prawn is a demersal crustacean of shallow, muddy and estuarine waters and depends on mangrove nurseries "
            "such as the Sundarbans and Coringa."
        ),
    },
    # ---------------- Safety practice & technology ----------------
    {
        "id": "safe_equipment",
        "title": "Essential safety equipment for small fishing boats",
        "category": "Safety Practice",
        "source": "Small-scale fisheries sea-safety guidance (summary)",
        "text": (
            "Every crew member should wear a life jacket. Boats should carry a buoyant ring, a working radio or "
            "mobile phone in a waterproof pouch, a distress transmitter where available, drinking water, a first-aid "
            "kit, a torch and flares. Tell someone ashore your planned route and return time. Turn back early when "
            "wind or swell increases; do not wait for conditions to become dangerous."
        ),
    },
    {
        "id": "safe_dat_navic",
        "title": "Satellite distress and messaging devices for fishermen",
        "category": "Safety Practice",
        "source": "ISRO fisheries technology programmes (summary)",
        "text": (
            "ISRO has developed a Distress Alert Transmitter (DAT) that sends a vessel's position by satellite to "
            "rescue coordination centres, and NavIC-based messaging receivers that deliver weather, cyclone and PFZ "
            "messages to boats beyond mobile coverage. ORCA's at-sea cockpit is designed for the same low-bandwidth "
            "setting: it caches the last advisory and checks geofences from GPS without a network connection."
        ),
    },
    {
        "id": "safe_advisory_only",
        "title": "Advisory-only status and official sources",
        "category": "Governance",
        "source": "ORCA governance policy",
        "text": (
            "ORCA-Agents is an advisory decision-support system, not an official warning service. Official Potential "
            "Fishing Zone advisories and ocean-state forecasts are issued by INCOIS, and official weather, cyclone and "
            "port warnings are issued by IMD. Users must check those official sources before sailing. ORCA shows data "
            "provenance, live or fallback status and model confidence for every answer so users can judge reliability."
        ),
    },
    {
        "id": "gov_hitl_broadcast",
        "title": "Human-in-the-loop bulletin broadcast",
        "category": "Governance",
        "source": "ORCA governance policy",
        "text": (
            "Advisory bulletins drafted by ORCA for port and fisheries authorities are never broadcast automatically. "
            "An authorised officer reviews the draft, can edit it, and must approve it before it is marked as issued. "
            "Every draft, approval and rejection is stored in an audit log with time and officer name."
        ),
    },
    # ---------------- Data sources ----------------
    {
        "id": "data_sources",
        "title": "Data sources used by ORCA",
        "category": "Data",
        "source": "ORCA provenance registry",
        "text": (
            "Tier 1 (no key): Open-Meteo marine and weather forecasts (waves, wind, sea level, SST), NASA JPL MUR SST "
            "via NOAA ERDDAP, NOAA VIIRS chlorophyll via ERDDAP, and GDACS tropical cyclone alerts. Tier 2 (free "
            "registration): Copernicus Marine chlorophyll and DUACS altimetry, and pyTMD harmonic tides with a local "
            "tide atlas. Tier 3 (national): ISRO MOSDAC INSAT-3D SST and optional IMD / INCOIS institutional endpoints. "
            "When a feed is unavailable ORCA falls back to climatology and labels the result as fallback."
        ),
    },
    {
        "id": "data_sst_sources",
        "title": "Satellite sea surface temperature",
        "category": "Data",
        "source": "NASA JPL MUR SST / ISRO MOSDAC (summary)",
        "text": (
            "Sea surface temperature is measured by infrared and microwave satellite sensors. The Multi-scale "
            "Ultra-high Resolution (MUR) analysis blends several sensors into a daily, gap-free 0.01° global field. "
            "India's INSAT-3D/3DR imagers provide frequent geostationary SST over the Indian Ocean through MOSDAC. "
            "Infrared SST is blocked by clouds, so monsoon-season gaps are filled by blended analyses."
        ),
    },
]
