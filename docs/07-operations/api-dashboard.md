# API speed dashboard

**Grafana Cloud → Dashboards → Missing Table → "Missing Table - API Metrics"**
(uid `missing-table-api-metrics`). The JSON is committed at
[`grafana/missing-table-api-metrics.json`](grafana/missing-table-api-metrics.json).

Use it to see whether a performance change worked (epic *MT — Performance*) and where the
backend's time goes.

## What it shows

| Row | Panels | Source |
|---|---|---|
| Overview | requests, rate, error rate, p50 / p95 / p99 | Prometheus |
| Request Traffic | rate by status, rate by endpoint (the LIVE and admin-badge polls show up as their own lines) | Prometheus |
| Latency | percentiles over time, p95 by endpoint | Prometheus |
| Top Endpoints | top 10 by count, top 10 slowest by p95 | Prometheus |
| Errors | 5xx over time, 5xx by endpoint | Prometheus |
| Server time and slow requests | total server time per endpoint, time busy per endpoint over time, every request over 1 s | Prometheus + Loki (SB-2287) |

The endpoint dropdown filters the per-endpoint panels.

## The queries

Prometheus (`grafanacloud-prom`) has `http_requests_total` and
`http_request_duration_seconds` labelled by `handler`, the route template
(`/api/matches/{match_id}`), from `metrics_config.py`.

```promql
# Where the time goes over the dashboard's range
topk(15, sum by (handler) (increase(http_request_duration_seconds_sum{namespace="missing-table", handler!~"/mcp.*"}[$__range])))

# p95 per endpoint
histogram_quantile(0.95, sum by (handler, le) (rate(http_request_duration_seconds_bucket{namespace="missing-table"}[5m])))
```

Loki (`grafanacloud-logs`) has the access log, one `http_request` line per request from
`middleware/trace_middleware.py`: `method`, `path`, `status`, `duration_ms`, `response_ms`,
`request_id`.

```logql
# Every request over 1 s, with its request id
{namespace="missing-table",container="backend"} |= "http_request" | json
  | path != "/" | duration_ms > 1000

# One request's whole story
{namespace="missing-table",container="backend"} |= "<request_id>"
```

## mt-mcp is excluded from server time

`/mcp` (mt-mcp) holds streaming connections open for minutes, and the mounted app logs
them as `POST /`. Counted as server time they top every list (about 5,500 s a day in
December 2026) while doing almost no work, so the server-time and slow-request panels
leave them out. mt-mcp has its own dashboard, "Missing Table - mt-mcp".

## Changing the dashboard

Edit it in Grafana, then export the JSON (Share → Export, without "externally") over the
committed file so the repo keeps up with it.
