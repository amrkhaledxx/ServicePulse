"""Service isolation, incident lifecycle, alert transitions and API behaviour."""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import select

from backend.models import HealthCheck, Service
from tests.support import ApiCase, SessionLocal


class Monitoring(ApiCase):
    async def test_seven_failures_one_incident_then_recovery(self):
        await self.check("UP", "techstore")
        await self.check("UP")
        first = await self.check("DOWN")
        for _ in range(6):
            await self.check("DOWN")
        path = "/monitor/demo/incidents"
        opened = (await self.get(path)).json()
        self.assertEqual(len(opened), 1)
        self.assertEqual(opened[0]["status"], "OPEN")
        self.assertIsNone(opened[0]["resolved_at"])
        self.assertEqual(opened[0]["started_at"][:19], first["checked_at"][:19])
        states = (await self.get("/monitor/services")).json()
        self.assertEqual({s["slug"]: s["status"] for s in states},
                         {"techstore": "UP", "demo": "DOWN"})
        await self.check("UP")
        await self.check("UP")
        closed = (await self.get(path)).json()
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["id"], opened[0]["id"])
        self.assertEqual(closed[0]["status"], "RESOLVED")
        self.assertIsNotNone(closed[0]["resolved_at"])
        self.assertGreaterEqual(closed[0]["duration_seconds"], 0)
        stats = (await self.get("/monitor/demo/analytics")).json()
        self.assertEqual((stats["failed_checks"], stats["incidents_count"], stats["open_incidents"]),
                         (7, 1, 0))
        self.assertEqual((await self.get("/monitor/techstore/incidents")).json(), [])
        alerts = (await self.get("/monitor/alerts?service=demo")).json()["alerts"]
        self.assertEqual([a["type"] for a in alerts], ["RECOVERED", "DOWN"])

    async def test_second_outage_opens_a_new_incident(self):
        for status in ("TIMEOUT", "DOWN", "UP", "DOWN"):
            await self.check(status)
        rows = (await self.get("/monitor/demo/incidents")).json()
        self.assertEqual([(i["status"], i["reason"]) for i in rows],
                         [("OPEN", "DOWN"), ("RESOLVED", "TIMEOUT")])

    async def test_slow_alert_only_on_threshold_crossing(self):
        for ms in (500, 501, 600, 20, 510):
            await self.check("UP", ms=ms)
        rows = (await self.get("/monitor/alerts?service=demo")).json()["alerts"]
        self.assertEqual([a["type"] for a in rows], ["SLOW", "SLOW"])
        self.assertEqual((await self.get("/monitor/alerts?service=techstore")).json()["alerts"], [])

    async def test_alert_storage_failure_does_not_lose_check(self):
        with patch("backend.alerts.prepare_alerts", return_value=False):
            result = await self.check("DOWN")
        history = (await self.get("/monitor/demo/history")).json()
        self.assertEqual(history[0]["check_id"], result["check_id"])

    async def test_unknown_and_disabled_services_do_not_probe(self):
        await self.get("/monitor/missing", 404)
        with SessionLocal.begin() as db:
            db.scalar(select(Service).where(Service.name == "DemoAPI")).is_active = False
        await self.get("/monitor/demo", 409)
        self.probe.assert_not_called()

    async def test_read_endpoints_do_not_create_checks(self):
        for path in ("services", "demo/history", "demo/incidents", "demo/analytics", "alerts"):
            await self.get("/monitor/" + path)
        self.probe.assert_not_called()
        self.assertEqual((await self.get("/monitor/demo/history")).json(), [])

    async def test_history_is_limited_and_newest_first(self):
        with SessionLocal.begin() as db:
            svc = db.scalar(select(Service).where(Service.name == "DemoAPI"))
            now = datetime.now(timezone.utc)
            for i in range(24):
                db.add(HealthCheck(service_id=svc.id, status="UP", status_code=200,
                                   response_time_ms=i, checked_at=now-timedelta(seconds=25-i)))
        history = (await self.get("/monitor/demo/history")).json()
        self.assertEqual([c["response_time_ms"] for c in history], list(range(23, 3, -1)))

    async def test_dashboard_and_health(self):
        self.assertEqual((await self.get("/health")).json()["status"], "Healthy")
        self.assertIn("ServicePulse", (await self.get("/dashboard")).text)
        for ext in ("js", "css"):
            self.assertGreater(len((await self.get("/dashboard/ui." + ext)).content), 100)
