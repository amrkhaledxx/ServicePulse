"""One GitHub Actions integration check, using disposable service containers."""
import asyncio
import os
from unittest.mock import patch

import httpx
from redis import Redis
from sqlalchemy import URL, create_engine

from tests.support import SessionLocal, app, monitor, register_targets, stats_cache
from backend.models import Base


async def exercise():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://127.0.0.1", trust_env=False) as client:
        async def get(path):
            response = await client.get("/monitor/" + path)
            response.raise_for_status()
            return response

        events = [("UP", 200, 4.0), ("DOWN", None, None), ("DOWN", None, None),
                  ("UP", 200, 8.0), ("DOWN", None, None)]
        with patch.object(monitor, "probe", side_effect=events):
            await get("demo")
            initial = await get("demo/analytics")
            repeat = await get("demo/analytics")
            if (initial.headers["X-Cache"], repeat.headers["X-Cache"]) != ("MISS", "HIT"):
                raise AssertionError("Unexpected cache behaviour")
            await get("demo")
            updated = await get("demo/analytics")
            if updated.headers["X-Cache"] != "MISS" or updated.json()["current_status"] != "DOWN":
                raise AssertionError("A new check must invalidate the old result")
            await get("demo")
            await get("demo")
            await get("demo")
            rows = (await get("demo/incidents")).json()
            if [row["status"] for row in rows] != ["OPEN", "RESOLVED"]:
                raise AssertionError("Incorrect PostgreSQL incident lifecycle")
            alerts = (await get("alerts?service=demo")).json()["alerts"]
            if [row["type"] for row in alerts] != ["DOWN", "RECOVERED", "DOWN"]:
                raise AssertionError("Unexpected alert history")


def main():
    if os.getenv("GITHUB_ACTIONS") != "true" or not os.getenv("PULSE_TEST_PASSWORD"):
        raise SystemExit("This check only runs in the disposable GitHub Actions job.")
    url = URL.create("postgresql+psycopg", username="pulse_test", database="pulse_test",
                     host="pg-test", port=5432, password=os.environ["PULSE_TEST_PASSWORD"])
    engine = create_engine(url, connect_args={"connect_timeout": 5})
    cache = Redis(host="redis-test", decode_responses=True, socket_timeout=3,
                  socket_connect_timeout=3)
    try:
        Base.metadata.create_all(engine, checkfirst=False)
        SessionLocal.configure(bind=engine)
        register_targets()
        cache.ping()
        with patch.object(stats_cache, "_client", cache):
            asyncio.run(exercise())
        print("PostgreSQL and Redis integration passed.")
    finally:
        cache.close()
        engine.dispose()


if __name__ == "__main__":
    main()
