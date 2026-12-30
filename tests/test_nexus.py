"""The desktop heartbeat must not become an HTTP request or a latency measurement."""
from pathlib import Path
import tempfile
from unittest.mock import patch

from tests.support import ApiCase, SessionLocal, TARGETS
from backend import nexus
from backend.models import Service
from backend.targets import NEXUS


class NexusHeartbeat(ApiCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.beat = Path(tmp.name) / "heartbeat"
        for change in (patch.object(nexus, "HEARTBEAT", self.beat), patch.dict(TARGETS, nexus=NEXUS)):
            change.start()
            self.addCleanup(change.stop)
        with SessionLocal.begin() as db:
            db.add(Service(name=NEXUS.name, url=NEXUS.url, check_interval=10, is_active=True))

    async def test_fresh_and_stalled_ui(self):
        self.beat.write_bytes(b"100000")
        self.assertEqual(nexus.read_status(now=115), "UP")
        self.assertEqual(nexus.read_status(now=115.01), "DOWN")
        self.assertEqual(nexus.read_status(now=90), "DOWN")

    async def test_stopped_missing_and_invalid_signal(self):
        self.assertEqual(nexus.read_status(), "DOWN")
        for value in (b"0", b"", b"invalid", b"1" * 32):
            self.beat.write_bytes(value)
            self.assertEqual(nexus.read_status(), "DOWN")

    async def test_local_only_probe(self):
        from backend.monitor import read_target
        with patch.object(nexus, "read_status", return_value="UP"):
            self.assertEqual(read_target(NEXUS), ("UP", None, None))
        self.probe.assert_not_called()

    async def test_outage_and_recovery(self):
        with patch.object(nexus, "read_status", side_effect=["UP", "DOWN", "DOWN", "UP"]):
            for expected in ["UP", "DOWN", "DOWN", "UP"]:
                result = (await self.get("/monitor/nexus")).json()
                self.assertEqual(result["status"], expected)
                self.assertIsNone(result["response_time_ms"])
                self.assertIsNone(result["status_code"])
        self.probe.assert_not_called()
        incidents = (await self.get("/monitor/nexus/incidents")).json()
        self.assertEqual([i["status"] for i in incidents], ["RESOLVED"])
        alerts = (await self.get("/monitor/alerts?service=nexus")).json()["alerts"]
        self.assertEqual([a["type"] for a in alerts], ["RECOVERED", "DOWN"])
        stats = (await self.get("/monitor/nexus/analytics")).json()
        self.assertEqual(stats["failed_checks"], 2)
        self.assertIsNone(stats["avg_response_ms"])
        self.assertEqual((await self.get("/monitor/demo/history")).json(), [])

    async def test_optional_target(self):
        with patch.object(nexus, "ROOT", self.beat.parent), patch.dict("os.environ", SERVICEPULSE_NEXUS="1"):
            self.assertFalse(nexus.enabled())
            (self.beat.parent / "enabled").touch()
            self.assertTrue(nexus.enabled())
