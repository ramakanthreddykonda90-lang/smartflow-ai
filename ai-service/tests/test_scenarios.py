"""
Tests for real-world SUMO traffic scenarios (ScenarioManager + SumoEnvironment).
Verifies all 6 scenarios execute with zero phase drift, zero collisions,
zero teleports, and exact lane speed restoration when cleared.
"""
import numpy as np
import pytest

from environment.fixed_time import FixedTimeController
from environment.scenario_manager import (
    SCENARIO_METADATA,
    ScenarioConfig,
    generate_peak_hour_route_file,
)
from environment.sumo_env import SumoEnvironment


def test_scenario_metadata_contains_all_six():
    types = [s["scenario_type"] for s in SCENARIO_METADATA]
    assert types == [
        "normal",
        "accident",
        "heavy_rain",
        "waterlogging",
        "peak_hour",
        "road_construction",
    ]


def test_peak_hour_route_generation(tmp_path):
    import os
    import xml.etree.ElementTree as ET

    path = generate_peak_hour_route_file(demand="medium", severity="high", seed=7, duration_s=300)
    try:
        root = ET.parse(path).getroot()
        routes = root.findall("route")
        vehs = root.findall("vehicle")
        assert len(routes) == 12
        assert len(vehs) > 100
        # North/South should have noticeably more vehicles than East/West
        ns = sum(1 for v in vehs if v.attrib["route"].startswith(("north_", "south_")))
        ew = sum(1 for v in vehs if v.attrib["route"].startswith(("east_", "west_")))
        assert ns > ew
    finally:
        if os.path.exists(path):
            os.remove(path)


@pytest.mark.parametrize(
    "scenario_type,target,partial",
    [
        ("normal", None, True),
        ("accident", "north_in_0", True),
        ("heavy_rain", None, True),
        ("waterlogging", "west_in_0", True),
        ("peak_hour", None, True),
        ("road_construction", "east_in_0", True),
    ],
)
def test_real_sumo_scenario_lifecycle(scenario_type, target, partial):
    from app.core.sumo_checker import check_sumo_available
    ok, msg = check_sumo_available()
    if not ok:
        pytest.skip(f"SUMO unavailable: {msg}")

    cfg = ScenarioConfig(
        scenario_type=scenario_type,
        affected_target=target,
        severity="high",
        incident_start_s=10,
        incident_duration_s=35,
        partial_closure=partial,
    )
    env = SumoEnvironment(demand="medium", max_steps=75, seed=42, scenario_config=cfg)
    ctrl = FixedTimeController()
    try:
        state = env.reset()
        assert state.shape == (17,)

        saw_active = False
        saw_cleared = False
        for step in range(1, 76):
            action = ctrl.select_action(step, env.current_phase)
            state, reward, done, info = env.step(action)
            assert info["phase_synced"] is True
            assert np.all(np.isfinite(state))
            assert np.isfinite(reward)
            sc = info["scenario"]
            if sc["incident_status"] == "active":
                saw_active = True
            if sc["incident_status"] == "cleared":
                saw_cleared = True

        summary = env.get_episode_summary()
        assert summary["teleports"] == 0
        assert summary["collisions"] == 0

        if scenario_type in ("accident", "heavy_rain", "waterlogging", "road_construction"):
            assert saw_active is True
            assert saw_cleared is True
            if target and target in env._conn.lane.getIDList():
                assert env._conn.lane.getMaxSpeed(target) == pytest.approx(13.89, abs=0.05)
        elif scenario_type == "peak_hour":
            assert saw_active is True
    finally:
        env.close()
