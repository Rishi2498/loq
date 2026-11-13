# Phase 8 — Operational Monitoring & Telemetry Audit

This audit document examines LOQ's existing logging, health checks, audit records, metrics, and operational monitoring infrastructure prior to implementing Phase 8.

## 1. Existing Infrastructure Audit

### A. Logging
- **`utils/logger.py`**: Centralized `LoggerService` configured under root logger `LoqAI` with console and file (`logs/system.log`) handlers, UTF-8 encoding, and structured formatting.
- **`api/middleware.py`**: `RequestLoggingMiddleware` providing basic HTTP method, path, status code, and timing logs.
- **Limitation**: Lacks standardized structured JSON logs, request correlation IDs, and unified operational event tracking across LLM calls, tool executions, agent plans, browser tasks, and voice pipelines.

### B. Health Checks
- **`api/server.py`**: Basic `/health` endpoint returning `{"status": "healthy", "service": "LoqAI API"}`.
- **`api/voice.py`**: `/voice/health` endpoint probing STT and TTS service reachability.
- **Limitation**: Lacks comprehensive readiness checks for database connectivity, LLM provider availability (Ollama), scheduler status, browser automation readiness, and component-level status reporting.

### C. Audit Records
- **`assistant/tools/registry.py`**: Records tool executions, arguments, results, permissions, and approval statuses in the assistant database.
- **Limitation**: Audit logs are currently tied strictly to tool calls rather than a unified telemetry pipeline encompassing requests, agent plans, LLM calls, and system errors.

### D. Metrics
- **Current State**: No lightweight operational metrics collection or performance tracking (request counts, latencies, LLM token usage, failure counts) exists.

---

## 2. Missing Operational Visibility

1. **Request Correlation**: No request ID generation or propagation across HTTP requests, agent plans, subtasks, and tool executions.
2. **Operational Metrics**: Absence of counters and latency histograms for API requests, LLM provider calls, agent executions, browser tasks, and voice processing.
3. **Robust Health & Readiness**: Lack of liveness vs. readiness separation and component dependency health checks.
4. **Monitoring API & UI**: No administrative or user-scoped telemetry endpoints or frontend status dashboard for monitoring component health, recent errors, and execution metrics.

---

## 3. Minimal Proposed Architecture (Phase 8)

1. **Structured Logging & Correlation**: Extend request logging middleware and loggers to inject request correlation IDs (`X-Request-ID`), UTC timestamps, component tags, and sanitized execution durations.
2. **Lightweight Metrics**: Implement an in-memory metrics registry tracking API request counts/latencies, LLM success/failure/latency, agent plan states, browser success/timeouts, voice processing, and reminder scheduler deliveries.
3. **Comprehensive Health Endpoints**: Enhance `/health` (liveness) and add `/health/ready` (readiness checking DB, Ollama, voice, browser).
4. **Monitoring API**: Add authenticated endpoints under `/api/assistant/monitoring/` providing aggregated metrics and recent system status.
5. **Frontend Monitoring Dashboard**: Add a clean monitoring status card/panel in the UI displaying backend, database, LLM, browser, voice, and scheduler health alongside recent metrics.
