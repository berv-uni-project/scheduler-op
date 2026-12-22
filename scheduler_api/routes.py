"""HTTP routes: POST /api/jobs and GET /api/jobs/{job_id}.

The store, runner and settings come from `app.state` through the dependency
functions below, so tests can use `app.dependency_overrides`.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile as StarletteUploadFile

from scheduler_api.netguard import check_scheme
from scheduler_api.schemas import JobCreated, JobView
from scheduler_api.validators import (
  InputError,
  TooLarge,
  parse_algorithm,
  read_capped,
  validate_filename,
)

router = APIRouter(prefix="/api")


def get_store(request: Request):
  return request.app.state.store


def get_runner(request: Request):
  return request.app.state.runner


def get_settings(request: Request):
  return request.app.state.settings


@router.post("/jobs", status_code=202, response_model=JobCreated)
async def create_job(
  url: str | None = Form(None),
  file: UploadFile | None = File(None),
  algorithm: str | None = Form(None),
  store=Depends(get_store),
  runner=Depends(get_runner),
  settings=Depends(get_settings),
):
  # An empty text value (for example an untouched file input) counts as absent.
  url = url.strip() if isinstance(url, str) else None
  url = url or None
  upload = file if isinstance(file, StarletteUploadFile) else None
  if upload is not None and not upload.filename and upload.size == 0:
    upload = None

  try:
    if (url is None) == (upload is None):
      raise InputError("Provide exactly one of 'url' or 'file'")
    chosen = parse_algorithm(algorithm)
    data = None
    if upload is not None:
      validate_filename(upload.filename or "")
      data = await read_capped(upload)
    else:
      check_scheme(url)
  except InputError as exc:
    raise HTTPException(status_code=422, detail=str(exc)) from None
  except TooLarge as exc:
    raise HTTPException(status_code=413, detail=str(exc)) from None

  if store.unfinished_count() >= settings.max_unfinished_jobs:
    raise HTTPException(status_code=429, detail="Too many unfinished jobs. Try again later")

  job = store.create(chosen, input_bytes=data, url=url)
  runner.submit(job.id)
  return JobCreated(id=job.id)


@router.get("/jobs/{job_id}", response_model=JobView)
async def get_job(job_id: UUID, store=Depends(get_store)):
  job = store.get(job_id)
  if job is None:
    raise HTTPException(status_code=404, detail="Job not found")
  return job


def _validation_message(exc: RequestValidationError) -> str:
  parts = []
  for err in exc.errors():
    loc = ".".join(str(p) for p in err.get("loc", ()) if p not in ("body", "path", "query"))
    msg = err.get("msg", "Invalid value")
    parts.append(f"{loc}: {msg}" if loc else msg)
  return "; ".join(parts) or "Invalid request"


async def _validation_handler(request: Request, exc: RequestValidationError):
  return JSONResponse(status_code=422, content={"detail": _validation_message(exc)})


def install_error_handlers(app: FastAPI) -> None:
  """Make FastAPI request-validation errors use a string `detail`."""
  app.add_exception_handler(RequestValidationError, _validation_handler)
