"""
generate_routes.py
==================
Generates SUMO route and vehicle type files for the SmartFlow AI intersection.
Produces:
  - simulation/routes/vehicle_types.typ.xml
  - simulation/routes/routes.rou.xml (with configurable demand level)

Usage:
    python simulation/tools/generate_routes.py --demand low
    python simulation/tools/generate_routes.py --demand medium
    python simulation/tools/generate_routes.py --demand high

Demand levels map to vehicles-per-hour per approach:
  low    = 100 veh/hr
  medium = 300 veh/hr
  high   = 600 veh/hr
"""
import argparse
import random
from pathlib import Path

# Demand presets: vehicles per hour per approach
DEMAND_LEVELS = {
    "low":    100,
    "medium": 300,
    "high":   600,
}

# All possible through-routes at the intersection
# Format: (route_id, from_edge, via_center, to_edge)
ROUTES = [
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

# Turning probabilities per origin (through, left, right)
# These are rough uniform splits for simplicity
TURN_PROBABILITIES = [0.50, 0.25, 0.25]

SIMULATION_DURATION_S = 3600  # 1 hour


def vph_to_period(vph: int) -> float:
    """Convert vehicles per hour to inter-arrival period in seconds."""
    return 3600.0 / vph if vph > 0 else float("inf")


def generate_vehicles(demand_vph: int, seed: int = 42) -> list[dict]:
    """
    Generate a list of vehicle definitions with random departure times.
    Each approach direction receives `demand_vph` vehicles per hour.
    """
    rng = random.Random(seed)
    vehicles = []
    vid = 0

    approaches = {
        "north": [r for r in ROUTES if r[1] == "north_in"],
        "south": [r for r in ROUTES if r[1] == "south_in"],
        "east":  [r for r in ROUTES if r[1] == "east_in"],
        "west":  [r for r in ROUTES if r[1] == "west_in"],
    }

    for direction, routes in approaches.items():
        # Poisson process: expected inter-arrival = period
        # Route ordering per approach is (through, left/right, right/left)
        period = vph_to_period(demand_vph)
        t = rng.expovariate(1.0 / period)

        while t < SIMULATION_DURATION_S:
            route = rng.choices(routes, weights=TURN_PROBABILITIES, k=1)[0]
            vehicles.append({
                "id": f"veh_{vid}",
                "depart": round(t, 2),
                "route": route[0],
                "type": "standard_car",
                "departLane": "best",
                "departSpeed": "random",
            })
            vid += 1
            t += rng.expovariate(1.0 / period)

    # Sort by departure time
    vehicles.sort(key=lambda v: v["depart"])
    return vehicles


def write_vehicle_types(output_dir: Path):
    """Write vehicle type XML file."""
    vtype_file = output_dir / "vehicle_types.typ.xml"
    content = '''<?xml version="1.0" encoding="UTF-8"?>
<!--
  vehicle_types.typ.xml
  Defines vehicle types used in the SmartFlow AI simulation.
-->
<additional>
    <!--
      standard_car: passenger car with typical acceleration, deceleration,
      and max speed suitable for urban intersections.
    -->
    <vType id="standard_car"
           accel="2.6"
           decel="4.5"
           sigma="0.5"
           length="5.0"
           maxSpeed="13.89"
           color="0.8,0.8,0.8"
           vClass="passenger"/>

    <!--
      bus: larger slower vehicle
    -->
    <vType id="bus"
           accel="1.2"
           decel="3.0"
           sigma="0.3"
           length="12.0"
           maxSpeed="11.11"
           color="0.2,0.2,0.8"
           vClass="bus"/>
</additional>
'''
    vtype_file.write_text(content, encoding="utf-8")
    print(f"[OK] Vehicle types: {vtype_file}")
    return vtype_file


def write_routes(output_dir: Path, demand_vph: int, seed: int = 42):
    """Write route XML file."""
    route_file = output_dir / "routes.rou.xml"

    # Generate vehicles
    vehicles = generate_vehicles(demand_vph, seed)

    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    lines.append('<!--')
    lines.append(f'  routes.rou.xml')
    lines.append(f'  Generated for demand={demand_vph} veh/hr per approach.')
    lines.append(f'  Total vehicles: {len(vehicles)}')
    lines.append('-->')
    lines.append('<routes>')
    lines.append('    <!-- Vehicle type distribution -->')
    lines.append('    <vTypeDistribution id="car_dist" vTypes="standard_car bus" probabilities="0.9 0.1"/>')
    lines.append('')
    lines.append('    <!-- Route definitions -->')

    for route_id, from_edge, to_edge in ROUTES:
        lines.append(
            f'    <route id="{route_id}" edges="{from_edge} {to_edge}"/>'
        )

    lines.append('')
    lines.append('    <!-- Vehicle departures -->')
    for v in vehicles:
        lines.append(
            f'    <vehicle id="{v["id"]}" type="{v["type"]}" route="{v["route"]}" '
            f'depart="{v["depart"]}" departLane="{v["departLane"]}" '
            f'departSpeed="{v["departSpeed"]}"/>'
        )

    lines.append('</routes>')

    route_file.write_text("\n".join(lines), encoding="utf-8")
    print(f"[OK] Routes file: {route_file} ({len(vehicles)} vehicles)")
    return route_file


def main():
    parser = argparse.ArgumentParser(description="Generate SUMO route files for SmartFlow AI.")
    parser.add_argument(
        "--demand",
        choices=["low", "medium", "high"],
        default="medium",
        help="Vehicle demand level (default: medium)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducibility (default: 42)",
    )
    args = parser.parse_args()

    demand_vph = DEMAND_LEVELS[args.demand]
    print(f"Generating routes: demand={args.demand} ({demand_vph} veh/hr/approach), seed={args.seed}")

    script_dir = Path(__file__).parent
    routes_dir = script_dir.parent / "routes"
    routes_dir.mkdir(parents=True, exist_ok=True)

    write_vehicle_types(routes_dir)
    write_routes(routes_dir, demand_vph, args.seed)
    print("Done.")


if __name__ == "__main__":
    main()
