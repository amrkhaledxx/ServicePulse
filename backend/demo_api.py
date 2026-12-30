"""Start a second independent local FastAPI app for practice."""
import argparse
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from sqlalchemy import select

from backend.models import Service
from backend.targets import TARGETS


def configure_demo(enabled):
    from backend.database import SessionLocal

    target = TARGETS["demo"]
    with SessionLocal.begin() as db:
        service = db.scalar(select(Service).where(Service.name == target.name))
        if service is None:
            if enabled:
                db.add(Service(name=target.name, url=target.url,
                               check_interval=10, is_active=True))
        elif service.url != target.url:
            raise RuntimeError("DemoAPI already exists with another URL. Nothing changed.")
        else:
            service.is_active = enabled


@asynccontextmanager
async def lifespan(app):
    configure_demo(True)
    yield


app = FastAPI(title="DemoAPI", lifespan=lifespan)


@app.get("/health")
def health():
    return {"service": "DemoAPI", "status": "ok"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--disable", action="store_true", help="Pause demo monitoring")
    if parser.parse_args().disable:
        configure_demo(False)
        print("Demo monitoring paused. Existing history is preserved.")
    else:
        uvicorn.run(app, host="127.0.0.1", port=8002)
