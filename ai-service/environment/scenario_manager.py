"""
scenario_manager.py
===================
Real-world SUMO traffic scenario manager for SmartFlow AI.

Implements 6 real-world scenarios using actual SUMO/TraCI mechanics:
  1. normal             – Standard speeds, full lane capacity, normal demand.
  2. accident           – Blocks/restricts a lane via TraCI (setDisallowed + speed cap),
                          creating merges & congestion without requiring physical crashes.
  3. heavy_rain         – Reduces road speeds, increases following headway (tau),
                          and lowers deceleration to reflect wet-road braking.
  4. waterlogging       – Restricts speed and capacity on a flooded road/lane with
                          partial or complete lane closure and optional rerouting.
                          (Note: represents waterlogging via accessibility/speed/capacity,
                          not fluid physics.)
  5. peak_hour          – Generates asymmetric directional peak-hour vehicle demand.
  6. road_construction  – Closes a work-zone lane, slows the adjacent lane, and
                          diverts/merges traffic until reopened.

All scenarios support dynamic activation and restoration during a live simulation,
returning real state/capacity information for metrics, database persistence, and UI display.
"""

import logging
import os
import random
import tempfile
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)

VALID_SCENARIOS = {
    "normal",
    "accident",
    "heavy_rain",
    "waterlogging",
    "peak_hour",
    "road_construction",
}

VALID_SEVERITIES = {"low", "medium", "high"}

SCENARIO_METADATA: list[dict[str, Any]] = [
    {
        "scenario_type": "normal",
        "name": "Normal Traffic",
        "description": "Standard traffic conditions with regular vehicle speeds and all lanes open.",
        "traffic_condition": "Regular flow, clear weather, full capacity",
        "expected_impact": "Baseline waiting times, smooth movement across all four directions.",
        "supports_incident": False,
        "supports_target_lane": False,
        "default_target": None,
        "default_severity": "medium",
    },
    {
        "scenario_type": "accident",
        "name": "Accident Situation",
        "description": "Blocks a selected lane to simulate a stalled vehicle or minor crash without requiring physical collisions.",
        "traffic_condition": "Lane blocked, reduced road capacity",
        "expected_impact": "Congestion builds behind the blocked lane; vehicles merge into the open lane.",
        "supports_incident": True,
        "supports_target_lane": True,
        "default_target": "north_in_0",
        "default_severity": "high",
    },
    {
        "scenario_type": "heavy_rain",
        "name": "Heavy Rain",
        "description": "Simulates wet roads and poor visibility by reducing vehicle speeds and increasing safe following distance.",
        "traffic_condition": "Slippery roads, slower speeds, larger gaps",
        "expected_impact": "Longer travel times and growing queues during green phases.",
        "supports_incident": True,
        "supports_target_lane": False,
        "default_target": "all_roads",
        "default_severity": "medium",
    },
    {
        "scenario_type": "waterlogging",
        "name": "Waterlogging / Flooding",
        "description": "Simulates a flooded road using speed limits and lane closure restrictions (not water physics).",
        "traffic_condition": "Flooded surface, restricted access & low speed",
        "expected_impact": "Sharp slowdown and heavy queueing on the affected approach.",
        "supports_incident": True,
        "supports_target_lane": True,
        "default_target": "west_in_0",
        "default_severity": "high",
    },
    {
        "scenario_type": "peak_hour",
        "name": "Peak-Hour Traffic",
        "description": "Generates heavy, uneven rush-hour vehicle arrivals from different directions.",
        "traffic_condition": "High asymmetric demand across approaches",
        "expected_impact": "Longer queues on busy corridors; tests adaptive signal timing.",
        "supports_incident": False,
        "supports_target_lane": False,
        "default_target": "north_south_corridor",
        "default_severity": "high",
    },
    {
        "scenario_type": "road_construction",
        "name": "Road Construction / Lane Closure",
        "description": "Closes a lane for maintenance work and lowers speed in the adjacent lane until reopened.",
        "traffic_condition": "Work zone active, lane closed, reduced speed",
        "expected_impact": "Bottleneck and slower throughput until construction is completed.",
        "supports_incident": True,
        "supports_target_lane": True,
        "default_target": "east_in_0",
        "default_severity": "medium",
    },
]

# Standard vehicles defined in simulation/routes/vehicle_types.typ.xml
RESTRICTED_VCLASSES = ["passenger", "bus"]

# Human-readable lane/edge labels
TARGET_LABELS = {
    "north_in_0": "North – Right Lane",
    "north_in_1": "North – Left Lane",
    "north_in": "North Approach (both lanes)",
    "south_in_0": "South – Right Lane",
    "south_in_1": "South – Left Lane",
    "south_in": "South Approach (both lanes)",
    "east_in_0": "East – Right Lane",
    "east_in_1": "East – Left Lane",
    "east_in": "East Approach (both lanes)",
    "west_in_0": "West – Right Lane",
    "west_in_1": "West – Left Lane",
    "west_in": "West Approach (both lanes)",
    "all_roads": "All Approaches",
    "north_south_corridor": "North–South Rush Corridor",
}

DEFAULT_MAX_SPEED = 13.89  # m/s (50 km/h)
DEFAULT_TAU = 1.0          # s safe headway
DEFAULT_DECEL = 4.5        # m/s^2


def format_target_label(target: Optional[str]) -> str:
    if not target:
        return "None"
    return TARGET_LABELS.get(target, target)


def get_scenario_meta(scenario_type: str) -> dict[str, Any]:
    for item in SCENARIO_METADATA:
        if item["scenario_type"] == scenario_type:
            return item
    return SCENARIO_METADATA[0]


@dataclass
class ScenarioConfig:
    scenario_type: str = "normal"
    affected_target: Optional[str] = None
    severity: str = "medium"          # low | medium | high
    incident_start_s: int = 10        # simulation second to auto-activate
    incident_duration_s: int = 0      # 0 = stay active until manually cleared or run ends
    partial_closure: bool = True      # False = severe speed restriction across full approach edge

    def normalized(self) -> "ScenarioConfig":
        st = (self.scenario_type or "normal").lower().strip()
        if st not in VALID_SCENARIOS:
            st = "normal"
        sev = (self.severity or "medium").lower().strip()
        if sev not in VALID_SEVERITIES:
            sev = "medium"
        meta = get_scenario_meta(st)
        target = self.affected_target or meta.get("default_target")
        return ScenarioConfig(
            scenario_type=st,
            affected_target=target,
            severity=sev,
            incident_start_s=max(0, int(self.incident_start_s or 0)),
            incident_duration_s=max(0, int(self.incident_duration_s or 0)),
            partial_closure=bool(self.partial_closure),
        )


def generate_peak_hour_route_file(
    demand: str = "medium",
    severity: str = "high",
    seed: int = 42,
    duration_s: int = 3600,
) -> str:
    """
    Generate a temporary SUMO route XML file with asymmetric peak-hour traffic volumes.
    North-South acts as the heavy commuter corridor; East-West has moderate cross-traffic.
    Returns the path to the generated file (caller deletes on close).
    """
    base_scale = {"low": 0.75, "medium": 1.0, "high": 1.25}.get(demand, 1.0)
    sev_scale = {"low": 0.85, "medium": 1.0, "high": 1.25}.get(severity, 1.0)
    factor = base_scale * sev_scale

    # Asymmetric directional volumes (veh/hr)
    dir_vph = {
        "north": max(150, int(720 * factor)),
        "south": max(150, int(620 * factor)),
        "east":  max(100, int(300 * factor)),
        "west":  max(100, int(260 * factor)),
    }

    routes = [
        ("north_to_south", "north_in", "south_out"),
        ("north_to_east",  "north_in", "east_out"),
        ("north_to_west",  "north_in", "west_out"),
        ("south_to_north", "south_in", "north_out"),
        ("south_to_east",  "south_in", "east_out"),
        ("south_to_west",  "south_in", "west_out"),
        ("east_to_west",   "east_in",  "west_out"),
        ("east_to_north",  "east_in",  "north_out"),
        ("east_to_south",  "east_in",  "south_out"),
        ("west_to_east",   "west_in",  "east_out"),
        ("west_to_north",  "west_in",  "north_out"),
        ("west_to_south",  "west_in",  "south_out"),
    ]
    turn_weights = [0.55, 0.225, 0.225]

    rng = random.Random(seed)
    vehicles = []
    vid = 0

    for direction, vph in dir_vph.items():
        edge = f"{direction}_in"
        dir_routes = [r for r in routes if r[1] == edge]
        period = 3600.0 / vph
        t = rng.expovariate(1.0 / period)
        max_t = max(duration_s, 600)
        while t < max_t:
            r = rng.choices(dir_routes, weights=turn_weights, k=1)[0]
            vehicles.append((round(t, 2), f"pk_{vid}", r[0]))
            vid += 1
            t += rng.expovariate(1.0 / period)

    vehicles.sort(key=lambda item: item[0])

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<!-- Peak-hour asymmetric routes: {dir_vph} veh/hr -->',
        '<routes>',
    ]
    for rid, src, dst in routes:
        lines.append(f'    <route id="{rid}" edges="{src} {dst}"/>')
    for dep, v_id, rid in vehicles:
        lines.append(
            f'    <vehicle id="{v_id}" type="standard_car" route="{rid}" '
            f'depart="{dep}" departLane="best" departSpeed="random"/>'
        )
    lines.append('</routes>')

    fd, path = tempfile.mkstemp(prefix="smartflow_peak_", suffix=".rou.xml")
    os.close(fd)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    logger.info(
        "Generated peak-hour route file (%d vehicles, dir_vph=%s): %s",
        len(vehicles), dir_vph, path,
    )
    return path


class ScenarioManager:
    """Applies, monitors, and restores SUMO/TraCI real-world traffic scenarios."""

    def __init__(self, config: Optional[ScenarioConfig] = None):
        self.config = (config or ScenarioConfig()).normalized()
        self.incident_active = False
        self.incident_ever_activated = False
        self.incident_cleared_at: Optional[float] = None
        self.incident_started_at: Optional[float] = None
        self.incident_status = "inactive"   # inactive | scheduled | active | cleared

        # Originals captured before mutating SUMO state so restoration is exact
        self._orig_lane_speeds: dict[str, float] = {}
        self._orig_lane_disallowed: dict[str, list[str]] = {}
        self._applied_lanes: list[str] = []
        self._obstacle_ids: list[str] = []
        self._affected_edge_id: Optional[str] = None
        self._available_capacity_ratio: float = 1.0
        self._styled_vehicles: set[str] = set()
        self._status_message: str = self._default_status_message()
        self._events: list[dict[str, Any]] = []

        # Rain parameters (stored so newly departed vehicles also inherit them)
        self._rain_tau: Optional[float] = None
        self._rain_decel: Optional[float] = None

    def _default_status_message(self) -> str:
        st = self.config.scenario_type
        if st == "normal":
            return "Normal traffic."
        if st == "peak_hour":
            return "Peak-hour traffic active."
        target_lbl = format_target_label(self.config.affected_target)
        if st == "accident":
            return f"Accident scheduled on {target_lbl}."
        if st == "heavy_rain":
            return "Heavy rain scheduled."
        if st == "waterlogging":
            return f"Waterlogging scheduled on {target_lbl}."
        if st == "road_construction":
            return f"Road construction scheduled on {target_lbl}."
        return "Normal traffic."

    def reset(self, conn, approach_edges: dict[str, str]):
        """Capture baseline SUMO lane speeds and disallowed lists on simulation start."""
        self.incident_active = False
        self.incident_ever_activated = False
        self.incident_cleared_at = None
        self.incident_started_at = None
        self._orig_lane_speeds = {}
        self._orig_lane_disallowed = {}
        self._applied_lanes = []
        self._obstacle_ids = []
        self._affected_edge_id = None
        self._available_capacity_ratio = 1.0
        self._styled_vehicles = set()
        self._events = []
        self._rain_tau = None
        self._rain_decel = None

        # Snapshot all known approach lanes (+ outbound lanes for weather speed caps)
        try:
            all_edges = [e for e in conn.edge.getIDList() if not e.startswith(":")]
            for edge_id in all_edges:
                try:
                    n_lanes = int(conn.edge.getLaneNumber(edge_id))
                    for li in range(n_lanes):
                        lid = f"{edge_id}_{li}"
                        self._orig_lane_speeds[lid] = float(conn.lane.getMaxSpeed(lid))
                        self._orig_lane_disallowed[lid] = list(conn.lane.getDisallowed(lid))
                except Exception:
                    continue
        except Exception as e:
            logger.warning("Could not snapshot baseline lane properties: %s", e)

        st = self.config.scenario_type
        if st == "normal":
            self.incident_status = "inactive"
            self._status_message = "Normal traffic."
        elif st == "peak_hour":
            self.incident_status = "active"
            self.incident_active = True
            self.incident_ever_activated = True
            self.incident_started_at = 0.0
            self._status_message = "Peak-hour traffic active."
        else:
            self.incident_status = "scheduled"
            self._status_message = self._default_status_message()
            if self.config.incident_start_s == 0:
                self.activate_incident(conn, sim_time=0.0)

    def on_step(self, conn, sim_time: float):
        """Evaluate scheduled activation/clearance and apply rain headway to new vehicles."""
        st = self.config.scenario_type

        if st in ("accident", "heavy_rain", "waterlogging", "road_construction"):
            if (
                self.incident_status == "scheduled"
                and not self.incident_ever_activated
                and sim_time >= self.config.incident_start_s
            ):
                self.activate_incident(conn, sim_time=sim_time)

            if (
                self.incident_active
                and self.config.incident_duration_s > 0
                and self.incident_started_at is not None
                and sim_time >= self.incident_started_at + self.config.incident_duration_s
            ):
                self.clear_incident(conn, sim_time=sim_time)

        # Keep applying rain headway/decel to newly inserted vehicles while rain is active
        if self.incident_active and st == "heavy_rain" and self._rain_tau is not None:
            try:
                for vid in conn.simulation.getDepartedIDList():
                    self._apply_rain_to_vehicle(conn, vid)
            except Exception:
                pass

    def _apply_rain_to_vehicle(self, conn, vid: str):
        try:
            conn.vehicle.setTau(vid, float(self._rain_tau))
            conn.vehicle.setDecel(vid, float(self._rain_decel))
            self._styled_vehicles.add(vid)
        except Exception:
            pass

    def _resolve_target_lanes(self, conn, target: Optional[str]) -> tuple[Optional[str], list[str]]:
        """Resolve a user-selected target (lane ID or edge ID) against actual SUMO network."""
        if not target:
            return None, []
        try:
            all_lanes = set(conn.lane.getIDList())
            all_edges = set(conn.edge.getIDList())
        except Exception:
            return None, []

        if target in all_lanes:
            try:
                edge_id = conn.lane.getEdgeID(target)
            except Exception:
                edge_id = target.rsplit("_", 1)[0]
            return edge_id, [target]

        if target in all_edges:
            lanes = []
            try:
                n_lanes = int(conn.edge.getLaneNumber(target))
                lanes = [f"{target}_{i}" for i in range(n_lanes) if f"{target}_{i}" in all_lanes]
            except Exception:
                pass
            return target, lanes

        return None, []

    def _place_lane_obstacle(self, conn, edge_id: str, lane_id: str, obs_id: str, color: tuple[int, int, int, int]):
        """
        Place a stationary stalled/barrier vehicle upstream of the stop line so the lane is
        genuinely blocked without invalidating turn-only lane connections (no route errors).
        Vehicles merge into the open adjacent lane to bypass the blockage and can re-enter
        downstream before the junction to make required turns.
        """
        try:
            lane_idx = int(lane_id.rsplit("_", 1)[1])
            lane_len = float(conn.lane.getLength(lane_id))
            # Position ~130m upstream of stop line (plenty of room to merge back for turns)
            pos = max(40.0, lane_len - 130.0)
            route_id = f"__obs_route_{obs_id}"
            existing_routes = set(conn.route.getIDList())
            if route_id not in existing_routes:
                conn.route.add(route_id, [edge_id])
            conn.vehicle.add(
                vehID=obs_id,
                routeID=route_id,
                typeID="standard_car",
                depart="now",
                departLane=str(lane_idx),
                departPos=str(round(pos, 1)),
                departSpeed="0",
            )
            conn.vehicle.setColor(obs_id, color)
            conn.vehicle.setSpeed(obs_id, 0.0)
            try:
                # Hold indefinitely until clear_incident() removes the obstacle
                conn.vehicle.setStop(obs_id, edge_id, pos=round(pos + 0.5, 1), laneIndex=lane_idx, duration=7200.0)
            except Exception:
                pass
            self._obstacle_ids.append(obs_id)
            return True
        except Exception as e:
            logger.warning("Could not place obstacle '%s' on %s: %s", obs_id, lane_id, e)
            return False

    def _remove_obstacles(self, conn):
        """Remove any placed accident/construction obstacle vehicles without skip-stop warnings."""
        for obs_id in list(self._obstacle_ids):
            try:
                if obs_id in conn.vehicle.getIDList():
                    try:
                        # Clear scheduled stop first (duration=0) or use REMOVE_ARRIVED (3)
                        conn.vehicle.remove(obs_id, reason=3)
                    except TypeError:
                        conn.vehicle.remove(obs_id)
            except Exception as e:
                logger.debug("Could not remove obstacle '%s': %s", obs_id, e)
        self._obstacle_ids = []

    def activate_incident(self, conn, sim_time: float = 0.0) -> dict[str, Any]:
        """Activate the configured scenario incident using real TraCI commands."""
        st = self.config.scenario_type
        sev = self.config.severity
        target = self.config.affected_target
        target_lbl = format_target_label(target)

        if st == "normal" or st == "peak_hour":
            return self.get_status()

        if self.incident_active:
            return self.get_status()

        try:
            if st == "accident":
                edge_id, lanes = self._resolve_target_lanes(conn, target)
                if not lanes:
                    edge_id, lanes = self._resolve_target_lanes(conn, "north_in_0")
                self._affected_edge_id = edge_id
                self._applied_lanes = []

                lane_id = lanes[0]
                if sev == "low":
                    # Minor shoulder fender-bender: slow affected lane, keep passing open
                    conn.lane.setMaxSpeed(lane_id, 4.5)
                    self._available_capacity_ratio = 0.75
                else:
                    # Physical stationary stalled vehicle blocking the lane + merge slowdown
                    obs_id = f"__accident_{edge_id}_{int(sim_time)}"
                    if edge_id:
                        self._place_lane_obstacle(conn, edge_id, lane_id, obs_id, (220, 38, 38, 255))
                    conn.lane.setMaxSpeed(lane_id, 4.5 if sev == "medium" else 3.0)
                    self._available_capacity_ratio = 0.55 if sev == "medium" else 0.45
                    if edge_id:
                        adj_lanes = [l for l in self._orig_lane_speeds if l.startswith(f"{edge_id}_") and l != lane_id]
                        for adj in adj_lanes:
                            conn.lane.setMaxSpeed(adj, 8.0 if sev == "medium" else 6.0)
                            self._applied_lanes.append(adj)

                self._applied_lanes.append(lane_id)
                self._status_message = f"Accident detected on {target_lbl}."

            elif st == "heavy_rain":
                speed_map = {"low": 10.4, "medium": 7.6, "high": 5.5}
                tau_map = {"low": 1.5, "medium": 2.0, "high": 2.6}
                decel_map = {"low": 3.8, "medium": 3.1, "high": 2.5}
                cap_map = {"low": 0.85, "medium": 0.70, "high": 0.55}

                rain_speed = speed_map[sev]
                self._rain_tau = tau_map[sev]
                self._rain_decel = decel_map[sev]
                self._available_capacity_ratio = cap_map[sev]
                self._affected_edge_id = "all_roads"
                self._applied_lanes = []

                for lid in self._orig_lane_speeds:
                    conn.lane.setMaxSpeed(lid, min(rain_speed, self._orig_lane_speeds[lid]))
                    self._applied_lanes.append(lid)

                for vid in conn.vehicle.getIDList():
                    self._apply_rain_to_vehicle(conn, vid)

                self._status_message = f"Heavy rain active ({sev} intensity)."

            elif st == "waterlogging":
                edge_id, lanes = self._resolve_target_lanes(conn, target)
                if not lanes:
                    edge_id, lanes = self._resolve_target_lanes(conn, "west_in_0")
                self._affected_edge_id = edge_id
                self._applied_lanes = []

                edge_lanes = [l for l in self._orig_lane_speeds if edge_id and l.startswith(f"{edge_id}_")]
                if not self.config.partial_closure or len(lanes) > 1:
                    # Full road flooded: severe crawl speed across all lanes (no broken turn links)
                    crawl_speed = {"low": 5.5, "medium": 3.5, "high": 2.0}[sev]
                    for lid in edge_lanes:
                        conn.lane.setMaxSpeed(lid, crawl_speed)
                        self._applied_lanes.append(lid)
                    self._available_capacity_ratio = {"low": 0.5, "medium": 0.35, "high": 0.2}[sev]
                else:
                    # Partial lane closure: place barrier/flood restriction on selected lane + slow adjacent
                    closed_lane = lanes[0]
                    if sev in ("medium", "high") and edge_id:
                        obs_id = f"__flood_{edge_id}_{int(sim_time)}"
                        self._place_lane_obstacle(conn, edge_id, closed_lane, obs_id, (14, 165, 233, 255))
                    conn.lane.setMaxSpeed(closed_lane, {"low": 5.0, "medium": 3.0, "high": 2.0}[sev])
                    self._applied_lanes.append(closed_lane)
                    for adj in edge_lanes:
                        if adj != closed_lane:
                            conn.lane.setMaxSpeed(adj, {"low": 8.0, "medium": 5.5, "high": 3.5}[sev])
                            self._applied_lanes.append(adj)
                    self._available_capacity_ratio = {"low": 0.65, "medium": 0.45, "high": 0.35}[sev]

                # Ask approaching vehicles to reroute if an alternate valid route exists
                if edge_id:
                    for vid in conn.vehicle.getIDList():
                        if vid.startswith("__"):
                            continue
                        try:
                            if edge_id in conn.vehicle.getRoute(vid):
                                conn.vehicle.rerouteTraveltime(vid)
                        except Exception:
                            pass

                self._status_message = f"Waterlogging detected on {target_lbl}."

            elif st == "road_construction":
                edge_id, lanes = self._resolve_target_lanes(conn, target)
                if not lanes:
                    edge_id, lanes = self._resolve_target_lanes(conn, "east_in_0")
                self._affected_edge_id = edge_id
                self._applied_lanes = []

                lane_id = lanes[0]
                if edge_id:
                    obs_id = f"__workzone_{edge_id}_{int(sim_time)}"
                    self._place_lane_obstacle(conn, edge_id, lane_id, obs_id, (245, 158, 11, 255))
                conn.lane.setMaxSpeed(lane_id, 3.5 if sev == "low" else 2.5)
                self._applied_lanes.append(lane_id)

                work_zone_speed = {"low": 9.5, "medium": 7.0, "high": 4.5}[sev]
                if edge_id:
                    for adj in self._orig_lane_speeds:
                        if adj.startswith(f"{edge_id}_") and adj != lane_id:
                            conn.lane.setMaxSpeed(adj, work_zone_speed)
                            self._applied_lanes.append(adj)

                self._available_capacity_ratio = {"low": 0.7, "medium": 0.55, "high": 0.45}[sev]
                self._status_message = f"Road construction active on {target_lbl}."

            self.incident_active = True
            self.incident_ever_activated = True
            self.incident_started_at = float(sim_time)
            self.incident_cleared_at = None
            self.incident_status = "active"
            self._events.append({
                "event": "activated",
                "scenario_type": st,
                "target": target,
                "severity": sev,
                "sim_time": float(sim_time),
                "message": self._status_message,
            })
            logger.info("Scenario incident activated at t=%.1fs: %s", sim_time, self._status_message)
        except Exception as e:
            logger.warning("Failed to activate scenario incident '%s': %s", st, e)

        return self.get_status()

    def clear_incident(self, conn, sim_time: float = 0.0) -> dict[str, Any]:
        """Restore affected lanes/vehicles back to normal SUMO operating conditions."""
        if not self.incident_active or self.config.scenario_type in ("normal", "peak_hour"):
            return self.get_status()

        try:
            self._remove_obstacles(conn)
            for lid in self._applied_lanes:
                if lid in self._orig_lane_speeds:
                    conn.lane.setMaxSpeed(lid, self._orig_lane_speeds[lid])
                if lid in self._orig_lane_disallowed:
                    conn.lane.setDisallowed(lid, self._orig_lane_disallowed[lid])

            if self.config.scenario_type == "heavy_rain":
                for vid in conn.vehicle.getIDList():
                    try:
                        conn.vehicle.setTau(vid, DEFAULT_TAU)
                        conn.vehicle.setDecel(vid, DEFAULT_DECEL)
                    except Exception:
                        pass
                self._rain_tau = None
                self._rain_decel = None
                self._styled_vehicles.clear()

            self._applied_lanes = []
            self._available_capacity_ratio = 1.0
            self.incident_active = False
            self.incident_cleared_at = float(sim_time)
            self.incident_status = "cleared"

            clear_msg = {
                "accident": "Accident cleared — normal traffic flow restored.",
                "heavy_rain": "Heavy rain ended — normal driving conditions restored.",
                "waterlogging": "Waterlogging cleared — road reopened.",
                "road_construction": "Road construction completed — lane reopened.",
            }.get(self.config.scenario_type, "Normal traffic restored.")

            self._status_message = clear_msg
            self._events.append({
                "event": "cleared",
                "scenario_type": self.config.scenario_type,
                "target": self.config.affected_target,
                "severity": self.config.severity,
                "sim_time": float(sim_time),
                "message": clear_msg,
            })
            logger.info("Scenario incident cleared at t=%.1fs: %s", sim_time, clear_msg)
        except Exception as e:
            logger.warning("Failed to clear scenario incident: %s", e)

        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        return {
            "scenario_type": self.config.scenario_type,
            "scenario_name": get_scenario_meta(self.config.scenario_type)["name"],
            "severity": self.config.severity,
            "affected_target": self.config.affected_target,
            "affected_target_label": format_target_label(self.config.affected_target),
            "affected_edge": self._affected_edge_id,
            "incident_active": self.incident_active,
            "incident_status": self.incident_status,
            "incident_start_s": self.config.incident_start_s,
            "incident_duration_s": self.config.incident_duration_s,
            "incident_started_at": self.incident_started_at,
            "incident_cleared_at": self.incident_cleared_at,
            "partial_closure": self.config.partial_closure,
            "available_capacity_ratio": round(self._available_capacity_ratio, 2),
            "available_capacity_pct": round(self._available_capacity_ratio * 100.0, 0),
            "status_message": self._status_message,
            "events": self._events[-10:],
        }
