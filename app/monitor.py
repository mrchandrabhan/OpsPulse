"""Background health checker: probes every registered service and manages incidents."""

import asyncio
import logging
import time

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.metrics import ASSETS_TOTAL, CHECKS_TOTAL, OPEN_INCIDENTS, SERVICE_LATENCY, SERVICE_UP
from app.models import Asset, CheckResult, Incident, Service, utcnow

log = logging.getLogger("opspulse.monitor")


async def probe(client: httpx.AsyncClient, url: str) -> tuple[bool, float | None, str]:
    start = time.perf_counter()
    try:
        resp = await client.get(url)
        latency = (time.perf_counter() - start) * 1000
        ok = resp.status_code < 500
        return ok, round(latency, 1), f"HTTP {resp.status_code}"
    except httpx.HTTPError as exc:
        return False, None, f"{type(exc).__name__}: {exc}"


def record_result(db: Session, svc: Service, ok: bool, latency: float | None, detail: str) -> None:
    """Persist a check result and open/resolve incidents on state transitions."""
    previous = svc.last_status
    svc.last_status = "up" if ok else "down"
    svc.last_latency_ms = latency
    svc.last_checked = utcnow()

    SERVICE_UP.labels(svc.name).set(1 if ok else 0)
    if latency is not None:
        SERVICE_LATENCY.labels(svc.name).set(latency)
    CHECKS_TOTAL.labels(svc.name, "up" if ok else "down").inc()
    db.add(CheckResult(service_id=svc.id, ok=ok, latency_ms=latency))

    open_incident = db.scalar(select(Incident).where(Incident.service_id == svc.id, Incident.resolved_at.is_(None)))
    if not ok and open_incident is None:
        db.add(Incident(service_id=svc.id, title=f"{svc.name} is DOWN", detail=detail))
        log.warning("service down: %s (%s)", svc.name, detail)
    elif ok and open_incident is not None:
        open_incident.resolved_at = utcnow()
        log.info("service recovered: %s (was %s)", svc.name, previous)


def refresh_inventory_metrics(db: Session) -> None:
    ASSETS_TOTAL.clear()
    rows = db.execute(select(Asset.asset_type, Asset.status, func.count()).group_by(Asset.asset_type, Asset.status))
    for asset_type, status, count in rows:
        ASSETS_TOTAL.labels(asset_type, status).set(count)
    OPEN_INCIDENTS.set(db.scalar(select(func.count()).select_from(Incident).where(Incident.resolved_at.is_(None))))


def prune_history(db: Session) -> None:
    """Keep only the newest N samples per service so the table can't grow forever."""
    for svc_id in db.scalars(select(Service.id)):
        cutoff = db.scalar(
            select(CheckResult.id)
            .where(CheckResult.service_id == svc_id)
            .order_by(CheckResult.id.desc())
            .offset(settings.history_per_service)
            .limit(1)
        )
        if cutoff is not None:
            db.execute(delete(CheckResult).where(CheckResult.service_id == svc_id, CheckResult.id <= cutoff))


async def check_services(db: Session, services: list[Service]) -> None:
    async with httpx.AsyncClient(timeout=settings.check_timeout_seconds, follow_redirects=True) as client:
        results = await asyncio.gather(*(probe(client, s.url) for s in services))
    for svc, (ok, latency, detail) in zip(services, results, strict=True):
        record_result(db, svc, ok, latency, detail)
    refresh_inventory_metrics(db)
    db.commit()


async def run_checks_once() -> None:
    with SessionLocal() as db:
        await check_services(db, list(db.scalars(select(Service)).all()))
        prune_history(db)
        db.commit()


async def monitor_loop() -> None:
    log.info("monitor started, interval=%ss", settings.check_interval_seconds)
    while True:
        try:
            await run_checks_once()
        except Exception:  # keep the loop alive no matter what
            log.exception("health check cycle failed")
        await asyncio.sleep(settings.check_interval_seconds)
