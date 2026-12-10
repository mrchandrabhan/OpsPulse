from prometheus_client import Counter, Gauge, Histogram

SERVICE_UP = Gauge("opspulse_service_up", "1 if the monitored service is up, else 0", ["service"])
SERVICE_LATENCY = Gauge("opspulse_service_latency_ms", "Last health-check latency in ms", ["service"])
CHECKS_TOTAL = Counter("opspulse_checks_total", "Health checks performed", ["service", "result"])
ASSETS_TOTAL = Gauge("opspulse_assets_total", "Inventory assets by type and status", ["asset_type", "status"])
OPEN_INCIDENTS = Gauge("opspulse_open_incidents", "Currently open incidents")
HTTP_REQUESTS = Counter("opspulse_http_requests_total", "HTTP requests", ["method", "path", "status"])
HTTP_LATENCY = Histogram("opspulse_http_request_seconds", "HTTP request latency", ["method", "path"])
