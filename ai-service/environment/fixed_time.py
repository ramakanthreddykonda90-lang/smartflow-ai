"""
fixed_time.py
=============
Fixed-time traffic signal controller for the SmartFlow AI baseline comparison.

The fixed-time controller cycles through traffic light phases on a predetermined
schedule, independent of actual traffic conditions.

This is the traditional approach that the DQN agent is compared against.
It must use the same SUMO network and comparable vehicle demand as the DQN.

Phase schedule:
    Phase 0: North-South Green  — 30 seconds
    Phase 1: North-South Yellow —  3 seconds
    Phase 2: All Red            —  2 seconds
    Phase 3: East-West Green    — 30 seconds
    Phase 4: East-West Yellow   —  3 seconds
    Phase 5: All Red            —  2 seconds
    Total cycle: 70 seconds
"""

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class PhaseConfig:
    """Configuration for a single traffic light phase."""
    phase_id: int
    name: str
    duration_s: int   # Duration in simulation seconds


# Default fixed-time phase schedule
DEFAULT_PHASE_SCHEDULE = [
    PhaseConfig(0, "North-South Green",  30),
    PhaseConfig(1, "North-South Yellow",  3),
    PhaseConfig(2, "All Red",             2),
    PhaseConfig(3, "East-West Green",    30),
    PhaseConfig(4, "East-West Yellow",    3),
    PhaseConfig(5, "All Red",             2),
]


class FixedTimeController:
    """
    Fixed-time traffic signal controller.

    Advances through phases on a fixed schedule regardless of traffic conditions.
    Used as the baseline to compare against the DQN agent.

    Usage with SumoEnvironment:
        env = SumoEnvironment(...)
        state = env.reset()
        controller = FixedTimeController(phase_schedule=DEFAULT_PHASE_SCHEDULE)

        while not done:
            action = controller.select_action(env.current_step, env.current_phase)
            state, reward, done, info = env.step(action)
    """

    def __init__(self, phase_schedule: list[PhaseConfig] | None = None):
        self.schedule = phase_schedule or DEFAULT_PHASE_SCHEDULE
        self._phase_index = 0            # Index into schedule
        self._steps_in_phase = 0        # Simulation steps elapsed in current phase

        # Build phase duration lookup
        self._phase_durations: dict[int, int] = {
            p.phase_id: p.duration_s for p in self.schedule
        }

        logger.info(
            "FixedTimeController initialised with %d phases. Cycle: %d s.",
            len(self.schedule),
            sum(p.duration_s for p in self.schedule),
        )

    @property
    def cycle_length(self) -> int:
        """Total cycle length in seconds."""
        return sum(p.duration_s for p in self.schedule)

    @property
    def current_phase_config(self) -> PhaseConfig:
        """Return the currently active phase configuration."""
        return self.schedule[self._phase_index]

    def reset(self):
        """Reset controller to initial state."""
        self._phase_index = 0
        self._steps_in_phase = 0

    def select_action(self, current_step: int, current_phase: int) -> int:
        """
        Return the action the fixed-time controller would take.

        Aligns internal phase state with the actual simulator `current_phase`
        if it drifts (for example after an enforced phase transition), then:
        - Returns action 0 (keep) if the current phase has not expired.
        - Returns action 1 (advance) when the phase duration is reached.

        Args:
            current_step:  Current simulation step (used for logging/context).
            current_phase: Current traffic light phase in the simulator.

        Returns:
            0 = keep current phase, 1 = advance to next phase.
        """
        # Keep controller synchronized with simulator phase
        expected_phase = self.schedule[self._phase_index].phase_id
        if current_phase != expected_phase:
            for idx, cfg in enumerate(self.schedule):
                if cfg.phase_id == current_phase:
                    self._phase_index = idx
                    self._steps_in_phase = 0
                    break

        self._steps_in_phase += 1
        current_config = self.schedule[self._phase_index]

        if self._steps_in_phase >= current_config.duration_s:
            self._phase_index = (self._phase_index + 1) % len(self.schedule)
            self._steps_in_phase = 0
            return 1  # Advance

        return 0  # Keep current phase

    def get_schedule_info(self) -> list[dict]:
        """Return the phase schedule as a list of dicts (for API response)."""
        return [
            {
                "phase_id": p.phase_id,
                "name": p.name,
                "duration_s": p.duration_s,
            }
            for p in self.schedule
        ]
