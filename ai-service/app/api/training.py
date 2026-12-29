"""
training.py
===========
Training and evaluation API endpoints for the SmartFlow AI Python service.

Endpoints:
    GET  /training/status       – Current training status
    GET  /training/history      – Episode reward/loss history
    POST /training/start        – Start DQN training
    POST /training/stop         – Gracefully stop training
    POST /evaluation/start      – Run a single evaluation episode
"""

import asyncio
import logging
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.state_manager import TrainingStatus, SimulationStatus

logger = logging.getLogger(__name__)
router = APIRouter()


# ─── Request Models ───────────────────────────────────────────────────────────

class StartTrainingRequest(BaseModel):
    num_episodes: int = Field(default=100, ge=1, le=10000)
    max_steps_per_episode: int = Field(default=3600, ge=60, le=7200)
    demand: Literal["low", "medium", "high"] = "medium"
    seed: int = Field(default=42, ge=0)


class StartEvaluationRequest(BaseModel):
    mode: Literal["dqn", "fixed_time"] = "dqn"
    max_steps: int = Field(default=3600, ge=60, le=7200)
    demand: Literal["low", "medium", "high"] = "medium"
    seed: int = Field(default=42, ge=0)


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/status")
async def training_status(request: Request):
    """Return current training status and key metrics."""
    sm = request.app.state.state_manager
    t = sm.training
    from app.core.checkpoint_manager import CheckpointManager
    ckpt_meta = CheckpointManager().get_metadata()
    if ckpt_meta:
        t.checkpoint_exists = True
        t.checkpoint_path = ckpt_meta.get("latest")
    else:
        t.checkpoint_exists = False
        t.checkpoint_path = None

    progress_pct = (
        round((t.current_episode / t.total_episodes) * 100.0, 1)
        if t.total_episodes > 0
        else 0.0
    )

    return {
        "status": t.status.value,
        "total_episodes": t.total_episodes,
        "current_episode": t.current_episode,
        "progress_pct": progress_pct,
        "current_reward": round(t.current_reward, 4) if t.current_reward is not None else 0.0,
        "best_reward": round(t.best_reward, 4) if t.best_reward != float("-inf") else None,
        "epsilon": round(t.epsilon, 4),
        "avg_loss": round(t.avg_loss, 6) if t.avg_loss is not None else 0.0,
        "checkpoint_exists": t.checkpoint_exists,
        "checkpoint_path": t.checkpoint_path,
        "checkpoint_meta": ckpt_meta,
        "last_evaluation": t.last_evaluation,
        "error": t.error_message,
        "agent_status": (
            sm._dqn_agent.get_status()
            if sm._dqn_agent is not None
            else None
        ),
    }


@router.get("/history")
async def training_history(request: Request, limit: int = 200):
    """Return episode training history (last `limit` episodes)."""
    sm = request.app.state.state_manager
    history = sm.training.episode_history
    return {
        "total_episodes": len(history),
        "history": history[-limit:],
    }


@router.post("/start")
async def start_training(body: StartTrainingRequest, request: Request):
    """Start DQN training as a background task."""
    sm = request.app.state.state_manager

    if sm.training.status in (TrainingStatus.RUNNING, TrainingStatus.STOPPING):
        raise HTTPException(
            status_code=409,
            detail=f"Training is already {sm.training.status.value}.",
        )

    if sm.simulation.status in (
        SimulationStatus.RUNNING,
        SimulationStatus.PAUSED,
        SimulationStatus.STOPPING,
    ):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot start training while simulation is {sm.simulation.status.value}.",
        )

    # Validate SUMO
    from app.core.sumo_checker import check_sumo_available
    sumo_ok, sumo_msg = check_sumo_available()
    if not sumo_ok:
        raise HTTPException(status_code=503, detail=f"SUMO not available: {sumo_msg}")

    # Reset training state
    sm.training.status = TrainingStatus.RUNNING
    sm.training.total_episodes = body.num_episodes
    sm.training.current_episode = 0
    sm.training.current_reward = 0.0
    sm.training.avg_loss = 0.0
    sm.training.error_message = None

    # Create stop event and launch task
    stop_event = asyncio.Event()
    sm._train_stop_event = stop_event

    from training.trainer import run_training

    task = asyncio.create_task(
        run_training(
            state_manager=sm,
            num_episodes=body.num_episodes,
            max_steps_per_episode=body.max_steps_per_episode,
            demand=body.demand,
            seed=body.seed,
            stop_event=stop_event,
        ),
        name="training_task",
    )
    sm._train_task = task

    logger.info(
        "Training started: %d episodes, demand=%s, seed=%d",
        body.num_episodes,
        body.demand,
        body.seed,
    )

    return {
        "status": "started",
        "num_episodes": body.num_episodes,
        "max_steps_per_episode": body.max_steps_per_episode,
        "demand": body.demand,
        "seed": body.seed,
    }


@router.post("/stop")
async def stop_training(request: Request):
    """Gracefully stop the running training."""
    sm = request.app.state.state_manager

    if sm.training.status not in (TrainingStatus.RUNNING, TrainingStatus.STOPPING):
        raise HTTPException(
            status_code=409,
            detail=f"Training is not running (status: {sm.training.status.value}).",
        )

    sm.training.status = TrainingStatus.STOPPING

    if hasattr(sm, "_train_stop_event"):
        sm._train_stop_event.set()

    # Briefly wait for clean stop so caller gets updated status
    if sm._train_task and not sm._train_task.done():
        try:
            await asyncio.wait_for(asyncio.shield(sm._train_task), timeout=5.0)
        except (asyncio.TimeoutError, asyncio.CancelledError, Exception):
            pass

    logger.info("Training stop handled (status=%s).", sm.training.status.value)
    return {"status": sm.training.status.value}


@router.post("/evaluation/start")
async def start_evaluation(body: StartEvaluationRequest, request: Request):
    """
    Run a single evaluation episode.
    Returns the episode summary metrics when complete.
    """
    sm = request.app.state.state_manager

    if sm.simulation.status in (
        SimulationStatus.RUNNING,
        SimulationStatus.PAUSED,
        SimulationStatus.STOPPING,
    ):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot evaluate while simulation is {sm.simulation.status.value}.",
        )

    if sm.training.status in (TrainingStatus.RUNNING, TrainingStatus.STOPPING):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot evaluate while training is {sm.training.status.value}.",
        )

    # Validate SUMO
    from app.core.sumo_checker import check_sumo_available
    sumo_ok, sumo_msg = check_sumo_available()
    if not sumo_ok:
        raise HTTPException(status_code=503, detail=f"SUMO not available: {sumo_msg}")

    # Validate DQN mode requires checkpoint
    from app.core.checkpoint_manager import CheckpointManager
    if body.mode == "dqn" and not CheckpointManager().checkpoint_exists():
        raise HTTPException(
            status_code=400,
            detail="No DQN checkpoint found. Train the agent first.",
        )

    sm.simulation.status = SimulationStatus.RUNNING
    sm.simulation.mode = body.mode
    sm.simulation.controller_mode = "evaluation"
    sm.simulation.demand = body.demand
    sm.simulation.duration = body.max_steps
    sm.simulation.seed = body.seed
    sm.simulation.error_message = None

    from training.trainer import run_evaluation

    try:
        summary = await run_evaluation(
            state_manager=sm,
            mode=body.mode,
            max_steps=body.max_steps,
            demand=body.demand,
            seed=body.seed,
        )
        return {"status": "completed", "summary": summary}
    except Exception as e:
        sm.simulation.status = SimulationStatus.ERROR
        sm.simulation.error_message = str(e)
        raise HTTPException(status_code=500, detail=str(e))
