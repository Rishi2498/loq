import pytest
from fastapi.testclient import TestClient
from api.server import app
from assistant.telemetry import metrics, get_correlation_id, set_correlation_id

client = TestClient(app)


def test_metrics_registry():
    metrics.increment("test_counter", 5)
    metrics.record_latency("test_latency", 0.15)
    snap = metrics.snapshot()
    assert snap["counters"]["test_counter"] >= 5
    assert "test_latency" in snap["average_latencies_sec"]


def test_correlation_id():
    rid = set_correlation_id("custom-req-123")
    assert rid == "custom-req-123"
    assert get_correlation_id() == "custom-req-123"


def test_health_endpoints():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"

    res_ready = client.get("/health/ready")
    assert res_ready.status_code == 200
    data_ready = res_ready.json()
    assert "status" in data_ready
    assert "checks" in data_ready


def test_monitoring_metrics_endpoint():
    res = client.get("/api/assistant/monitoring/metrics", headers={"X-User-Id": "dev-user"})
    assert res.status_code == 200
    data = res.json()
    assert "counters" in data
    assert "average_latencies_sec" in data
    assert "X-Request-ID" in res.headers
