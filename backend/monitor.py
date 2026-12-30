"""Manual checks and read-only history for the local services."""
from datetime import datetime, timezone
from time import perf_counter

import httpx
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from backend import alerts, desktop, live, nexus
from backend.database import SessionLocal
from backend.incidents import router as incidents_router, save_check
from backend.models import HealthCheck, Service
from backend.targets import TARGETS, get_service

router = APIRouter(prefix="/monitor", tags=["Monitoring"])


router.include_router(alerts.router)


def probe(target):
    try:
        with httpx.Client(timeout=5.0, trust_env=False, follow_redirects=False) as client:
            start = perf_counter()
            response = client.get(target.url)
            elapsed = round((perf_counter() - start) * 1000, 2)
    except httpx.TimeoutException:
        return "TIMEOUT", None, None
    except httpx.RequestError:
        return "DOWN", None, None

    try:
        data = response.json()
    except ValueError:
        data = {}
    healthy = (
        response.status_code == 200
        and isinstance(data, dict)
        and all(data.get(key) == val for key, val in target.expected.items())
    )
    return ("UP" if healthy else "UNHEALTHY"), response.status_code, elapsed


def record(row):
    return {
        "check_id": row.id,
        "status": row.status,
        "status_code": row.status_code,
        "response_time_ms": row.response_time_ms,
        "checked_at": row.checked_at.isoformat(),
    }


def read_target(target):
    if target.url == nexus.ADDRESS:
        return nexus.read_status(), None, None
    return probe(target)


def check_service(slug):
    with SessionLocal() as db:
        service = get_service(db, slug)
        target = TARGETS[slug]
        if not service.is_active:
            raise HTTPException(409, "Monitoring is disabled")
        if service.url != target.url:
            raise HTTPException(409, "Stored address differs from the local configuration")
        service_id = service.id

    # Release the SQL connection before the network request.
    status, code, ms = read_target(target)
    ready = alerts.prepare_alerts()
    with SessionLocal.begin() as db:
        check = HealthCheck(service_id=service_id, status=status,
                            status_code=code, response_time_ms=ms)
        save_check(db, check)
        events = alerts.save_alerts(db, check, target.name) if ready else []
        result = {"service": target.name, "url": target.url, **record(check)}
    live.publish(result)
    desktop.publish(events)
    return result


def check_techstore():
    return check_service("techstore")


@router.get("/services")
def list_services():
    """Return cached state only. Opening the list never triggers a new probe."""
    items = []
    with SessionLocal() as db:
        for slug, target in TARGETS.items():
            service = db.scalar(select(Service).where(Service.name == target.name))
            if service is None:
                continue
            last = db.scalar(
                select(HealthCheck).where(HealthCheck.service_id == service.id)
                .order_by(HealthCheck.checked_at.desc(), HealthCheck.id.desc()).limit(1)
            )
            status = "UNKNOWN"
            if not service.is_active:
                status = "DISABLED"
            elif service.url != target.url:
                status = "CONFIG_ERROR"
            elif last:
                stamp = last.checked_at
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - stamp).total_seconds()
                if age <= 2 * service.check_interval:
                    status = last.status
            items.append({
                "service": service.name, "slug": slug, "status": status,
                "interval_seconds": service.check_interval,
                "last_check": record(last) if last else None,
            })
    return items


@router.get("/{slug}/history")
def get_history(slug: str):
    with SessionLocal() as db:
        service = get_service(db, slug)
        checks = db.scalars(
            select(HealthCheck).where(HealthCheck.service_id == service.id)
            .order_by(HealthCheck.checked_at.desc(), HealthCheck.id.desc()).limit(20)
        )
        return [record(check) for check in checks]


@router.get("/{slug}")
def manual_check(slug: str):
    return check_service(slug)


router.include_router(incidents_router)
