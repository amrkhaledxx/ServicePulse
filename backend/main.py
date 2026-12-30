from backend.scheduler import lifespan
from fastapi import FastAPI

app = FastAPI(
    lifespan=lifespan,
    title="ServicePulse",
    description="Real-Time Server Monitoring System",
    version="1.0.0"
)

@app.get("/")
def home():
    return {
        "message": "Welcome to ServicePulse",
        "status": "Running"
    }

@app.get("/health")
def health_check():
    return {
        "service": "ServicePulse",
        "status": "Healthy"
    }

from backend.monitor import router as monitor_router

app.include_router(monitor_router)


from backend.analytics import router as analytics_router
app.include_router(analytics_router)

from backend.dashboard import router as dashboard_router
app.include_router(dashboard_router)

from backend.live import router as live_router
app.include_router(live_router)
