"""One independent loop per known local service. Run with one Uvicorn worker."""
import asyncio
import logging
import time
from contextlib import asynccontextmanager

from sqlalchemy import select

from backend import nexus
from backend.database import SessionLocal
from backend.models import Service
from backend.monitor import check_service
from backend.targets import TARGETS

log = logging.getLogger("uvicorn.error")


def check_if_enabled(slug):
    with SessionLocal() as db:
        interval = db.scalar(
            select(Service.check_interval).where(
                Service.name == TARGETS[slug].name, Service.is_active.is_(True)
            )
        )
    if interval is None:
        return 5
    result = check_service(slug)
    log.info("Auto check #%s | %s | %s", result["check_id"], result["service"], result["status"])
    return interval


async def monitor_loop(slug, stop):
    while not stop.is_set():
        start = time.monotonic()
        try:
            interval = await asyncio.to_thread(check_if_enabled, slug)
        except Exception:
            log.exception("Check failed for %s", slug)
            interval = 10
        delay = max(1.0, interval - (time.monotonic() - start))
        try:
            await asyncio.wait_for(stop.wait(), timeout=delay)
        except TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(nexus.register_local)
    stop = asyncio.Event()
    jobs = [asyncio.create_task(monitor_loop(slug, stop)) for slug in TARGETS]
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(*jobs)
