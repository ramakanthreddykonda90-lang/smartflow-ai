"""
health.py
=========
Health check endpoints for the SmartFlow AI Python service.
"""

import os
from fastapi import APIRouter, Request

from app.core.sumo_checker import check_sumo_available

router = APIRouter()


@router.get("/health")
async def health(request: Request):
    """
    Basic health check.
    Returns service status, SUMO availability, and torch availability.
    """
    sumo_ok, sumo_msg = check_sumo_available()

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

    overall_status = "ok" if (sumo_ok and torch_ok and numpy_ok) else "degraded"

    return {
        "status": overall_status,
        "service": "SmartFlow AI Python Service",
        "version": "1.0.0",
        "dependencies": {
            "sumo": {
                "available": sumo_ok,
                "message": sumo_msg,
            },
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
