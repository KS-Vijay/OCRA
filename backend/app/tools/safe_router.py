import heapq
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from shapely.geometry import LineString, Point

from app.providers.static_ground_truth import calculate_compass_bearing, calculate_distance_km


def compute_safe_route(
    harbor: Dict[str, Any],
    target_pfz: Optional[Dict[str, Any]],
    lons: List[float],
    lats: List[float],
    wave_grid: np.ndarray,
    hazards_info: Dict[str, Any],
    grid_size: int = 16,
) -> Dict[str, Any]:
    """
    A* Grid Safe Route Optimizer:
    Constructs a navigable 16x16 coastal sea grid covering harbor -> target PFZ,
    blocks No-Go sea states, MPAs, IMBL buffers, and operational exclusions,
    penalizes CAUTION cells, and returns a zero-encroachment multi-waypoint route.
    """
    start_coord = harbor["coords"]
    if not target_pfz or target_pfz["safety_status"] in ("DANGEROUS", "RESTRICTED"):
        return {
            "route_available": False,
            "reason": "No safe/caution PFZ target available under current vessel-class safety or geofence rules. Remain in harbor.",
            "waypoints": [],
            "total_distance_km": 0.0,
            "initial_bearing": "N/A",
            "zero_encroachment_verified": True,
        }

    goal_coord = target_pfz["center_point"]
    all_lons = [start_coord[0], goal_coord[0], min(lons), max(lons)]
    all_lats = [start_coord[1], goal_coord[1], min(lats), max(lats)]
    min_lon, max_lon = min(all_lons) - 0.08, max(all_lons) + 0.08
    min_lat, max_lat = min(all_lats) - 0.08, max(all_lats) + 0.08

    grid_lons = np.linspace(min_lon, max_lon, grid_size)
    grid_lats = np.linspace(min_lat, max_lat, grid_size)

    def _nearest_cell(coord: List[float]) -> Tuple[int, int]:
        c = int(np.argmin(np.abs(grid_lons - coord[0])))
        r = int(np.argmin(np.abs(grid_lats - coord[1])))
        return (r, c)

    start_rc = _nearest_cell(start_coord)
    goal_rc = _nearest_cell(goal_coord)

    blocked_polys = (
        [p for _, p in hazards_info.get("nogo_polygons", [])]
        + [p for _, p in hazards_info.get("mpa_polygons", [])]
        + [p for _, p in hazards_info.get("imbl_polygons", [])]
        + [p for _, p in hazards_info.get("operational_polygons", [])]
    )
    caution_polys = [p for _, p in hazards_info.get("caution_polygons", [])]

    cost_grid = np.ones((grid_size, grid_size), dtype=float)
    for r in range(grid_size):
        for c in range(grid_size):
            if (r, c) == start_rc:
                continue
            pt = Point(float(grid_lons[c]), float(grid_lats[r]))
            if any(poly.contains(pt) for poly in blocked_polys):
                cost_grid[r, c] = np.inf
            elif any(poly.contains(pt) for poly in caution_polys):
                cost_grid[r, c] = 3.5

    # Ensure start & goal cells remain reachable in the discrete grid
    cost_grid[start_rc] = 1.0
    if np.isinf(cost_grid[goal_rc]):
        cost_grid[goal_rc] = 3.5

    path_cells = _astar(
        cost_grid,
        grid_lons,
        grid_lats,
        start_rc,
        goal_rc,
        blocked_polys,
        exact_start=start_coord,
        exact_goal=goal_coord,
    )
    if not path_cells:
        return {
            "route_available": False,
            "reason": "All sea corridors to target PFZ are blocked by hazards, MPAs, or IMBL buffers.",
            "waypoints": [],
            "total_distance_km": 0.0,
            "initial_bearing": "N/A",
            "zero_encroachment_verified": True,
        }

    # Build exact coordinates matching A*-verified segments (avoid rounding-induced crossings)
    if len(path_cells) == 1:
        raw_coords = [start_coord, goal_coord]
    else:
        raw_coords = (
            [start_coord]
            + [[round(float(grid_lons[c]), 4), round(float(grid_lats[r]), 4)] for r, c in path_cells[1:-1]]
            + [goal_coord]
        )
    waypoints = _simplify_waypoints(raw_coords, blocked_polys)

    total_dist = sum(calculate_distance_km(waypoints[i], waypoints[i + 1]) for i in range(len(waypoints) - 1))
    first_bearing = calculate_compass_bearing(waypoints[0], waypoints[1]) if len(waypoints) > 1 else "N/A"

    # SNVR verification: check entire LineString against blocked polygons
    route_line = LineString(waypoints)
    encroached = any(route_line.intersects(poly) for poly in blocked_polys)
    if encroached and len(raw_coords) >= 2 and not any(LineString(raw_coords).intersects(poly) for poly in blocked_polys):
        waypoints = raw_coords
        total_dist = sum(calculate_distance_km(waypoints[i], waypoints[i + 1]) for i in range(len(waypoints) - 1))
        first_bearing = calculate_compass_bearing(waypoints[0], waypoints[1]) if len(waypoints) > 1 else "N/A"
        encroached = False

    if encroached:
        return {
            "route_available": False,
            "reason": "Direct sea approach intersects an active hazard, MPA, shipping channel, or IMBL buffer. Remain clear.",
            "waypoints": [],
            "total_distance_km": 0.0,
            "initial_bearing": "N/A",
            "zero_encroachment_verified": True,
        }

    return {
        "route_available": True,
        "target_pfz_id": target_pfz["id"],
        "target_pfz_name": target_pfz["name"],
        "waypoints": waypoints,
        "waypoint_count": len(waypoints),
        "total_distance_km": round(total_dist, 1),
        "initial_bearing": first_bearing,
        "landmark_reference": harbor["landmark"],
        "zero_encroachment_verified": not encroached,
        "reason": (
            f"Optimized {len(waypoints)}-waypoint route ({total_dist:.1f} km, initial bearing {first_bearing} "
            f"from {harbor['landmark']}) avoiding No-Go seas, MPAs, and IMBL buffers."
        ),
    }


def _astar(
    cost_grid: np.ndarray,
    grid_lons: np.ndarray,
    grid_lats: np.ndarray,
    start: Tuple[int, int],
    goal: Tuple[int, int],
    blocked_polys: List[Any],
    exact_start: Optional[List[float]] = None,
    exact_goal: Optional[List[float]] = None,
) -> List[Tuple[int, int]]:
    rows, cols = cost_grid.shape
    open_heap: List[Tuple[float, Tuple[int, int]]] = [(0.0, start)]
    came_from: Dict[Tuple[int, int], Tuple[int, int]] = {}
    g_score: Dict[Tuple[int, int], float] = {start: 0.0}
    neighbors = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]

    def _cell_coord(cell: Tuple[int, int]) -> List[float]:
        if cell == start and exact_start is not None:
            return exact_start
        if cell == goal and exact_goal is not None:
            return exact_goal
        return [round(float(grid_lons[cell[1]]), 4), round(float(grid_lats[cell[0]]), 4)]

    while open_heap:
        _, current = heapq.heappop(open_heap)
        if current == goal:
            path = [current]
            while current in came_from:
                current = came_from[current]
                path.append(current)
            path.reverse()
            return path

        cr, cc = current
        curr_coord = _cell_coord(current)

        for dr, dc in neighbors:
            nr, nc = cr + dr, cc + dc
            if not (0 <= nr < rows and 0 <= nc < cols):
                continue
            cell_penalty = cost_grid[nr, nc]
            if np.isinf(cell_penalty):
                continue
            nxt = (nr, nc)
            nxt_coord = _cell_coord(nxt)
            seg = LineString([curr_coord, nxt_coord])
            if any(seg.intersects(poly) for poly in blocked_polys):
                continue
            step_km = calculate_distance_km(curr_coord, nxt_coord)
            tentative_g = g_score[current] + step_km * cell_penalty
            if tentative_g < g_score.get(nxt, float("inf")):
                came_from[nxt] = current
                g_score[nxt] = tentative_g
                h = calculate_distance_km(nxt_coord, _cell_coord(goal))
                heapq.heappush(open_heap, (tentative_g + h, nxt))

    return []


def _simplify_waypoints(coords: List[List[float]], blocked_polys: List[Any]) -> List[List[float]]:
    if len(coords) <= 3:
        return coords
    simplified = [coords[0]]
    for i in range(1, len(coords) - 1):
        # Keep waypoint if direction changes or shortcut intersects a blocked polygon
        shortcut = LineString([simplified[-1], coords[i + 1]])
        if any(shortcut.intersects(poly) for poly in blocked_polys):
            simplified.append(coords[i])
            continue
        dx1 = coords[i][0] - simplified[-1][0]
        dy1 = coords[i][1] - simplified[-1][1]
        dx2 = coords[i + 1][0] - coords[i][0]
        dy2 = coords[i + 1][1] - coords[i][1]
        if abs(dx1 * dy2 - dy1 * dx2) > 1e-4:
            simplified.append(coords[i])
    simplified.append(coords[-1])
    return simplified
