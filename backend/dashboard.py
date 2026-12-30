"""Serve only the three public assets. All monitoring data comes from existing read routes."""
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter(include_in_schema=False)
frontend = Path(__file__).resolve().parents[1] / "frontend"
headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


@router.get("/dashboard")
def dashboard():
    return FileResponse(frontend / "dashboard.html", headers=headers)


@router.get("/dashboard/ui.css")
def dashboard_styles():
    return FileResponse(frontend / "ui.css", media_type="text/css", headers=headers)


@router.get("/dashboard/ui.js")
def dashboard_script():
    return FileResponse(frontend / "ui.js", media_type="text/javascript", headers=headers)
