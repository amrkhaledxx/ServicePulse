"""Approved local demo services. Clients select a name, never a URL."""
import os
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select

from backend import nexus
from backend.models import Service


@dataclass(frozen=True)
class Target:
    name: str
    url: str
    expected: dict[str, str]


in_compose = os.getenv("SERVICEPULSE_DOCKER") == "1"
TARGETS = {
    "techstore": Target(
        "TechStore", "http://techstore:8000/" if in_compose else "http://127.0.0.1:8000/",
        {"message": "Welcome to TechStore", "status": "Running"},
    ),
    "demo": Target(
        "DemoAPI", "http://demo:8002/health" if in_compose else "http://127.0.0.1:8002/health",
        {"service": "DemoAPI", "status": "ok"},
    ),
}


NEXUS = Target("Nexus AI", nexus.ADDRESS, {})
if nexus.enabled():
    TARGETS["nexus"] = NEXUS


def get_service(db, slug):
    target = TARGETS.get(slug)
    if target is None:
        raise HTTPException(404, "Unknown local service")
    service = db.scalar(select(Service).where(Service.name == target.name))
    if service is None:
        raise HTTPException(404, f"{target.name} has not been registered")
    return service
