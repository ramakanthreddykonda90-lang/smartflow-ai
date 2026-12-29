"""
trainer.py
==========
DQN training loop for SmartFlow AI.

Coordinates:
  - Episode management (reset env → step loop → decay epsilon → save checkpoint)
  - Metric collection and episode history
  - Graceful stop signal handling
  - Checkpoint saving (best model + periodic)

This runs in a background asyncio task managed by the state manager.
"""

import asyncio
import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)

# Save a checkpoint every N episodes
CHECKPOINT_EVERY_N_EPISODES = 10


async def run_training(
    state_manager,
    num_episodes: int = 100,
    max_steps_per_episode: int = 3600,
    demand: str = "medium",
    seed: int = 42,
    stop_event: Optional[asyncio.Event] = None,
):
    """
    Main DQN training loop.

    Args:
        state_manager:          Shared StateManager instance
        num_episodes:           Number of training episodes
        max_steps_per_episode:  Max simulation steps per episode
        demand:                 Traffic demand level ("low", "medium", "high")
        seed:                   Random seed for reproducibility
        stop_event:             asyncio.Event; set to request graceful stop
    """
    from agent.dqn_agent import DQNAgent, DQNConfig
    from environment.sumo_env import SumoEnvironment
    from app.core.checkpoint_manager import CheckpointManager
    from app.core.state_manager import TrainingStatus

    if stop_event is None:
        stop_event = asyncio.Event()

    # Update training state
    state_manager.training.status = TrainingStatus.RUNNING
    state_manager.training.total_episodes = num_episodes
    state_manager.training.current_episode = 0
    state_manager.training.episode_history = []

    # Initialise agent and environment
    config = DQNConfig(seed=seed)
    agent = DQNAgent(config)
    state_manager._dqn_agent = agent

    cm = CheckpointManager()
    best_reward = float("-inf")

    env = SumoEnvironment(
        use_gui=False,
        seed=seed,
        max_steps=max_steps_per_episode,
        demand=demand,
    )

    completed_episodes = 0
    stopped_early = False

    try:
        for episode in range(1, num_episodes + 1):
            if stop_event.is_set():
                stopped_early = True
                logger.info("Training stop requested — stopping after episode %d.", completed_episodes)
                break

            # Update state
            state_manager.training.current_episode = episode
            state_manager.training.epsilon = agent.epsilon

            # Run one episode
            episode_result = await _run_episode(agent, env, stop_event)

            if episode_result is None:
                stopped_early = True
                break

            completed_episodes = episode
            ep_reward, ep_loss, ep_summary = episode_result

            # Decay exploration
            agent.decay_epsilon()

            # Save checkpoint if best reward
            ckpt_file = None
            ckpt_episode = None
            if ep_reward > best_reward:
                best_reward = ep_reward
                state_manager.training.best_reward = best_reward
                ckpt = cm.save(agent, episode, best_reward)
                state_manager.training.checkpoint_exists = True
                state_manager.training.checkpoint_path = ckpt
                ckpt_file = ckpt
                ckpt_episode = episode

            # Periodic checkpoint
            elif episode % CHECKPOINT_EVERY_N_EPISODES == 0:
                ckpt = cm.save(agent, episode, ep_reward)
                state_manager.training.checkpoint_exists = True
                state_manager.training.checkpoint_path = ckpt
                ckpt_file = ckpt
                ckpt_episode = episode

            # Record history (including checkpoint info and training status)
            history_entry = {
                "episode": episode,
                "reward": round(ep_reward, 4),
                "loss": round(ep_loss, 4) if ep_loss is not None else None,
                "epsilon": round(agent.epsilon, 4),
                "training_status": "running" if episode < num_episodes else "completed",
                "checkpoint_file": ckpt_file,
                "checkpoint_episode": ckpt_episode,
                "avg_waiting_time": ep_summary.get("avg_waiting_time", 0.0),
                "avg_queue_length": ep_summary.get("avg_queue_length", 0.0),
                "avg_travel_time": ep_summary.get("avg_travel_time", 0.0),
                "throughput": ep_summary.get("throughput_vph", 0.0),
                "completed_trips": ep_summary.get("completed_trips", 0),
            }
            state_manager.training.episode_history.append(history_entry)
            state_manager.training.current_reward = ep_reward
            state_manager.training.avg_loss = ep_loss or 0.0
            state_manager.training.epsilon = agent.epsilon

            logger.info(
                "Episode %d/%d | Reward: %.2f | Epsilon: %.3f | Loss: %s",
                episode,
                num_episodes,
                ep_reward,
                agent.epsilon,
                f"{ep_loss:.4f}" if ep_loss is not None else "n/a",
            )

            # Yield control so other async tasks can run
            await asyncio.sleep(0)

        if stopped_early:
            state_manager.training.status = TrainingStatus.STOPPED
            logger.info("Training stopped after %d completed episodes.", completed_episodes)
        else:
            state_manager.training.status = TrainingStatus.COMPLETED
            logger.info("Training completed after %d episodes.", completed_episodes)

    except asyncio.CancelledError:
        logger.info("Training task cancelled.")
        state_manager.training.status = TrainingStatus.STOPPED
        raise

    except Exception as e:
        logger.exception("Training error: %s", e)
        state_manager.training.status = TrainingStatus.ERROR
        state_manager.training.error_message = str(e)

    finally:
        env.close()


async def _run_episode(agent, env, stop_event: asyncio.Event):
    """
    Run a single training episode.

    Returns:
        (total_reward, avg_loss, episode_summary) or None if stopped.
    """
    try:
        state = env.reset()
    except Exception as e:
        raise RuntimeError(f"Failed to reset environment: {e}") from e

    total_reward = 0.0
    losses = []

    while True:
        if stop_event.is_set():
            return None

        # Select action
        action = agent.select_action(state, training=True)

        # Step environment (may raise if SUMO crashes)
        next_state, reward, done, info = env.step(action)

        # Store transition
        agent.store_transition(state, action, reward, next_state, done)

        # Train
        loss = agent.train_step()
        if loss is not None:
            losses.append(loss)

        total_reward += reward
        state = next_state

        # Yield occasionally so async tasks remain responsive
        if env.current_step % 50 == 0:
            await asyncio.sleep(0)

        if done:
            break

    summary = env.get_episode_summary()
    avg_loss = float(sum(losses) / len(losses)) if losses else None

    return total_reward, avg_loss, summary


async def run_evaluation(
    state_manager,
    mode: str = "dqn",
    max_steps: int = 3600,
    demand: str = "medium",
    seed: int = 42,
) -> dict:
    """
    Run a single evaluation episode (no training, no exploration).

    Args:
        state_manager: Shared StateManager
        mode:          "dqn" or "fixed_time"
        max_steps:     Simulation duration in steps
        demand:        Traffic demand level
        seed:          Random seed

    Returns:
        Episode summary metrics dict.
    """
    from environment.sumo_env import SumoEnvironment
    from environment.fixed_time import FixedTimeController
    from agent.dqn_agent import DQNAgent
    from app.core.checkpoint_manager import CheckpointManager
    from app.core.state_manager import SimulationStatus

    env = SumoEnvironment(
        use_gui=False,
        seed=seed,
        max_steps=max_steps,
        demand=demand,
    )

    try:
        state = env.reset()

        if mode == "dqn":
            # Load DQN agent from checkpoint
            agent = DQNAgent()
            cm = CheckpointManager()
            cm.load(agent)
            controller = None
        else:
            # Fixed-time baseline
            agent = None
            controller = FixedTimeController()

        total_reward = 0.0
        step = 0

        while True:
            if mode == "dqn":
                action = agent.select_action(state, training=False)
            else:
                action = controller.select_action(step, env.current_phase)

            state, reward, done, info = env.step(action)
            total_reward += reward
            step += 1

            # Update state manager's live metrics
            metrics = env.get_current_metrics()
            state_manager.simulation.step = step
            state_manager.simulation.avg_waiting_time = metrics["avg_waiting_time"]
            state_manager.simulation.avg_queue_length = metrics["avg_queue_length"]
            state_manager.simulation.avg_travel_time = metrics["avg_travel_time"]
            state_manager.simulation.total_waiting_time = metrics["total_waiting_time"]
            state_manager.simulation.vehicle_counts = metrics["vehicle_counts"]
            state_manager.simulation.queue_lengths = metrics["queue_lengths"]
            state_manager.simulation.waiting_times = metrics["waiting_times"]
            state_manager.simulation.current_phase = metrics["phase"]
            state_manager.simulation.current_phase_name = metrics["phase_name"]
            state_manager.simulation.phase_duration = metrics["phase_duration"]
            state_manager.simulation.sim_time = metrics["sim_time"]
            state_manager.simulation.total_vehicles = metrics["total_vehicles"]
            state_manager.simulation.active_vehicles = metrics["active_vehicles"]
            state_manager.simulation.completed_trips = metrics["completed_trips"]
            state_manager.simulation.throughput = metrics["throughput_vph"]

            await asyncio.sleep(0)

            if done:
                break

        summary = env.get_episode_summary()
        summary["total_reward"] = round(total_reward, 4)
        summary["mode"] = mode
        summary["demand"] = demand
        summary["seed"] = seed
        state_manager.simulation.last_summary = summary
        state_manager.training.last_evaluation = summary
        state_manager.simulation.status = SimulationStatus.COMPLETED
        return summary

    except Exception as e:
        state_manager.simulation.status = SimulationStatus.ERROR
        state_manager.simulation.error_message = str(e)
        raise

    finally:
        env.close()
