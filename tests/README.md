# ServicePulse tests

From the ServicePulse project root, use the existing virtual environment.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
```

For the exact DemoAPI outage scenario, run one test.

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_monitoring.Monitoring.test_seven_failures_one_incident_then_recovery -v
```

The offline suite uses the production FastAPI routes, an in-memory SQLite database, a simulated Redis clock and stubbed HTTP probes. Each API test starts with two fresh service records. The scheduler stays off. The tests leave Windows and Docker history untouched. A fresh environment needs Python 3.13 and the packages in docker/pulse-requirements.txt.

The workflow runs the offline suite and an extra integration check with isolated PostgreSQL 18 and Redis 8 services. It relies on the repository's backend, frontend and docker/pulse-requirements.txt. It needs no TechStore checkout, local credentials or Windows services. The extra check exercises PostgreSQL constraints and Redis caching while controlling probe outcomes.

Before publishing, keep .env, docker/.secrets, virtual environments, backups and generated files out of Git. Review staged changes before pushing. Installing the workflow locally does not publish anything.
