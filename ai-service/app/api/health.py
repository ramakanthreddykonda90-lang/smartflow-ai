"""
health.py
=========
Root, liveness, readiness, and health check endpoints for the SmartFlow AI Python service.
"""

import os
from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.core.sumo_checker import check_sumo_available

router = APIRouter()


def _check_sumo_files() -> dict:
    """Verify SUMO configuration, network, and route files exist on disk."""
    cfg_env = os.environ.get("SUMO_CONFIG_PATH") or os.environ.get("SUMO_CFG_PATH")
    default_cfg = Path(__file__).resolve().parent.parent.parent.parent / "simulation" / "configuration" / "intersection.sumocfg"
    cfg_path = Path(cfg_env) if cfg_env else default_cfg
    sim_root = cfg_path.parent.parent
    net_path = sim_root / "network" / "intersection.net.xml"
    route_path = sim_root / "routes" / "routes.rou.xml"
    return {
        "config_path": str(cfg_path),
        "config_exists": cfg_path.exists(),
        "network_exists": net_path.exists(),
        "routes_exists": route_path.exists(),
        "all_present": cfg_path.exists() and net_path.exists() and route_path.exists(),
    }


def _build_health_payload(request: Request) -> tuple[dict, bool]:
    sumo_ok, sumo_msg = check_sumo_available()
    sumo_files = _check_sumo_files()

    try:
        import torch
        torch_version = torch.__version__
        torch_ok = True
    except ImportError:
        torch_version = None
        torch_ok = False

    try:
        import numpy as np
        numpy_version = np.__version__
        numpy_ok = True
    except ImportError:
        numpy_version = None
        numpy_ok = False

    state_manager = request.app.state.state_manager

    from app.core.checkpoint_manager import CheckpointManager
    cm = CheckpointManager()
    ckpt_meta = cm.get_metadata()
    state_manager.training.checkpoint_exists = ckpt_meta is not None
    state_manager.training.checkpoint_path = ckpt_meta.get("latest") if ckpt_meta else None

    ready = sumo_ok and sumo_files["all_present"] and torch_ok and numpy_ok
    overall_status = "ok" if ready else "degraded"

    payload = {
        "status": overall_status,
        "service": "SmartFlow AI Python Service",
        "version": "1.0.0",
        "headless": os.environ.get("HEADLESS", "false").lower() in ("1", "true", "yes")
        or (os.name != "nt" and not os.environ.get("DISPLAY")),
        "dependencies": {
            "sumo": {
                "available": sumo_ok,
                "message": sumo_msg,
            },
            "sumo_files": sumo_files,
            "pytorch": {
                "available": torch_ok,
                "version": torch_version,
            },
            "numpy": {
                "available": numpy_ok,
                "version": numpy_version,
            },
        },
        "simulation_status": state_manager.simulation.status.value,
        "training_status": state_manager.training.status.value,
        "checkpoint_exists": state_manager.training.checkpoint_exists,
        "checkpoint": ckpt_meta,
    }
    return payload, ready


@router.get("/")
async def root():
    """Root landing endpoint so opening the AI service URL shows clear service metadata."""
    return {
        "status": "ok",
        "service": "SmartFlow AI Python Service",
        "version": "1.0.0",
        "description": "FastAPI service running headless SUMO/TraCI simulations and DQN signal optimization.",
        "endpoints": {
            "health": "/health",
            "live": "/health/live",
            "ready": "/health/ready",
            "docs": "/docs",
        },
    }


@router.get("/health/live")
async def health_live():
    """Lightweight process liveness probe (does not run SUMO or block)."""
    return {
        "status": "up",
        "service": "SmartFlow AI Python Service",
        "version": "1.0.0",
    }


@router.get("/health/ready")
async def health_ready(request: Request):
    """Readiness probe verifying SUMO binary, simulation files, PyTorch, and NumPy."""
    payload, ready = _build_health_payload(request)
    status_code = 200 if ready else 503
    return JSONResponse(status_code=status_code, content=payload)


@router.get("/health")
async def health(request: Request):
    """
    Basic health check.
    Returns service status, SUMO availability, SUMO files, and PyTorch availability.
    """
    payload, _ = _build_health_payload(request)
    return payload
