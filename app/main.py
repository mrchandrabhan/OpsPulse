import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import Integer, delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import __version__
from app.config import settings
from app.database import Base, SessionLocal, engine, get_db
from app.metrics import HTTP_LATENCY, HTTP_REQUESTS, SERVICE_LATENCY, SERVICE_UP
from app.models import Asset, CheckResult, Incident, Service, utcnow
from app.monitor import check_services, monitor_loop, refresh_inventory_metrics
from app.schemas import (
    AssetIn,
    AssetOut,
    AssetStatusIn,
    IncidentOut,
    ServiceIn,
    ServiceOut,
    ServiceStats,
    Summary,
)
from app.security import assert_public_url, require_write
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


def get_or_404(db: Session, model, obj_id: int):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(404, f"{model.__name__.lower()} not found")
    return obj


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


@app.get("/api/summary", response_model=Summary, tags=["ops"])
def summary(db: Session = Depends(get_db)):
    return Summary(
        assets=db.scalar(select(func.count()).select_from(Asset)),
        services=db.scalar(select(func.count()).select_from(Service)),
        services_up=db.scalar(select(func.count()).select_from(Service).where(Service.last_status == "up")),
        open_incidents=db.scalar(select(func.count()).select_from(Incident).where(Incident.resolved_at.is_(None))),
        environment=settings.environment,
        demo_mode=settings.demo_mode,
        version=__version__,
    )


# ---------- assets ----------
@app.get("/api/assets", response_model=list[AssetOut], tags=["assets"])
def list_assets(asset_type: str | None = None, q: str | None = None, db: Session = Depends(get_db)):
    query = select(Asset).order_by(Asset.hostname)
    if asset_type:
        query = query.where(Asset.asset_type == asset_type)
    if q:
        like = f"%{q.lower()}%"
        query = query.where(
            func.lower(Asset.hostname).like(like) | func.lower(Asset.owner).like(like) | func.lower(Asset.os).like(like)
        )
    return db.scalars(query).all()


@app.post(
    "/api/assets", response_model=AssetOut, status_code=201, tags=["assets"], dependencies=[Depends(require_write)]
)
def create_asset(payload: AssetIn, db: Session = Depends(get_db)):
    if settings.demo_mode and db.scalar(select(func.count()).select_from(Asset)) >= settings.demo_max_assets:
        raise HTTPException(429, f"demo limit of {settings.demo_max_assets} assets reached")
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
    return get_or_404(db, Asset, asset_id)


@app.put("/api/assets/{asset_id}", response_model=AssetOut, tags=["assets"], dependencies=[Depends(require_write)])
def update_asset(asset_id: int, payload: AssetIn, db: Session = Depends(get_db)):
    asset = get_or_404(db, Asset, asset_id)
    for key, value in payload.model_dump().items():
        setattr(asset, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, f"hostname '{payload.hostname}' already exists") from exc
    refresh_inventory_metrics(db)
    return asset


@app.patch(
    "/api/assets/{asset_id}/status", response_model=AssetOut, tags=["assets"], dependencies=[Depends(require_write)]
)
def set_asset_status(asset_id: int, payload: AssetStatusIn, db: Session = Depends(get_db)):
    asset = get_or_404(db, Asset, asset_id)
    asset.status = payload.status
    db.commit()
    refresh_inventory_metrics(db)
    return asset


@app.delete("/api/assets/{asset_id}", status_code=204, tags=["assets"], dependencies=[Depends(require_write)])
def delete_asset(asset_id: int, db: Session = Depends(get_db)):
    asset = get_or_404(db, Asset, asset_id)
    for svc in asset.services:  # keep monitored services, just unlink them
        svc.asset_id = None
    db.delete(asset)
    db.commit()
    refresh_inventory_metrics(db)


# ---------- services ----------
def service_stats(db: Session, svc: Service, history_limit: int = 40) -> ServiceStats:
    since = utcnow() - timedelta(hours=24)
    total, up = db.execute(
        select(func.count(), func.sum(CheckResult.ok.cast(Integer))).where(
            CheckResult.service_id == svc.id, CheckResult.checked_at >= since
        )
    ).one()
    history = db.scalars(
        select(CheckResult).where(CheckResult.service_id == svc.id).order_by(CheckResult.id.desc()).limit(history_limit)
    ).all()
    base = ServiceOut.model_validate(svc).model_dump()
    return ServiceStats(
        **base,
        uptime_24h=round(100 * (up or 0) / total, 2) if total else None,
        history=list(reversed(history)),
    )


@app.get("/api/services", response_model=list[ServiceStats], tags=["monitoring"])
def list_services(db: Session = Depends(get_db)):
    return [service_stats(db, s) for s in db.scalars(select(Service).order_by(Service.name))]


@app.post(
    "/api/services",
    response_model=ServiceOut,
    status_code=201,
    tags=["monitoring"],
    dependencies=[Depends(require_write)],
)
async def create_service(payload: ServiceIn, db: Session = Depends(get_db)):
    url = str(payload.url)
    if settings.demo_mode:
        if db.scalar(select(func.count()).select_from(Service)) >= settings.demo_max_services:
            raise HTTPException(429, f"demo limit of {settings.demo_max_services} services reached")
        await asyncio.to_thread(assert_public_url, url)
    if payload.asset_id is not None:
        get_or_404(db, Asset, payload.asset_id)
    svc = Service(name=payload.name, url=url, asset_id=payload.asset_id)
    db.add(svc)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, f"service '{payload.name}' already exists") from exc
    await check_services(db, [svc])  # first result right away instead of waiting for the next cycle
    return svc


@app.post("/api/services/{service_id}/check", response_model=ServiceStats, tags=["monitoring"])
async def check_service_now(service_id: int, db: Session = Depends(get_db)):
    """Run a health check immediately (read-only for the target, so no key needed)."""
    svc = get_or_404(db, Service, service_id)
    await check_services(db, [svc])
    return service_stats(db, svc)


@app.post("/api/checks/run", response_model=list[ServiceStats], tags=["monitoring"])
async def run_all_checks(db: Session = Depends(get_db)):
    services = list(db.scalars(select(Service).order_by(Service.name)))
    await check_services(db, services)
    return [service_stats(db, s) for s in services]


@app.get("/api/services/{service_id}/history", tags=["monitoring"])
def service_history(service_id: int, limit: int = 100, db: Session = Depends(get_db)):
    svc = get_or_404(db, Service, service_id)
    return service_stats(db, svc, history_limit=min(max(limit, 1), 500)).history


@app.delete("/api/services/{service_id}", status_code=204, tags=["monitoring"], dependencies=[Depends(require_write)])
def delete_service(service_id: int, db: Session = Depends(get_db)):
    svc = get_or_404(db, Service, service_id)
    db.execute(delete(CheckResult).where(CheckResult.service_id == svc.id))
    db.execute(delete(Incident).where(Incident.service_id == svc.id))
    for gauge in (SERVICE_UP, SERVICE_LATENCY):
        try:
            gauge.remove(svc.name)
        except KeyError:
            pass
    db.delete(svc)
    db.commit()
    refresh_inventory_metrics(db)


# ---------- incidents ----------
@app.get("/api/incidents", response_model=list[IncidentOut], tags=["monitoring"])
def list_incidents(open_only: bool = False, db: Session = Depends(get_db)):
    query = select(Incident).order_by(Incident.opened_at.desc()).limit(100)
    if open_only:
        query = query.where(Incident.resolved_at.is_(None))
    return db.scalars(query).all()


@app.post(
    "/api/incidents/{incident_id}/ack",
    response_model=IncidentOut,
    tags=["monitoring"],
    dependencies=[Depends(require_write)],
)
def acknowledge_incident(incident_id: int, db: Session = Depends(get_db)):
    """On-call engineer takes ownership; the incident still auto-resolves on recovery."""
    incident = get_or_404(db, Incident, incident_id)
    if incident.acknowledged_at is None:
        incident.acknowledged_at = utcnow()
        db.commit()
    return incident


# ---------- dashboard ----------
@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard(request: Request):
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {"version": __version__, "env": settings.environment, "demo": settings.demo_mode},
    )
