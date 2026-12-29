"""
API integration tests for FastAPI endpoints.
"""
from fastapi.testclient import TestClient
from app.main import app


client = TestClient(app)


def test_health_endpoint():
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["status"] == "ok"

    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "up"

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["dependencies"]["sumo_files"]["all_present"] is True

    docs = client.get("/docs")
    assert docs.status_code == 200

    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "SmartFlow AI" in data["service"]
    assert "dependencies" in data
    assert "sumo" in data["dependencies"]
    assert "pytorch" in data["dependencies"]


def test_simulation_status():
    response = client.get("/simulation/status")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "sim_time" in data
    assert "mode" in data


def test_simulation_metrics():
    response = client.get("/simulation/metrics")
    assert response.status_code == 200
    data = response.json()
    assert "total_vehicles" in data
    assert "avg_waiting_time" in data
    assert "avg_queue_length" in data


def test_training_status():
    response = client.get("/training/status")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "epsilon" in data
    assert "current_episode" in data


def test_training_history():
    response = client.get("/training/history")
    assert response.status_code == 200
    data = response.json()
    assert "history" in data


def test_ai_service_token_enforcement(monkeypatch):
    monkeypatch.setenv("AI_SERVICE_AUTH_TOKEN", "test-secret-token")

    # /, /health, /health/live, /health/ready, and /docs stay open without token
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200
    assert client.get("/docs").status_code == 200

    # Protected routes reject missing/invalid token and accept valid token
    assert client.get("/simulation/status").status_code == 401
    assert client.get("/simulation/status", headers={"X-AI-Service-Token": "wrong"}).status_code == 401
    assert client.get("/simulation/status", headers={"X-AI-Service-Token": "test-secret-token"}).status_code == 200
    assert client.get("/training/status", headers={"Authorization": "Bearer test-secret-token"}).status_code == 200
