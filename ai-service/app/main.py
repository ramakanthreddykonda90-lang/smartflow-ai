"""
SmartFlow AI – Python AI Service
=================================
FastAPI application that provides:
  - SUMO simulation control via TraCI
  - Deep Q-Network (DQN) agent training and evaluation
  - Fixed-time baseline control
  - REST API for the Spring Boot backend

Run:
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

Environment variables (see .env.example):
    SUMO_HOME       Path to SUMO installation
    SUMO_BINARY     Path to sumo/sumo-gui binary (default: sumo)
    SUMO_PORT       TraCI port (default: 8813)
    MODEL_DIR       Directory to save/load DQN checkpoints
    LOG_LEVEL       Logging level (default: INFO)
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import simulation, training, health
from app.core.state_manager import StateManager

# ─── Logging ────────────────────────────────────────────────────────────────
log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, log_level, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("smartflow")


# ─── Application lifecycle ───────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic for the FastAPI application."""
    logger.info("SmartFlow AI Service starting up…")

    # Initialise shared state manager on startup
    state_manager: StateManager = app.state.state_manager
    await state_manager.initialise()

    yield  # Application runs here

    # Cleanup: stop any running simulation/training on shutdown
    logger.info("SmartFlow AI Service shutting down…")
    await state_manager.shutdown()


# ─── App factory ─────────────────────────────────────────────────────────────
def create_app() -> FastAPI:
    app = FastAPI(
        title="SmartFlow AI – Python Service",
        description=(
            "Provides traffic simulation control, DQN agent training, "
            "and performance metrics for the SmartFlow AI system."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    # CORS – allow Spring Boot backend and configured origins (restrict in production via CORS_ALLOWED_ORIGINS)
    raw_origins = os.environ.get("CORS_ALLOWED_ORIGINS", "*").strip()
    allowed_origins = [o.strip() for o in raw_origins.split(",") if o.strip()] or ["*"]
    allow_creds = "*" not in allowed_origins

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=allow_creds,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Attach shared state manager to app state
    app.state.state_manager = StateManager()

    # Register routers
    app.include_router(health.router, tags=["Health"])
    app.include_router(simulation.router, prefix="/simulation", tags=["Simulation"])
    app.include_router(training.router, prefix="/training", tags=["Training"])

    return app


app = create_app()
