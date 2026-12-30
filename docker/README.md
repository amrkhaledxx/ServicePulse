# ServicePulse on Docker Desktop

This setup runs ServicePulse, DemoAPI, the real TechStore application, Redis and PostgreSQL in a separate Compose project named `servicepulse-lab`. The two projects must be sibling folders named `ServicePulse` and `TechStore`. Docker Desktop must be running in Linux containers mode. Run commands from the ServicePulse folder.

## First start

If you used the Step 19 installer with `up`, it already performed these steps. If you cloned the configured repository, install Python 3.11 or later for the helper scripts and run these commands once.

```powershell
python docker/create_secrets.py
docker compose up -d --build --wait --wait-timeout 180
python docker/verify.py
```

The first build downloads base images and Python packages. For a later start without code changes, run `docker compose up -d --wait`. Rebuild after changing Python or frontend files. The TechStore build uses a named BuildKit context and copies the specified source files, admin assets and sample photos from the sibling project.

| Component | Local address |
| --- | --- |
| Dashboard | http://127.0.0.1:18001/dashboard |
| Service states | http://127.0.0.1:18001/monitor/services |
| Redis counters | http://127.0.0.1:18001/monitor/cache/status |
| ServicePulse API | http://127.0.0.1:18001/docs |
| TechStore | http://127.0.0.1:18000/ |
| DemoAPI | http://127.0.0.1:18002/health |

The Compose deployment starts with new databases, sample store products and an empty monitoring history. Existing Windows data and user accounts stay in the host installation. The monitor probes the container services over Compose DNS. Windows desktop popups are disabled in Linux. Dashboard alerts and live updates remain available. Keep one API worker to prevent duplicate scheduled checks.

PostgreSQL 18 uses a named volume at `/var/lib/postgresql`. The first boot initializes two databases with distinct application logins. The server and Redis have no published host ports. Preserve the generated files in `docker/.secrets` alongside the volume. They are local credentials and should stay private. Never upload them or any .env file. Recreating these files does not reset existing database passwords.

## Try a recovery

After both services are up, run this in a separate terminal. It affects only the demo container in this Compose project.

```powershell
docker compose stop demo
Start-Sleep -Seconds 25
docker compose start demo
Start-Sleep -Seconds 15
python docker/verify.py
```

Look for an incident marked RESOLVED in the Docker dashboard. The Windows dashboard uses different monitors.

## Troubleshooting and stopping

```powershell
docker compose ps -a
docker compose logs --tail 30 postgres api techstore demo redis
docker compose stop
```

Stop preserves volumes and credentials. Avoid removing the volumes if you want to keep monitoring history and store records. If an application fails its health check on the first launch, check that service's logs before retrying the startup command. Run the verification script against the published ports after startup.

## References

- [Compose service readiness](https://docs.docker.com/compose/how-tos/startup-order/)
- [Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/)
- [PostgreSQL image layout](https://github.com/docker-library/docs/blob/master/postgres/README.md)
