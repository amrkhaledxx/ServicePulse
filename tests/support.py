"""Isolated API harness. Never load backend/.env or run the scheduler."""
from collections import Counter
from contextlib import ExitStack
import os
import unittest
from unittest.mock import patch

import httpx
from redis.exceptions import ConnectionError as RedisUnavailable
from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.pool import StaticPool

# Prevent the production database URL from ever being used in this process.
with patch.dict(os.environ, SERVICEPULSE_DOCKER="0", SERVICEPULSE_NEXUS="0", SERVICEPULSE_SLOW_MS="500"), \
        patch("dotenv.dotenv_values", return_value={"DB_PASSWORD": "unused"}), \
        patch("sqlalchemy.create_engine", return_value=None):
    from backend.main import app
    from backend import alerts, desktop, monitor, stats_cache
    from backend.database import SessionLocal
    from backend.models import Base, Service
    from backend.targets import TARGETS


class MemoryCache:
    """Controlled clock for GET/SET/expiry. No network calls."""
    def __init__(self):
        self.entries = {}
        self.now = 0
        self.online = True

    def ping(self):
        if not self.online:
            raise RedisUnavailable("offline in test")
        return True

    def get(self, key):
        self.ping()
        value, expires = self.entries.get(key, (None, 0))
        return value if expires > self.now else None

    def set(self, key, value, ex):
        self.ping()
        self.entries[key] = value, self.now + ex
        return True


def memory_database():
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def foreign_keys(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys = ON")

    metadata = MetaData()
    for table in Base.metadata.sorted_tables:
        table.to_metadata(metadata)
    # Mirror the Postgres partial index on open incidents in the SQLite fixture.
    for index in metadata.tables["incidents"].indexes:
        if index.name == "unique_open_incident":
            index.dialect_options["sqlite"]["where"] = metadata.tables["incidents"].c.resolved_at.is_(None)
    metadata.create_all(engine)
    return engine


def register_targets():
    with SessionLocal.begin() as db:
        for target in TARGETS.values():
            db.add(Service(name=target.name, url=target.url, check_interval=10, is_active=True))


class ApiCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        engine = memory_database()
        stack.callback(engine.dispose)
        SessionLocal.configure(bind=engine)
        stack.callback(SessionLocal.configure, bind=None)
        register_targets()
        self.cache = MemoryCache()
        stack.enter_context(patch.object(alerts, "_ready", False))
        stack.enter_context(patch.object(stats_cache, "_client", self.cache))
        stack.enter_context(patch.object(stats_cache, "_counts", Counter()))
        stack.enter_context(patch.object(stats_cache, "_retry_at", 0.0))
        stack.enter_context(patch.object(desktop, "publish"))
        stack.enter_context(patch.object(desktop, "enabled", return_value=False))
        self.probe = stack.enter_context(patch.object(monitor, "probe",
                                        side_effect=AssertionError("Unexpected probe")))
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                        base_url="http://127.0.0.1:8001", trust_env=False)
        self.addAsyncCleanup(self.client.aclose)

    async def get(self, path, status=200):
        response = await self.client.get(path)
        self.assertEqual(response.status_code, status, response.text[:240])
        return response

    async def check(self, status, slug="demo", ms=3.0):
        self.probe.side_effect = None
        self.probe.return_value = (status, 200 if status == "UP" else None,
                                   ms if status == "UP" else None)
        response = await self.get("/monitor/" + slug)
        self.assertEqual(response.json()["status"], status)
        return response.json()
