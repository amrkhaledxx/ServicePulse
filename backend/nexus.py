"""Local Nexus UI heartbeat. This module reads a timestamp, never an HTTP URL."""
import os
from pathlib import Path
import time

ROOT = (Path("/run/servicepulse/nexus") if os.getenv("SERVICEPULSE_DOCKER") == "1"
        else Path(__file__).resolve().parents[1] / "runtime" / "nexus")
HEARTBEAT = ROOT / "heartbeat"
MAX_AGE = 15
ADDRESS = "heartbeat://nexus"


def enabled():
    return os.environ.get("SERVICEPULSE_NEXUS") != "0" and (ROOT / "enabled").is_file()


def read_status(*, now=None):
    """A closed app writes zero. A stalled or crashed UI stops advancing the clock."""
    try:
        if HEARTBEAT.is_symlink() or not HEARTBEAT.is_file():
            return "DOWN"
        with HEARTBEAT.open("rb") as stream:
            raw = stream.read(25)
        if not raw.isdigit() or len(raw) > 16:
            return "DOWN"
        timestamp = int(raw) / 1000
    except OSError:
        return "DOWN"
    age = (time.time() if now is None else now) - timestamp
    return "UP" if timestamp > 0 and -3 <= age <= MAX_AGE else "DOWN"


def register_local():
    """The container registers targets in docker/prepare.py. Windows does it here."""
    if os.getenv("SERVICEPULSE_DOCKER") == "1" or not enabled():
        return
    from sqlalchemy.dialects.postgresql import insert
    from backend.database import SessionLocal
    from backend.models import Service
    from backend.targets import TARGETS

    target = TARGETS.get("nexus")
    if target is not None:
        with SessionLocal.begin() as db:
            stmt = insert(Service).values(name=target.name, url=target.url,
                                          is_active=True, check_interval=10)
            db.execute(stmt.on_conflict_do_nothing(index_elements=["name"]))
