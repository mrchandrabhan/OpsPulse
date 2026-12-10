import asyncio
import logging
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import __version__
from app.config import settings
from app.database import Base, SessionLocal, engine, get_db
from app.metrics import HTTP_LATENCY, HTTP_REQUESTS
from app.models import Asset, Incident, Service
from app.monitor import monitor_loop, refresh_inventory_metrics
from app.schemas import AssetIn, AssetOut, IncidentOut, ServiceIn, ServiceOut
from app.seed import seed

LOG_FORMAT = '{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}'
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if settings.seed_demo_data:
            seed(db)
        refresh_inventory_metrics(db)
    task = asyncio.create_task(monitor_loop()) if settings.enable_monitor else None
    yield
    if task:
        task.cancel()


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    lifespan=lifespan,
    description="IT asset inventory & infrastructure monitoring API",
)


@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    route = request.scope.get("route")
    path = getattr(route, "path", "unmatched")
    HTTP_REQUESTS.labels(request.method, path, response.status_code).inc()
    HTTP_LATENCY.labels(request.method, path).observe(time.perf_counter() - start)
    return response


def require_api_key(x_api_key: str = Header(default="")) -> None:
    if not secrets.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or missing X-API-Key")


# ---------- ops endpoints ----------
@app.get("/healthz", tags=["ops"])
def healthz():
    """Liveness probe: the process is running."""
    return {"status": "ok", "version": __version__}


@app.get("/readyz", tags=["ops"])
def readyz(db: Session = Depends(get_db)):
    """Readiness probe: dependencies (database) are reachable."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"database unavailable: {exc}") from exc
    return {"status": "ready"}


@app.get("/metrics", tags=["ops"], include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


# ---------- assets ----------
@app.get("/api/assets", response_model=list[AssetOut], tags=["assets"])
def list_assets(asset_type: str | None = None, db: Session = Depends(get_db)):
    q = select(Asset).order_by(Asset.hostname)
    if asset_type:
        q = q.where(Asset.asset_type == asset_type)
    return db.scalars(q).all()


@app.post(
    "/api/assets", response_model=AssetOut, status_code=201, tags=["assets"], dependencies=[Depends(require_api_key)]
)
def create_asset(payload: AssetIn, db: Session = Depends(get_db)):
    asset = Asset(**payload.model_dump())
    db.add(asset)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, f"hostname '{payload.hostname}' already exists") from exc
    refresh_inventory_metrics(db)
    return asset


@app.get("/api/assets/{asset_id}", response_model=AssetOut, tags=["assets"])
def get_asset(asset_id: int, db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "asset not found")
    return asset


@app.put("/api/assets/{asset_id}", response_model=AssetOut, tags=["assets"], dependencies=[Depends(require_api_key)])
def update_asset(asset_id: int, payload: AssetIn, db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "asset not found")
    for key, value in payload.model_dump().items():
        setattr(asset, key, value)
    db.commit()
    refresh_inventory_metrics(db)
    return asset


@app.delete("/api/assets/{asset_id}", status_code=204, tags=["assets"], dependencies=[Depends(require_api_key)])
def delete_asset(asset_id: int, db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "asset not found")
    db.delete(asset)
    db.commit()
    refresh_inventory_metrics(db)


# ---------- services & incidents ----------
@app.get("/api/services", response_model=list[ServiceOut], tags=["monitoring"])
def list_services(db: Session = Depends(get_db)):
    return db.scalars(select(Service).order_by(Service.name)).all()


@app.post(
    "/api/services",
    response_model=ServiceOut,
    status_code=201,
    tags=["monitoring"],
    dependencies=[Depends(require_api_key)],
)
def create_service(payload: ServiceIn, db: Session = Depends(get_db)):
    svc = Service(name=payload.name, url=str(payload.url), asset_id=payload.asset_id)
    db.add(svc)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, f"service '{payload.name}' already exists") from exc
    return svc


@app.get("/api/incidents", response_model=list[IncidentOut], tags=["monitoring"])
def list_incidents(open_only: bool = False, db: Session = Depends(get_db)):
    q = select(Incident).order_by(Incident.opened_at.desc()).limit(100)
    if open_only:
        q = q.where(Incident.resolved_at.is_(None))
    return db.scalars(q).all()


# ---------- dashboard ----------
@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard(request: Request, db: Session = Depends(get_db)):
    assets = db.scalars(select(Asset).order_by(Asset.hostname)).all()
    services = db.scalars(select(Service).order_by(Service.name)).all()
    incidents = db.scalars(select(Incident).order_by(Incident.opened_at.desc()).limit(10)).all()
    names = {s.id: s.name for s in services}
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "assets": assets,
            "services": services,
            "incidents": incidents,
            "names": names,
            "up": sum(s.last_status == "up" for s in services),
            "open_incidents": sum(i.resolved_at is None for i in incidents),
            "version": __version__,
            "env": settings.environment,
        },
    )
