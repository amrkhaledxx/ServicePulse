"""Read-only analytics for the registered local services. Aggregate results use a short Redis cache."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query, Response
from sqlalchemy import or_, select

from backend import stats_cache
from backend.database import SessionLocal
from backend.targets import get_service
from backend.models import HealthCheck, Incident

router = APIRouter(prefix="/monitor", tags=["Analytics"])


def utc(value):
    # PostgreSQL returns aware timestamps. SQLite test fixtures store UTC.
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def percent(numerator, denominator):
    return round(100 * numerator / denominator, 2) if denominator else None


def summarize(db, service, hours, end):
    start = end - timedelta(hours=hours)
    gap_limit = timedelta(seconds=2 * service.check_interval)

    # Read one extra interval on the left so a check can cover the window edge.
    checks = (
        select(HealthCheck.checked_at, HealthCheck.status, HealthCheck.response_time_ms)
        .where(
            HealthCheck.service_id == service.id,
            HealthCheck.checked_at >= start - gap_limit,
            HealthCheck.checked_at <= end,
        )
        .order_by(HealthCheck.checked_at, HealthCheck.id)
        .execution_options(yield_per=1000)
    )

    last_at = last_status = None
    total = successful = timed = 0
    latency = monitored = available = 0.0

    for timestamp, status, ms in db.execute(checks):
        timestamp = utc(timestamp)
        # A gap longer than two polling periods is unknown. A stopped
        # monitor must not turn into hours of assumed uptime or downtime.
        if last_at is not None and timestamp - last_at <= gap_limit:
            seconds = max(0.0, (timestamp - max(last_at, start)).total_seconds())
            monitored += seconds
            if last_status == "UP":
                available += seconds

        if timestamp >= start:
            total += 1
            successful += int(status == "UP")
            if ms is not None:
                latency += float(ms)
                timed += 1
        last_at, last_status = timestamp, status

    # Count completed intervals only, ending at the last observed sample.
    current = last_status if last_at and end - last_at <= gap_limit else "UNKNOWN"
    outages = select(Incident.started_at, Incident.resolved_at).where(
        Incident.service_id == service.id,
        Incident.started_at <= end,
        or_(Incident.resolved_at.is_(None), Incident.resolved_at > start),
    )

    count = active = 0
    incident_seconds = 0.0
    for began, resolved in db.execute(outages):
        count += 1
        active += int(resolved is None or utc(resolved) > end)
        left = max(start, utc(began))
        right = min(end, utc(resolved)) if resolved else end
        incident_seconds += max(0.0, (right - left).total_seconds())

    return {
        "service": service.name,
        "hours": hours,
        "current_status": current,
        "total_checks": total,
        "successful_checks": successful,
        "failed_checks": total - successful,
        "check_success_percent": percent(successful, total),
        "avg_response_ms": round(latency / timed, 2) if timed else None,
        "uptime_percent": percent(available, monitored),
        "coverage_percent": percent(monitored, hours * 3600),
        "monitored_seconds": round(monitored, 2),
        "observed_downtime_seconds": round(monitored - available, 2),
        "incidents_count": count,
        "open_incidents": active,
        "incident_seconds": round(incident_seconds, 2),
    }


@router.get("/cache/status")
def cache_status():
    """Connection check and counters since this API process started."""
    return stats_cache.status()


@router.get("/{slug}/analytics")
def get_analytics(slug: str, response: Response, hours: int = Query(24, ge=1, le=168)):
    """X-Cache indicates HIT, MISS or BYPASS. Only aggregate responses are cached."""
    with SessionLocal() as db:
        service = get_service(db, slug)
        latest = db.scalar(
            select(HealthCheck.id).where(HealthCheck.service_id == service.id)
            .order_by(HealthCheck.checked_at.desc(), HealthCheck.id.desc()).limit(1)
        )
        value, mode = stats_cache.read_or_compute(
            service, slug, hours, latest,
            lambda: summarize(db, service, hours, datetime.now(timezone.utc))
        )
        response.headers["X-Cache"] = mode
        response.headers["Cache-Control"] = "no-store"
        return value
