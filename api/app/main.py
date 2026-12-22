import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request

from .config import settings
from .detector import get_detector
from .routers import (auth, billing, comparisons, dashboard, findings, inspections, local, ops, organisation, reports, team,
                      vehicles)
from .services import jobs, limits

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("rebuilt.requests")


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_detector()  # a bad model file should stop the start, not the first upload
    if not settings().redis_url:
        jobs.requeue_pending()
    yield


app = FastAPI(title="Rebuilt", lifespan=lifespan)


@app.middleware("http")
async def observe(request: Request, call_next):
    request_id, start = uuid.uuid4().hex[:12], time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        ops.requests["5xx"] += 1
        log.exception("%s %s %s failed", request_id, request.method, request.url.path)
        raise
    ops.requests[f"{response.status_code // 100}xx"] += 1
    log.info("%s %s %s %s %.0fms", request_id, request.method, request.url.path, response.status_code,
             (time.perf_counter() - start) * 1000)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


api = APIRouter(prefix="/api/v1", dependencies=[Depends(limits.general)])
for module in (auth, vehicles, dashboard, inspections, findings, comparisons, reports, team, billing, organisation, local):
    api.include_router(module.router)
app.include_router(api)
app.include_router(ops.router, prefix="/api/v1")  # not rate limited
