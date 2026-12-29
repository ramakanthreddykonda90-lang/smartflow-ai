"""
Unit tests for FixedTimeController.
"""
from environment.fixed_time import FixedTimeController, DEFAULT_PHASE_SCHEDULE


def test_fixed_time_initialization():
    controller = FixedTimeController()
    assert controller.cycle_length == 70  # 30 + 3 + 2 + 30 + 3 + 2 = 70
    assert len(controller.schedule) == 6
    assert controller.current_phase_config.phase_id == 0


def test_fixed_time_phase_advancement():
    controller = FixedTimeController()

    # Step through 29 steps in phase 0 (30s duration) -> should return keep (0)
    for step in range(29):
        action = controller.select_action(current_step=step, current_phase=0)
        assert action == 0

    # 30th step -> phase expires -> should return advance (1)
    action = controller.select_action(current_step=30, current_phase=0)
    assert action == 1

    # Next phase should now be Phase 1 (Yellow, 3s duration)
    assert controller.current_phase_config.phase_id == 1


def test_fixed_time_reset():
    controller = FixedTimeController()
    for step in range(35):
        controller.select_action(step, 0)

    controller.reset()
    assert controller.current_phase_config.phase_id == 0
