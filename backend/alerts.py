"""An alert is a transition, not a copy of every failed health check."""
import logging
import math
import os
from threading import Lock

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, select

from backend import desktop
from backend.database import SessionLocal
from backend.models import Base, HealthCheck, Service
from backend.targets import TARGETS

router = APIRouter(tags=["Alerts"])
log = logging.getLogger("uvicorn.error")
_ready = False
_setup = Lock()


def threshold():
    try:
        value = float(os.getenv("SERVICEPULSE_SLOW_MS", "500"))
        if math.isfinite(value) and value > 0:
            return value
    except ValueError:
        pass
    log.warning("Invalid SERVICEPULSE_SLOW_MS. Using 500 ms.")
    return 500.0


SLOW_MS = threshold()


class ServiceAlert(Base):
    __tablename__ = "service_alerts"
    id = Column(Integer, primary_key=True)
    service_id = Column(Integer, ForeignKey("services.id"), nullable=False, index=True)
    check_id = Column(Integer, ForeignKey("health_checks.id"), nullable=False)
    kind = Column(String(20), nullable=False)
    message = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (UniqueConstraint("check_id", "kind"),)


def ensure_table():
    global _ready
    with _setup:
        if not _ready:
            with SessionLocal.begin() as db:
                ServiceAlert.__table__.create(bind=db.connection(), checkfirst=True)
            _ready = True


def prepare_alerts():
    try:
        ensure_table()
        return True
    except Exception as exc:
        log.warning("Alert storage unavailable (%s). Monitoring continues.", type(exc).__name__)
        return False


def slow(check):
    return (check is not None and check.status == "UP" and
            check.response_time_ms is not None and check.response_time_ms > SLOW_MS)


def transitions(previous, current):
    if current.status != "UP":
        if previous is None or previous.status == "UP":
            yield "DOWN", f"Service unavailable ({current.status})."
        return
    if previous is not None and previous.status != "UP":
        yield "RECOVERED", "Service is back online."
    if slow(current) and not slow(previous):
        yield "SLOW", f"Response time {current.response_time_ms:.2f} ms exceeds {SLOW_MS:g} ms."


def save_alerts(db, check, name):
    """save_check already holds the PostgreSQL row lock for this service."""
    try:
        with db.begin_nested():
            previous = db.scalar(
                select(HealthCheck).where(
                    HealthCheck.service_id == check.service_id,
                    HealthCheck.id < check.id,
                ).order_by(HealthCheck.id.desc()).limit(1)
            )
            events = []
            for kind, message in transitions(previous, check):
                db.add(ServiceAlert(
                    service_id=check.service_id, check_id=check.id, kind=kind,
                    message=message, created_at=check.checked_at,
                ))
                events.append((kind, name, message))
        return events
    except Exception:
        log.exception("Alert storage failed. Keeping the health check.")
        return []


@router.get("/alerts")
def alert_history(service: str | None = None, limit: int = Query(30, ge=1, le=200)):
    """Return recent events, optionally filtered by the service slug."""
    if service is not None and service not in TARGETS:
        raise HTTPException(404, "Unknown service")
    ensure_table()
    stmt = select(ServiceAlert, Service.name).join(
        Service, Service.id == ServiceAlert.service_id
    )
    if service is not None:
        stmt = stmt.where(Service.name == TARGETS[service].name)
    with SessionLocal() as db:
        rows = db.execute(stmt.order_by(ServiceAlert.id.desc()).limit(limit))
        return {
            "slow_threshold_ms": SLOW_MS,
            "desktop_enabled": desktop.enabled(),
            "alerts": [
                {"id": a.id, "service": name, "type": a.kind, "message": a.message,
                 "check_id": a.check_id, "created_at": a.created_at}
                for a, name in rows
            ],
        }
