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

import hmac
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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

    # CORS – allow Spring Boot backend and configured origins (never combine wildcard '*' with credentials)
    raw_origins = os.environ.get("CORS_ALLOWED_ORIGINS", "*").strip()
    allowed_origins = [
        o.strip().strip('"').strip("'").rstrip("/")
        for o in raw_origins.split(",")
        if o.strip()
    ] or ["*"]
    allow_creds = "*" not in allowed_origins and not any("*" in o for o in allowed_origins)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=allow_creds,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def verify_service_token(request: Request, call_next):
        """Protect /simulation and /training endpoints when AI_SERVICE_AUTH_TOKEN is set."""
        expected_token = os.environ.get("AI_SERVICE_AUTH_TOKEN", "").strip()
        if expected_token and request.method != "OPTIONS":
            path = request.url.path
            if path.startswith("/simulation") or path.startswith("/training"):
                provided = request.headers.get("X-AI-Service-Token", "").strip()
                if not provided:
                    auth_header = request.headers.get("Authorization", "").strip()
                    if auth_header.lower().startswith("bearer "):
                        provided = auth_header[7:].strip()
                if not provided or not hmac.compare_digest(provided, expected_token):
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "Unauthorized: valid AI service token required."},
                    )
        return await call_next(request)

    # Attach shared state manager to app state
    app.state.state_manager = StateManager()

    # Register routers
    app.include_router(health.router, tags=["Health"])
    app.include_router(simulation.router, prefix="/simulation", tags=["Simulation"])
    app.include_router(training.router, prefix="/training", tags=["Training"])

    return app


app = create_app()
