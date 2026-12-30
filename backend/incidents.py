from datetime import datetime, timezone
from fastapi import APIRouter
from sqlalchemy import select, func

from backend.database import SessionLocal
from backend.targets import get_service
from backend.models import Service, Incident

router = APIRouter()


def save_check(db, check):
    # Serialize manual and scheduled results for this service until commit.
    db.get(Service, check.service_id, with_for_update=True)

    check.checked_at = datetime.now(timezone.utc)
    db.add(check)
    db.flush()

    active = db.scalar(
        select(Incident).where(
            Incident.service_id == check.service_id,
            Incident.resolved_at.is_(None)
        )
    )

    # Keep the original start time and first failure type during a single outage.
    if check.status == "UP":
        if active is not None:
            active.resolved_at = check.checked_at

    elif active is None:
        db.add(Incident(
            service_id=check.service_id,
            reason=check.status,
            started_at=check.checked_at
        ))


@router.get("/{slug}/incidents")
def get_incidents(slug: str):
    with SessionLocal() as db:
        service = get_service(db, slug)
        rows = db.scalars(
            select(Incident)
            .where(Incident.service_id == service.id)
            .order_by(Incident.id.desc())
            .limit(20)
        ).all()

        now = db.scalar(select(func.now()))
        history = []

        for row in rows:
            end = row.resolved_at or now
            duration = (end - row.started_at).total_seconds()

            history.append({
                "id": row.id,
                "status": "RESOLVED" if row.resolved_at else "OPEN",
                "reason": row.reason,
                "started_at": row.started_at,
                "resolved_at": row.resolved_at,
                "duration_seconds": round(max(0, duration), 2)
            })

        return history
