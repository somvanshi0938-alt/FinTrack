"""Prometheus metrics definitions for FinTrackK API, CSV processing, and ML inference."""

from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

HTTP_REQUESTS_TOTAL = Counter(
    "fintrackk_http_requests_total",
    "Total HTTP requests handled by FinTrackK API",
    ["method", "path", "status"],
)

HTTP_REQUEST_DURATION = Histogram(
    "fintrackk_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

ML_INFERENCE_DURATION = Histogram(
    "fintrackk_ml_inference_duration_seconds",
    "ML categorization inference latency in seconds",
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5),
)

CSV_PROCESSING_DURATION = Histogram(
    "fintrackk_csv_processing_duration_seconds",
    "CSV statement ingestion latency in seconds",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

BACKGROUND_JOB_FAILURES = Counter(
    "fintrackk_background_job_failures_total",
    "Total background job execution failures",
    ["job_name"],
)

ACTIVE_DB_CONNECTIONS = Gauge(
    "fintrackk_db_health",
    "Database health status (1=healthy, 0=unhealthy)",
)


def metrics_payload() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
