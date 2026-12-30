"""Cache keys, fallbacks, response headers and observation windows."""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import select

from tests.support import ApiCase, RedisUnavailable, SessionLocal
from backend import analytics
from backend.models import HealthCheck, Service


class Analytics(ApiCase):
    url = "/monitor/demo/analytics?hours=6"

    async def mode(self, expected, url=None):
        reply = await self.get(url or self.url)
        self.assertEqual(reply.headers["X-Cache"], expected)
        self.assertEqual(reply.headers["Cache-Control"], "no-store")
        return reply.json()

    async def test_cache_hit_skips_recomputation_and_new_check_invalidates(self):
        await self.check("UP")
        with patch.object(analytics, "summarize", wraps=analytics.summarize) as compute:
            first = await self.mode("MISS")
            self.assertEqual(await self.mode("HIT"), first)
            self.assertEqual(compute.call_count, 1)
            await self.check("DOWN")
            next_stats = await self.mode("MISS")
            self.assertEqual(compute.call_count, 2)
        self.assertEqual(next_stats["total_checks"], 2)
        self.assertEqual(next_stats["current_status"], "DOWN")
        self.assertEqual(next_stats["check_success_percent"], 50)
        self.assertEqual(next_stats["avg_response_ms"], 3.0)

    async def test_cache_expiry_and_independent_windows(self):
        await self.mode("MISS")
        await self.mode("MISS", self.url.replace("demo", "techstore"))
        await self.mode("MISS", self.url.replace("=6", "=24"))
        self.cache.now += 4
        await self.mode("HIT")
        self.cache.now += 1
        await self.mode("MISS")

    async def test_redis_offline_falls_back_then_recovers(self):
        await self.check("UP")
        self.cache.online = False
        self.assertEqual((await self.mode("BYPASS"))["total_checks"], 1)
        status = (await self.get("/monitor/cache/status")).json()
        self.assertEqual((status["redis"], status["bypasses"]), ("OFFLINE", 1))
        self.cache.online = True
        self.assertEqual((await self.get("/monitor/cache/status")).json()["redis"], "CONNECTED")
        await self.mode("MISS")
        await self.mode("HIT")

    async def test_cache_write_failure_returns_full_result(self):
        with patch.object(self.cache, "set", side_effect=RedisUnavailable("write failed")):
            self.assertEqual((await self.mode("BYPASS"))["service"], "DemoAPI")

    async def test_invalid_cache_payload_is_replaced(self):
        with patch.object(self.cache, "get", return_value="{"):
            first = await self.mode("MISS")
        self.assertEqual(await self.mode("HIT"), first)

    async def test_empty_window_is_unknown(self):
        data = await self.mode("MISS")
        self.assertEqual(data["current_status"], "UNKNOWN")
        self.assertIsNone(data["uptime_percent"])
        self.assertIsNone(data["avg_response_ms"])
        self.assertEqual(data["coverage_percent"], 0)

    async def test_invalid_time_ranges_rejected(self):
        for hours in ("0", "169", "abc"):
            await self.get("/monitor/demo/analytics?hours=" + hours, 422)

    async def test_monitor_gap_is_excluded_from_uptime(self):
        end = datetime(2026, 1, 2, tzinfo=timezone.utc)
        with SessionLocal.begin() as db:
            service = db.scalar(select(Service).where(Service.name == "DemoAPI"))
            for seconds, state in [(110, "UP"), (100, "DOWN"), (90, "UP"), (0, "UP")]:
                db.add(HealthCheck(service_id=service.id, status=state,
                                   checked_at=end-timedelta(seconds=seconds)))
            db.flush()
            data = analytics.summarize(db, service, 1, end)
        self.assertEqual(data["monitored_seconds"], 20)
        self.assertEqual(data["observed_downtime_seconds"], 10)
        self.assertEqual(data["uptime_percent"], 50)
        self.assertEqual(data["check_success_percent"], 75)
        self.assertAlmostEqual(data["coverage_percent"], 0.56)
