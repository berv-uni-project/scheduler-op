"""Environment-based settings (Req 8.4, 10.1, 10.2, 10.3, 11.1)."""

import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PORT = 8000
DEFAULT_RETENTION_HOURS = 24
DEFAULT_MAX_CONCURRENT_JOBS = 2
DEFAULT_MAX_UNFINISHED_JOBS = 20
MAX_PORT = 65535


def parse_positive_int(raw: str | None, default: int) -> int:
  """Return the integer value of raw if it is a positive integer, else default.

  Accepted: optional surrounding whitespace plus ASCII digits with a value
  greater than zero. Everything else (empty, signs, decimals, other scripts,
  zero, None) gives the default.
  """
  if raw is None:
    return default
  text = raw.strip()
  if not text or not text.isascii() or not text.isdigit():
    return default
  try:
    value = int(text)
  except ValueError:  # digit string over the interpreter's conversion limit
    return default
  return value if value > 0 else default


def parse_port(raw: str | None, default: int = DEFAULT_PORT) -> int:
  """Positive integer in 1..65535, else default."""
  value = parse_positive_int(raw, default)
  return value if value <= MAX_PORT else default


def parse_origins(raw: str | None) -> tuple[str, ...]:
  """Split a comma-separated list; blank entries are dropped.

  An empty result means same-origin only (no CORS headers).
  """
  if not raw:
    return ()
  return tuple(item.strip() for item in raw.split(",") if item.strip())


def default_job_dir() -> Path:
  return Path(tempfile.gettempdir()) / "scheduler-op-jobs"


@dataclass(frozen=True)
class Settings:
  port: int
  job_dir: Path
  retention_hours: int
  max_concurrent_jobs: int
  max_unfinished_jobs: int
  cors_origins: tuple[str, ...]


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
  env = os.environ if env is None else env
  job_dir = (env.get("JOB_DIR") or "").strip()
  return Settings(
    port=parse_port(env.get("PORT")),
    job_dir=Path(job_dir) if job_dir else default_job_dir(),
    retention_hours=parse_positive_int(
      env.get("RETENTION_HOURS"), DEFAULT_RETENTION_HOURS),
    max_concurrent_jobs=parse_positive_int(
      env.get("MAX_CONCURRENT_JOBS"), DEFAULT_MAX_CONCURRENT_JOBS),
    max_unfinished_jobs=parse_positive_int(
      env.get("MAX_UNFINISHED_JOBS"), DEFAULT_MAX_UNFINISHED_JOBS),
    cors_origins=parse_origins(env.get("CORS_ORIGINS")),
  )
