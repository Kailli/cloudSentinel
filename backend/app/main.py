from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.anomalies import router as anomaly_router
from app.api.assistant import router as assistant_router
from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.demo import router as demo_router
from app.api.incidents import router as incident_router
from app.api.live import router as live_router
from app.api.monitoring import router as monitoring_router
from app.api.prometheus import router as prometheus_router
from app.api.resources import router as resource_router
from app.core.database import Database

app = FastAPI(title="CloudSentinel", version="0.1.0")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(resource_router, prefix="/api/v1")
app.include_router(monitoring_router, prefix="/api/v1")
app.include_router(incident_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(anomaly_router, prefix="/api/v1")
app.include_router(assistant_router, prefix="/api/v1")
app.include_router(demo_router, prefix="/api/v1")
app.include_router(prometheus_router)
app.include_router(live_router)
ui = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if not ui.is_dir():
    ui = Path(__file__).resolve().parent / "console"

if ui.is_dir():
    app.mount("/console-assets", StaticFiles(directory=ui), name="console-assets")


@app.get("/", include_in_schema=False)
def console():
    index = ui / "index.html"
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return RedirectResponse("/docs")


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def ready(db: Database) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Database unavailable") from exc
    return {"status": "ready"}
