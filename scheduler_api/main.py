"""App factory: routes, lifespan (sweeps), CORS allow-list and static frontend."""
import asyncio
import contextlib
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from scheduler_api import routes
from scheduler_api.runner import JobRunner
from scheduler_api.settings import Settings, load_settings
from scheduler_api.store import JobStore

logger = logging.getLogger(__name__)

SWEEP_INTERVAL_SECONDS = 10 * 60
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
PLACEHOLDER_HTML = (
  "<!doctype html>\n"
  "<html lang=\"en\">\n"
  "<head><meta charset=\"utf-8\"><title>Scheduler OP</title></head>\n"
  "<body><h1>Scheduler OP</h1><p>The frontend is not built yet.</p></body>\n"
  "</html>\n"
)


def _sweep(store: JobStore, settings: Settings) -> None:
  try:
    store.sweep(datetime.now(timezone.utc), timedelta(hours=settings.retention_hours))
  except Exception:
    logger.exception("Retention sweep failed")


async def _sweeper(store: JobStore, settings: Settings, interval: float) -> None:
  while True:
    await asyncio.sleep(interval)
    await asyncio.to_thread(_sweep, store, settings)


def _ensure_web_dir(web_dir: Path) -> bool:
  """Create web/ with a placeholder index.html if absent. False if unusable."""
  try:
    web_dir.mkdir(parents=True, exist_ok=True)
    index = web_dir / "index.html"
    if not index.exists():
      index.write_text(PLACEHOLDER_HTML, encoding="utf-8")
  except OSError:
    logger.warning("Static directory %s is unavailable", web_dir)
  return web_dir.is_dir()


def create_app(settings: Settings | None = None) -> FastAPI:
  settings = settings or load_settings()
  store = JobStore(settings.job_dir)
  runner = JobRunner(store, settings.max_concurrent_jobs)

  @contextlib.asynccontextmanager
  async def lifespan(app: FastAPI):
    await asyncio.to_thread(_sweep, store, settings)
    store.fail_interrupted()
    task = asyncio.create_task(_sweeper(store, settings, SWEEP_INTERVAL_SECONDS))
    try:
      yield
    finally:
      task.cancel()
      with contextlib.suppress(asyncio.CancelledError):
        await task

  app = FastAPI(title="Scheduler OP", lifespan=lifespan)
  app.state.store = store
  app.state.runner = runner
  app.state.settings = settings

  if settings.cors_origins:
    app.add_middleware(
      CORSMiddleware,
      allow_origins=list(settings.cors_origins),
      allow_methods=["GET", "POST"],
      allow_headers=["*"],
    )

  routes.install_error_handlers(app)
  app.include_router(routes.router)

  @app.get("/api/health")
  async def health():
    return {"status": "ok"}

  # Registered last so API routes take precedence over the catch-all mount.
  if _ensure_web_dir(WEB_DIR):
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")

  return app


app = create_app()
