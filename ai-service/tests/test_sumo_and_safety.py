"""
Tests for SUMO phase safety invariants, reward calculation, checkpoints,
deterministic evaluation, and API error/state transitions.
"""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from agent.dqn_agent import DQNAgent, DQNConfig
from app.core.checkpoint_manager import CheckpointManager
from app.core.state_manager import SimulationState, SimulationStatus
from app.main import app
from environment.fixed_time import FixedTimeController
from environment.sumo_env import (
    ALL_RED_DURATION,
    MAX_GREEN_STEPS,
    MIN_GREEN_STEPS,
    YELLOW_DURATION,
    SumoEnvironment,
)


class _DummyTL:
    def __init__(self):
        self.phases = []

    def setPhase(self, tl_id, phase):
        self.phases.append((tl_id, phase))


class _DummyConn:
    def __init__(self):
        self.trafficlight = _DummyTL()


def _make_stub_env():
    env = SumoEnvironment(max_steps=200, demand="medium", seed=42)
    env._conn = _DummyConn()
    env._connected = True
    env._set_phase(0)
    return env


def test_yellow_and_all_red_durations_enforced():
    env = _make_stub_env()

    # Keep green until MIN_GREEN_STEPS - 1, then try to switch early -> ignored
    for _ in range(MIN_GREEN_STEPS - 1):
        env._apply_action(1)
        assert env.current_phase == 0

    # At MIN_GREEN_STEPS -> transitions to yellow (phase 1)
    env._apply_action(1)
    assert env.current_phase == 1

    # Yellow must last YELLOW_DURATION steps
    for step_in_yellow in range(YELLOW_DURATION - 1):
        env._apply_action(0)
        assert env.current_phase == 1, f"Yellow ended early at {step_in_yellow + 1}s"
    env._apply_action(0)
    assert env.current_phase == 2  # All Red

    # All-red must last ALL_RED_DURATION steps
    for step_in_red in range(ALL_RED_DURATION - 1):
        env._apply_action(0)
        assert env.current_phase == 2, f"All-red ended early at {step_in_red + 1}s"
    env._apply_action(0)
    assert env.current_phase == 3  # East-West Green


def test_max_green_enforced():
    env = _make_stub_env()
    for _ in range(MAX_GREEN_STEPS - 1):
        env._apply_action(0)
        assert env.current_phase == 0
    env._apply_action(0)
    assert env.current_phase == 1  # Forced yellow


def test_fixed_time_controller_stays_synced_with_env():
    env = _make_stub_env()
    ctrl = FixedTimeController()

    history = []
    for step in range(70):
        action = ctrl.select_action(step, env.current_phase)
        env._apply_action(action)
        history.append(env.current_phase)

    assert history.count(0) == 30
    assert history.count(1) == YELLOW_DURATION
    assert history.count(2) == ALL_RED_DURATION
    assert history.count(3) == 30
    assert history.count(4) == YELLOW_DURATION
    assert history.count(5) == ALL_RED_DURATION


def test_reward_uses_per_step_arrivals_not_cumulative():
    env = _make_stub_env()
    m1 = {"avg_waiting_time": 10.0, "avg_queue_length": 2.0, "arrived_this_step": 1, "completed_trips": 5}
    m2 = {"avg_waiting_time": 10.0, "avg_queue_length": 2.0, "arrived_this_step": 1, "completed_trips": 500}
    assert env._calculate_reward(m1) == pytest.approx(env._calculate_reward(m2))


def test_dqn_evaluation_is_deterministic_even_with_high_epsilon():
    config = DQNConfig(state_size=17, action_size=2, epsilon_start=1.0, seed=42)
    agent = DQNAgent(config)
    state = np.linspace(0.0, 1.0, 17, dtype=np.float32)

    actions = {agent.select_action(state, training=False) for _ in range(25)}
    assert len(actions) == 1


def test_checkpoint_save_and_load_roundtrip(tmp_path):
    cm = CheckpointManager(model_dir=str(tmp_path))
    assert not cm.checkpoint_exists()

    a1 = DQNAgent(DQNConfig(seed=7))
    a1.epsilon = 0.25
    saved_path = cm.save(a1, episode=3, reward=-12.5)
    assert cm.checkpoint_exists()
    assert cm.latest_path() == saved_path

    meta = cm.get_metadata()
    assert meta is not None
    assert meta["episode"] == 3
    assert meta["reward"] == -12.5

    a2 = DQNAgent(DQNConfig(seed=99))
    ckpt = cm.load(a2)
    assert ckpt["episode"] == 3
    assert a2.epsilon == pytest.approx(0.25)

    state = np.zeros(17, dtype=np.float32)
    import torch
    with torch.no_grad():
        q1 = a1.policy_net(torch.FloatTensor(state).unsqueeze(0))
        q2 = a2.policy_net(torch.FloatTensor(state).unsqueeze(0))
    assert torch.allclose(q1, q2)


def test_api_invalid_transitions_and_validation():
    client = TestClient(app)
    app.state.state_manager.simulation = SimulationState(status=SimulationStatus.IDLE)

    assert client.post("/simulation/pause").status_code == 409
    assert client.post("/simulation/resume").status_code == 409
    assert client.post("/simulation/stop").status_code == 409
    assert client.post("/training/stop").status_code == 409

    bad = client.post("/simulation/start", json={"mode": "invalid", "duration": 10})
    assert bad.status_code == 422


def test_real_sumo_traci_short_integration():
    from app.core.sumo_checker import check_sumo_available
    ok, msg = check_sumo_available()
    if not ok:
        pytest.skip(f"SUMO unavailable: {msg}")

    env = SumoEnvironment(max_steps=160, demand="high", seed=42)
    ctrl = FixedTimeController()
    try:
        state = env.reset()
        assert state.shape == (17,)
        assert np.all(np.isfinite(state))

        phases = []
        for step in range(160):
            action = ctrl.select_action(step, env.current_phase)
            state, reward, done, info = env.step(action)
            assert state.shape == (17,)
            assert np.isfinite(reward)
            phases.append(info["phase"])

        # Verify full cycle occurred including exact 3s yellow and 2s all-red clearance
        assert set(phases) == {0, 1, 2, 3, 4, 5}
        assert phases.count(1) >= YELLOW_DURATION
        assert phases.count(2) >= ALL_RED_DURATION

        summary = env.get_episode_summary()
        assert summary["total_steps"] == 160
        assert summary["completed_trips"] > 0
        assert summary["throughput_vph"] > 0
        assert summary["avg_travel_time"] > 0
        assert summary["avg_waiting_time"] >= 0
        assert summary["teleports"] == 0
        assert summary["collisions"] == 0
    finally:
        env.close()


def test_real_sumo_no_phase_drift_when_holding_green():
    """Regression test: holding action=0 must not let SUMO auto-advance past env phase."""
    from app.core.sumo_checker import check_sumo_available
    ok, msg = check_sumo_available()
    if not ok:
        pytest.skip(f"SUMO unavailable: {msg}")

    env = SumoEnvironment(max_steps=80, demand="high", seed=42)
    try:
        env.reset()
        # Hold phase 0 for 59 steps (well past SUMO's static 30s duration)
        for step in range(1, 60):
            _, _, _, info = env.step(0)
            assert info["phase"] == 0, f"Expected env phase 0 at step {step}"
            assert info["actual_phase"] == 0, f"SUMO drifted to phase {info['actual_phase']} at step {step}"
            assert info["phase_synced"] is True

        # Step 60 triggers max-green forced switch to yellow (phase 1), then all-red (2), then EW green (3)
        _, _, _, info = env.step(0)
        assert info["phase"] == 1
        assert info["actual_phase"] == 1
        for _ in range(YELLOW_DURATION - 1):
            _, _, _, info = env.step(0)
            assert info["actual_phase"] == 1
        _, _, _, info = env.step(0)
        assert info["actual_phase"] == 2
        for _ in range(ALL_RED_DURATION - 1):
            _, _, _, info = env.step(0)
            assert info["actual_phase"] == 2
        _, _, _, info = env.step(0)
        assert info["actual_phase"] == 3
    finally:
        env.close()
