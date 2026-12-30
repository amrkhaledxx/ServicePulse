# ServicePulse

ServicePulse checks two FastAPI services and an optional Nexus AI desktop heartbeat every 10 seconds and shows their health on a live English and Arabic dashboard. It keeps a history of each check, groups repeated failures into a single incident and records when the service recovers.

In a Docker recovery drill, seven consecutive DemoAPI checks failed while TechStore stayed online. ServicePulse opened one incident and closed it on the first successful check. The [regression test](tests/test_monitoring.py) reproduces that sequence without taking a service offline.

## How it works

```mermaid
flowchart LR
    T["TechStore"] -->|HTTP response| M["FastAPI monitor"]
    D["DemoAPI"] -->|HTTP response| M
    M -->|Checks, incidents, alerts| P[(PostgreSQL)]
    M <-->|5 second cache| R[(Redis)]
    M -->|WebSocket events and HTTP data| UI["Dashboard"]
```

- The monitor checks the HTTP status and expected JSON fields. It distinguishes timeouts, connection failures and unexpected responses.
- A new check changes the analytics cache key. If Redis is unavailable, statistics are calculated from PostgreSQL.
- The dashboard uses WebSocket notifications and falls back to polling. Select a service and a time range to review recent changes.
- Slow responses raise an alert when latency crosses 500 ms. A continued outage does not generate a fresh alert on every check.

## Run locally

Use Docker Desktop with Linux containers, Git and Python 3.11 or newer. The Compose build uses [TechStore](https://github.com/amrkhaledxx/TechStore) as a second build context. Clone both projects into the same parent directory. If they are already side by side, skip both clone commands.

```powershell
git clone https://github.com/amrkhaledxx/TechStore.git TechStore
git clone https://github.com/amrkhaledxx/ServicePulse.git ServicePulse
cd ServicePulse
python docker/create_secrets.py
docker compose up -d --build --wait --wait-timeout 180
python docker/verify.py
```

Open the [dashboard](http://127.0.0.1:18001/dashboard) or explore the [API](http://127.0.0.1:18001/docs). The verifier checks both target services and confirms a Redis cache hit. Sample product photos are optional. TechStore uses its built-in illustrations when they are absent.

The Compose deployment has its own monitoring history and store database. Keep the generated files under `docker/.secrets` private and retain them between runs. Use `docker compose stop` to pause the stack. See [Docker setup](docker/README.md) for ports and troubleshooting.

## Reproduce an outage

With the dashboard open, run these commands in the ServicePulse directory. The demo service pauses for 25 seconds. TechStore stays available.

```powershell
docker compose stop demo
try {
    Start-Sleep -Seconds 25
} finally {
    docker compose start demo
}
```

Watch DemoAPI change from UP to DOWN and back to UP. In the Incidents tab, check that the same incident changes from OPEN to RESOLVED. The exact check count depends on when you stopped the container.

## Optional Nexus AI desktop monitoring

The Windows integration samples the Qt event loop, independently of the HTTP endpoints. See [Nexus setup](integrations/README.md). A responsive window does not guarantee that inference, voice or another subsystem works. Nexus contributes uptime, history, alerts and incidents. The HTTP latency chart only includes network probes.

## Read the metrics

| Metric | Interpretation |
| --- | --- |
| Check success | Successful checks divided by total checks. |
| Observed uptime | Time spent UP divided by monitored time. A gap longer than two check intervals is excluded. |
| Coverage | Fraction of the selected time window actually observed. |
| Response time | Time in milliseconds for the most recent measured responses. |

For example, 100% observed uptime at 5% coverage means every observed interval was healthy. The other 95% of the window is unknown.

## API examples

| Route | Purpose |
| --- | --- |
| `GET /monitor/services` | Latest recorded state for each target |
| `GET /monitor/demo/history` | Last 20 checks, newest first |
| `GET /monitor/demo/incidents` | Open and resolved outages |
| `GET /monitor/techstore/analytics?hours=24` | Time-weighted metrics and coverage |
| `GET /monitor/alerts?service=demo` | Alert transitions for DemoAPI |
| `GET /monitor/cache/status` | Redis connection and per-process counters |
| `WS /ws/live` | Dashboard updates after checks commit |

## Tests

From the repository root with a Python 3.13 virtual environment active, run the 25 offline tests.

```powershell
python -m pip install -r docker/pulse-requirements.txt
python -m unittest discover -s tests -t . -v
```

The [test suite](tests/README.md) uses an isolated SQLite database, controlled service responses and an in-memory cache. The [GitHub Actions workflow](.github/workflows/servicepulse.yml) also exercises PostgreSQL and Redis with temporary service containers.

## Scope

This is a local monitoring project. Keep the dashboard on loopback. The API has no authentication, and the scheduler runs inside one Uvicorn worker. Running multiple workers would duplicate scheduled checks.
