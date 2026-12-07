import networkx as nx
from typing import Any, Dict, List, Optional


class MarineSGMKG:
    """
    Spatially-explicit Geospatial Modeling Knowledge Graph (S-GMKG)
    for the Marine Ecosystem domain, based on GeoGraphRAG (Liang et al., 2025).
    """

    def __init__(self) -> None:
        self.graph = nx.DiGraph()
        self._build_ontology()

    def _build_ontology(self) -> None:
        io_entities = {
            "SST_Raster": {"type": "IO_Data", "desc": "Sea Surface Temperature grid from NASA JPL MUR SST / Open-Meteo (°C)"},
            "SSHA_Altimetry_Field": {"type": "IO_Data", "desc": "Copernicus DUACS NRT Sea Level Anomaly (SLA) & Geostrophic Currents (u, v)"},
            "Chlorophyll_Raster": {"type": "IO_Data", "desc": "Chlorophyll-a concentration from NOAA/Copernicus/OCM-3 (mg/m³)"},
            "Bathymetry_Vector": {"type": "IO_Data", "desc": "GEBCO / shelf depth contours (20m, 50m, 100m, 200m isobaths)"},
            "Wind_Vector_Field": {"type": "IO_Data", "desc": "10m wind speed, gusts, and direction (knots)"},
            "Wave_Field": {"type": "IO_Data", "desc": "Significant wave height Hs (m) and swell period Tp (s)"},
            "Tide_Series": {"type": "IO_Data", "desc": "Hourly sea-level & harmonic high/low tide curve (m MSL)"},
            "Lightning_Squall_Field": {"type": "IO_Data", "desc": "Convective CAPE, WMO thunderstorm codes & GDACS cyclone tracks"},
            "Climatology_Baseline": {"type": "IO_Data", "desc": "Monthly historical SST, Chl-a, and upwelling baseline normals"},
            "MPA_Boundary": {"type": "IO_Data", "desc": "Marine Protected Area no-take & seasonal sanctuary polygons"},
            "IMBL_Boundary": {"type": "IO_Data", "desc": "International Maritime Boundary Lines with 3.0 nm alert buffer"},
            "Operational_Geofence": {"type": "IO_Data", "desc": "Port channels, naval zones, and seasonal monsoon ban rules"},
            "Harbor_Locations": {"type": "IO_Data", "desc": "Indian fishing harbors, landing centers, and lighthouses"},
            "Thermal_Fronts": {"type": "Derived_Data", "desc": "Extracted horizontal SST gradient lines (||∇SST||)"},
            "Eddy_Cores": {"type": "Derived_Data", "desc": "Okubo-Weiss mesoscale cyclonic & anticyclonic eddy cores"},
            "Chlorophyll_Blooms": {"type": "Derived_Data", "desc": "High primary productivity polygons & species envelopes"},
            "Tidal_Bar_State": {"type": "Derived_Data", "desc": "Flood/ebb phase, high/low windows & bar-crossing risk"},
            "PFZ_Candidate_Zones": {"type": "Derived_Data", "desc": "Potential Fishing Zones synthesized from ocean co-occurrence"},
            "Marine_Hazard_Zones": {"type": "Derived_Data", "desc": "Vessel-class wave, cyclone, squall, and geofence exclusions"},
            "Productivity_Anomalies": {"type": "Derived_Data", "desc": "Multi-factor SST/Chl-a/upwelling anomaly diagnostics"},
            "Safe_Nav_Route": {"type": "Derived_Data", "desc": "A* multi-waypoint hazard-avoiding navigation corridor"},
            "Marine_Knowledge_Base": {"type": "IO_Data", "desc": "Curated corpus: regulations, MPAs, IMBL, sea-state rules, species & ocean science"},
            "Evidence_Passages": {"type": "Derived_Data", "desc": "Top-k cited passages from hybrid BM25 + TF-IDF vector retrieval"},
            "Advisory_Recommendation": {"type": "Target_Output", "desc": "Evidence-based advisory with route, alerts & citations"},
        }

        for node_id, attrs in io_entities.items():
            self.graph.add_node(node_id, **attrs)

        functional_operators = {
            "ThermalFrontExtraction": {
                "type": "Functional_Operator",
                "desc": "Calculates horizontal ||∇SST|| (°C/km) over spherical grid spacing",
                "inputs": ["SST_Raster"],
                "outputs": ["Thermal_Fronts"],
                "parameters": {"min_gradient_c_per_km": 0.15},
            },
            "EddyDetectionSSHA": {
                "type": "Functional_Operator",
                "desc": "Computes Okubo-Weiss W = s_n^2 + s_s^2 - omega^2 on SSHA/geostrophic velocity fields",
                "inputs": ["SSHA_Altimetry_Field"],
                "outputs": ["Eddy_Cores"],
                "parameters": {"w_std_factor": -0.2},
            },
            "ChlorophyllBloomDelineation": {
                "type": "Functional_Operator",
                "desc": "Thresholds Chl-a (0.2–2.5 mg/m³) & maps species habitat envelopes",
                "inputs": ["Chlorophyll_Raster", "SST_Raster", "Bathymetry_Vector"],
                "outputs": ["Chlorophyll_Blooms"],
                "parameters": {"min_chl_mg_m3": 0.2, "max_chl_mg_m3": 2.5},
            },
            "TidalBarAnalysis": {
                "type": "Functional_Operator",
                "desc": "Extracts high/low tide peaks, flood/ebb phase & opposing-swell bar risk",
                "inputs": ["Tide_Series", "Wave_Field"],
                "outputs": ["Tidal_Bar_State"],
                "parameters": {"ebb_swell_threshold_m": 1.5},
            },
            "PFZIntersectionAnalysis": {
                "type": "Functional_Operator",
                "desc": "Intersects thermal fronts, chlorophyll plumes, and shelf bathymetry",
                "inputs": ["Thermal_Fronts", "Chlorophyll_Blooms", "Bathymetry_Vector"],
                "outputs": ["PFZ_Candidate_Zones"],
                "parameters": {"max_shelf_depth_m": 200},
            },
            "MarineHazardBuffer": {
                "type": "Functional_Operator",
                "desc": "Enforces vessel-class Hs limits, IMD cyclone/squall rules, monsoon bans, MPAs & IMBLs",
                "inputs": ["Wind_Vector_Field", "Wave_Field", "Lightning_Squall_Field", "MPA_Boundary", "IMBL_Boundary", "Operational_Geofence"],
                "outputs": ["Marine_Hazard_Zones"],
                "parameters": {"imbl_buffer_nm": 3.0},
            },
            "SafeRouteOptimization": {
                "type": "Functional_Operator",
                "desc": "Runs A* cost-surface pathfinding from harbor avoiding hazards, shoals, MPAs & IMBLs",
                "inputs": ["Harbor_Locations", "PFZ_Candidate_Zones", "Marine_Hazard_Zones", "Bathymetry_Vector"],
                "outputs": ["Safe_Nav_Route"],
                "parameters": {"algorithm": "A*", "grid_resolution": 16},
            },
            "ProductivityDeclineAttribution": {
                "type": "Functional_Operator",
                "desc": "Compares current SST/Chl-a/upwelling against monthly baseline climatology",
                "inputs": ["SST_Raster", "Chlorophyll_Raster", "Climatology_Baseline"],
                "outputs": ["Productivity_Anomalies"],
                "parameters": {"anomaly_sst_c": 0.8},
            },
            "KnowledgeRetrieval": {
                "type": "Functional_Operator",
                "desc": "Hybrid RAG: BM25 + TF-IDF cosine vectors fused with Reciprocal Rank Fusion",
                "inputs": ["Marine_Knowledge_Base"],
                "outputs": ["Evidence_Passages"],
                "parameters": {"top_k": 4, "rrf_k": 60},
            },
            "PersonaSafetySynthesis": {
                "type": "Functional_Operator",
                "desc": "Applies hard rulebook safety checks & formats role/language-specific advisory",
                "inputs": ["Safe_Nav_Route", "Tidal_Bar_State", "Productivity_Anomalies", "Marine_Hazard_Zones", "Evidence_Passages"],
                "outputs": ["Advisory_Recommendation"],
                "parameters": {"advisory_only": True},
            },
        }

        for op_id, attrs in functional_operators.items():
            self.graph.add_node(op_id, **attrs)
            for inp in attrs["inputs"]:
                self.graph.add_edge(inp, op_id, relation="consumed_by")
            for out in attrs["outputs"]:
                self.graph.add_edge(op_id, out, relation="produces")

    def retrieve_subgraph_for_intent(self, intent_category: str = "general_advisory") -> Dict[str, Any]:
        """
        GeoGraphRAG 3-stage subgraph retrieval tailored to query intent:
          1. Dense extraction of ancestors for intent target(s)
          2. Prune operators unrelated to the requested intent
          3. Solution graph extension with topological execution order
        """
        intent_targets = {
            "pfz_search": ["PFZ_Candidate_Zones", "Safe_Nav_Route", "Marine_Hazard_Zones", "Eddy_Cores"],
            "safety_weather_tide": ["Marine_Hazard_Zones", "Tidal_Bar_State"],
            "route_optimization": ["Safe_Nav_Route", "Tidal_Bar_State"],
            "productivity_decline": ["Productivity_Anomalies", "Thermal_Fronts", "Chlorophyll_Blooms", "Eddy_Cores"],
            "geofence_check": ["Marine_Hazard_Zones", "Safe_Nav_Route"],
            "general_advisory": ["Advisory_Recommendation"],
            "knowledge_qa": ["Evidence_Passages", "Marine_Hazard_Zones"],
        }
        seeds = intent_targets.get(intent_category, ["Advisory_Recommendation"])

        selected_nodes = set()
        for s in seeds:
            if s in self.graph:
                selected_nodes |= nx.ancestors(self.graph, s) | {s}
        # Evidence retrieval and the persona/safety synthesis run on every query.
        selected_nodes |= {
            "Marine_Knowledge_Base", "KnowledgeRetrieval", "Evidence_Passages",
            "PersonaSafetySynthesis", "Advisory_Recommendation",
        }

        subgraph = self.graph.subgraph(selected_nodes)
        nodes = [
            {
                "id": n,
                "type": self.graph.nodes[n].get("type", "Unknown"),
                "desc": self.graph.nodes[n].get("desc", ""),
                "parameters": self.graph.nodes[n].get("parameters", {}),
            }
            for n in subgraph.nodes()
        ]
        edges = [
            {"from": u, "to": v, "relation": self.graph.edges[u, v].get("relation", "connects")}
            for u, v in subgraph.edges()
        ]
        operators = [
            n for n in nx.topological_sort(subgraph)
            if self.graph.nodes[n].get("type") == "Functional_Operator"
        ]

        return {
            "intent": intent_category,
            "nodes": nodes,
            "edges": edges,
            "execution_plan": operators,
        }

    def get_full_graph_serialized(self) -> Dict[str, Any]:
        nodes = [
            {
                "id": n,
                "label": n.replace("_", " "),
                "type": self.graph.nodes[n].get("type", "Unknown"),
                "desc": self.graph.nodes[n].get("desc", ""),
                "params": self.graph.nodes[n].get("parameters", {}),
            }
            for n in self.graph.nodes()
        ]
        edges = [
            {"source": u, "target": v, "relation": self.graph.edges[u, v].get("relation", "connects")}
            for u, v in self.graph.edges()
        ]
        return {"nodes": nodes, "links": edges}


marine_kg = MarineSGMKG()
