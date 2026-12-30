"""Read-only smoke checks against the Compose ports, using only the standard library."""
import json
import time
import urllib.request
from urllib.error import URLError

client = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def read(path, port=18001):
    with client.open(f"http://127.0.0.1:{port}/{path}", timeout=5) as response:
        raw = response.read()
        if path == "dashboard":
            if b"ServicePulse" not in raw:
                raise ValueError("Unexpected dashboard")
            return None, None
        return json.loads(raw), response.headers.get("X-Cache")


def verify():
    deadline = time.monotonic() + 50
    error = "No response"
    while time.monotonic() < deadline:
        try:
            services, _ = read("monitor/services")
            state = {s["slug"]: s["status"] for s in services}
            if any(state.get(slug) != "UP" for slug in ("techstore", "demo")):
                raise ValueError(f"Waiting for checks: {state}")
            read("dashboard")
            store, _ = read("", 18000)
            demo, _ = read("health", 18002)
            if store.get("status") != "Running" or demo.get("status") != "ok":
                raise ValueError("Unexpected response from a target")
            modes = [read("monitor/demo/analytics?hours=6")[1] for _ in range(3)]
            status, _ = read("monitor/cache/status")
            if "HIT" not in modes or status.get("redis") != "CONNECTED":
                raise ValueError(f"Cache not ready: {modes}")
            print("TechStore UP | DemoAPI UP | Redis CONNECTED |", *modes)
            print("Dashboard: http://127.0.0.1:18001/dashboard")
            return
        except (OSError, URLError, ValueError, KeyError) as exc:
            error = str(exc)
        time.sleep(2)
    raise SystemExit(f"Check failed: {error}. Run docker compose ps and docker compose logs --tail 30.")


if __name__ == "__main__":
    verify()
