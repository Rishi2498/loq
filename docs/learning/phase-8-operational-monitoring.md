# Phase 8 — Operational Monitoring, Observability & Telemetry

This document outlines LOQ's operational observability system, request correlation, metrics registry, health/readiness probes, and monitoring API endpoints.

## 1. Overview

Phase 8 introduces production-grade operational observability to LOQ:
1. **Request Correlation**: Automatic generation and propagation of unique request IDs (`X-Request-ID`) across HTTP requests, middleware, and logging contexts.
2. **Structured Logging**: Consistent logging format with UTC timestamps, request IDs, component tags, and sanitized execution timings.
3. **Operational Metrics**: Lightweight in-memory metrics registry tracking API request counts, status distributions, execution latencies, and component states.
4. **Health & Readiness Probes**: Robust liveness (`/health`) and readiness (`/health/ready`) endpoints checking database connectivity, reminder scheduler status, LLM availability, and voice service reachability.
5. **Monitoring API**: Authenticated endpoints (`/api/assistant/monitoring/metrics`) exposing aggregated telemetry.

---

## 2. Architecture & Components

- **`assistant/telemetry.py`**: Provides `contextvars`-backed request correlation ID management (`get_correlation_id()`, `set_correlation_id()`) and the `MetricsRegistry` store for counters and latencies.
- **`api/middleware.py`**: `RequestLoggingMiddleware` injects correlation IDs into requests/responses and records API request metrics and execution durations.
- **`api/monitoring_routes.py`**: Implements `/health`, `/health/ready`, and `/api/assistant/monitoring/metrics`.

---

## 3. API Endpoints

| Endpoint | Method | Description | Auth |
|----------|--------|-------------|------+ |
| `/health` | GET | Liveness probe (process running) | None |
| `/health/ready` | GET | Readiness probe (DB, scheduler, optional dependencies) | None |
| `/api/assistant/monitoring/metrics` | GET | Aggregated operational telemetry metrics | JWT / Dev |

---

## 4. Setup and Testing

Run the test suites using Windows PowerShell from `C:\Users\rishikesh\loq`:

```powershell
# Backend monitoring & telemetry tests
cd backend
python -m pytest tests/test_monitoring.py tests/test_browser_tools.py tests/test_agent_orchestrator.py -q

# Frontend unit tests
cd ../frontend
npm run test:unit -- --run
```

## 5. Security & Privacy Safeguards

- Telemetry strictly excludes raw prompts, passwords, JWT tokens, cookies, or sensitive personal content.
- Monitoring endpoints require authentication.
- Optional service failures (Ollama, voice, browser) do not crash the core application or take down health probes.
