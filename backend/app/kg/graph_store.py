import networkx as nx
from typing import List, Dict, Any, Tuple, Optional

class MarineSGMKG:
    """
    Spatially-explicit Geospatial Modeling Knowledge Graph (S-GMKG)
    for the Marine Ecosystem domain, based on GeoGraphRAG (Liang et al., 2025).
    """

    def __init__(self):
        self.graph = nx.DiGraph()
        self._build_ontology()

    def _build_ontology(self):
        # 1. IO-Data Entities (Data layers, parameters, targets)
        io_entities = {
            "SST_Raster": {"type": "IO_Data", "desc": "Sea Surface Temperature raster from ISRO/INSAT-3D (°C)"},
            "Chlorophyll_Raster": {"type": "IO_Data", "desc": "Chlorophyll-a concentration from Oceansat OCM-3 (mg/m³)"},
            "Bathymetry_Vector": {"type": "IO_Data", "desc": "GEBCO ocean depth contours (20m, 50m, 100m, 200m isobaths)"},
            "Wind_Vector_Field": {"type": "IO_Data", "desc": "Zonal/Meridional wind speed and direction (knots)"},
            "Wave_Field": {"type": "IO_Data", "desc": "Significant wave height Hs (m) and wave period from INCOIS SWAN"},
            "MPA_Boundary": {"type": "IO_Data", "desc": "Marine Protected Area polygons (ecological no-take zones)"},
            "Harbor_Locations": {"type": "IO_Data", "desc": "Fishing harbors, landing centers, and coastal lighthouses"},
            "Thermal_Fronts": {"type": "Derived_Data", "desc": "Extracted SST spatial gradient boundary lines"},
            "Chlorophyll_Blooms": {"type": "Derived_Data", "desc": "High marine primary productivity polygon plumes"},
            "Ocean_Eddies": {"type": "Derived_Data", "desc": "Upwelling/Downwelling vortex cores detected via Okubo-Weiss parameter"},
            "PFZ_Candidate_Zones": {"type": "Derived_Data", "desc": "Potential Fishing Zones synthesized from oceanographic co-occurrence"},
            "Marine_Hazard_Zones": {"type": "Derived_Data", "desc": "High wave (>2.5m) and gale wind exclusion polygons"},
            "Safe_Nav_Corridors": {"type": "Derived_Data", "desc": "Safe navigation routing channels avoiding hazards"},
            "Advisory_Recommendation": {"type": "Target_Output", "desc": "Final evidence-based advisory with coordinates & safety guidelines"}
        }

        for node_id, attrs in io_entities.items():
            self.graph.add_node(node_id, **attrs)

        # 2. Functional Step Entities (Geospatial & Oceanographic Processing Operators)
        functional_operators = {
            "ThermalFrontExtraction": {
                "type": "Functional_Operator",
                "desc": "Calculates ||∇SST|| and flags sharp thermal discontinuities (>0.5°C/km)",
                "inputs": ["SST_Raster"],
                "outputs": ["Thermal_Fronts"],
                "parameters": {"min_gradient_c_per_km": 0.5}
            },
            "ChlorophyllBloomDelineation": {
                "type": "Functional_Operator",
                "desc": "Thresholds ocean color chlorophyll-a concentration (0.2 to 2.0 mg/m³)",
                "inputs": ["Chlorophyll_Raster"],
                "outputs": ["Chlorophyll_Blooms"],
                "parameters": {"min_chl_mg_m3": 0.2, "max_chl_mg_m3": 2.0}
            },
            "OkuboWeissEddyDetection": {
                "type": "Functional_Operator",
                "desc": "Calculates W = sn² + ss² - ω² for mesoscale eddy upwelling centers",
                "inputs": ["SST_Raster", "Wave_Field"],
                "outputs": ["Ocean_Eddies"],
                "parameters": {"w_threshold": -0.2}
            },
            "PFZIntersectionAnalysis": {
                "type": "Functional_Operator",
                "desc": "Spatially intersects thermal fronts, chlorophyll plumes, and continental shelf bathymetry",
                "inputs": ["Thermal_Fronts", "Chlorophyll_Blooms", "Bathymetry_Vector"],
                "outputs": ["PFZ_Candidate_Zones"],
                "parameters": {"max_shelf_depth_m": 200, "buffer_dist_km": 5.0}
            },
            "MarineHazardBuffer": {
                "type": "Functional_Operator",
                "desc": "Computes safety exclusion buffers around rough seas and gale force winds",
                "inputs": ["Wind_Vector_Field", "Wave_Field"],
                "outputs": ["Marine_Hazard_Zones"],
                "parameters": {"max_wave_height_m": 2.5, "max_wind_knots": 25.0}
            },
            "SafetyConstraintFilter": {
                "type": "Functional_Operator",
                "desc": "Excludes MPAs and Marine Hazard Zones from PFZ candidates and computes distance from harbors",
                "inputs": ["PFZ_Candidate_Zones", "Marine_Hazard_Zones", "MPA_Boundary", "Harbor_Locations"],
                "outputs": ["Safe_Nav_Corridors", "Advisory_Recommendation"],
                "parameters": {"safe_distance_buffer_nm": 3.0}
            }
        }

        for op_id, attrs in functional_operators.items():
            self.graph.add_node(op_id, **attrs)
            # Add input edges (IO -> Operator)
            for inp in attrs["inputs"]:
                self.graph.add_edge(inp, op_id, relation="consumed_by")
            # Add output edges (Operator -> IO)
            for out in attrs["outputs"]:
                self.graph.add_edge(op_id, out, relation="produces")

    def retrieve_subgraph_for_demand(self, target_output: str = "Advisory_Recommendation") -> Dict[str, Any]:
        """
        Executes GeoGraphRAG 3-stage subgraph retrieval:
        1. Dense graph extraction: Finds all paths from available inputs to target
        2. Subgraph self-generation: Prunes unreachable / redundant paths
        3. Solution graph extension: Injects parameters & structural execution order
        """
        if target_output not in self.graph:
            target_output = "Advisory_Recommendation"

        # Reverse traversal to find all ancestor dependencies
        ancestors = nx.ancestors(self.graph, target_output) | {target_output}
        subgraph = self.graph.subgraph(ancestors)

        nodes = []
        for n in subgraph.nodes():
            nodes.append({
                "id": n,
                "type": self.graph.nodes[n].get("type", "Unknown"),
                "desc": self.graph.nodes[n].get("desc", ""),
                "parameters": self.graph.nodes[n].get("parameters", {})
            })

        edges = []
        for u, v in subgraph.edges():
            edges.append({
                "from": u,
                "to": v,
                "relation": self.graph.edges[u, v].get("relation", "connects")
            })

        # Generate topological execution order of functional operators
        functional_operators = [
            n for n in nx.topological_sort(subgraph)
            if self.graph.nodes[n].get("type") == "Functional_Operator"
        ]

        return {
            "target": target_output,
            "nodes": nodes,
            "edges": edges,
            "execution_plan": functional_operators
        }

    def get_full_graph_serialized(self) -> Dict[str, Any]:
        """Returns the full knowledge graph for frontend visualization."""
        nodes = []
        for n in self.graph.nodes():
            nodes.append({
                "id": n,
                "label": n.replace("_", " "),
                "type": self.graph.nodes[n].get("type", "Unknown"),
                "desc": self.graph.nodes[n].get("desc", ""),
                "params": self.graph.nodes[n].get("parameters", {})
            })
        edges = []
        for u, v in self.graph.edges():
            edges.append({
                "source": u,
                "target": v,
                "relation": self.graph.edges[u, v].get("relation", "connects")
            })
        return {"nodes": nodes, "links": edges}

# Singleton instance
marine_kg = MarineSGMKG()
