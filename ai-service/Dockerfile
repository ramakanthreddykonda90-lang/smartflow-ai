# Dockerfile for Python AI Service with headless SUMO, TraCI, and PyTorch (CPU)
# Build context must be the repository root (.) so simulation/ and checkpoints/ are included:
#   docker build -f ai-service/Dockerfile -t smartflow-ai-service .
FROM python:3.11-slim

# Install headless SUMO binaries, tools, and system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    sumo \
    sumo-tools \
    build-essential \
    && rm -rf /var/lib/apt/lists/* \
    && sumo --version

ENV SUMO_HOME=/usr/share/sumo \
    SUMO_BINARY=sumo \
    HEADLESS=true \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app/ai-service:/usr/share/sumo/tools" \
    MODEL_DIR=/app/checkpoints \
    SUMO_CONFIG_PATH=/app/simulation/configuration/intersection.sumocfg

WORKDIR /app/ai-service

COPY ai-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu

# Copy service code, SUMO network/routes/config, and saved DQN checkpoints
COPY ai-service/ /app/ai-service/
COPY simulation/ /app/simulation/
COPY checkpoints/ /app/checkpoints/

RUN mkdir -p /app/simulation/configuration/output

EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
