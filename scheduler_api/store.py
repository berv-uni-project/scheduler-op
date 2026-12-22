import os
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from scheduler_api.schemas import (
  JobRecord, ScheduleResult, Status, ValidationIssue,
)
from scheduler_api.validators import Algorithm

INPUT_NAME = "input.txt"
JOB_NAME = "job.json"
INTERRUPTED_MESSAGE = "Interrupted by a server restart"

ALLOWED = {
  Status.pending: {Status.running},
  Status.running: {Status.succeeded, Status.failed},
}


class JobStore:
  """Filesystem Job store: one server-named directory per Job."""

  def __init__(self, root):
    self.root = Path(root)
    self.root.mkdir(parents=True, exist_ok=True)
    self._lock = threading.RLock()

  def job_dir(self, job_id: UUID) -> Path:
    return self.root / str(job_id)

  def input_path(self, job_id: UUID) -> Path:
    return self.job_dir(job_id) / INPUT_NAME

  def create(self, algorithm: Algorithm, input_bytes: bytes | None = None,
             url: str | None = None) -> JobRecord:
    job = JobRecord(
      id=uuid4(),
      status=Status.pending,
      algorithm=Algorithm(algorithm),
      created_at=datetime.now(timezone.utc),
      source_url=url,
    )
    with self._lock:
      self.job_dir(job.id).mkdir(parents=True)
      if input_bytes is not None:
        self.input_path(job.id).write_bytes(input_bytes)
      self._write(job)
    return job

  def get(self, job_id: UUID) -> JobRecord | None:
    path = self.job_dir(job_id) / JOB_NAME
    try:
      return JobRecord.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
      return None

  def transition(self, job_id: UUID, new: Status, *,
                 result: ScheduleResult | None = None,
                 error: str | None = None,
                 validation_errors: list[ValidationIssue] | None = None,
                 validation_error_total: int | None = None) -> bool:
    with self._lock:
      job = self.get(job_id)
      if job is None or new not in ALLOWED.get(job.status, set()):
        return False
      job.status = new
      if new == Status.succeeded:
        job.result = result
      elif new == Status.failed:
        job.error = error
        job.validation_errors = validation_errors
        job.validation_error_total = validation_error_total
      self._write(job)
      return True

  def unfinished_count(self) -> int:
    count = 0
    for entry in self.root.iterdir():
      try:
        job = self.get(UUID(entry.name))
      except ValueError:
        continue
      if job is not None and job.status in ALLOWED:
        count += 1
    return count

  def sweep(self, now: datetime, retention: timedelta) -> list[UUID]:
    """Delete expired Job dirs and stale orphan dirs; return removed ids."""
    removed = []
    with self._lock:
      for entry in list(self.root.iterdir()):
        try:
          job_id = UUID(entry.name)
        except ValueError:
          continue
        if not entry.is_dir():
          continue
        job = self.get(job_id)
        try:
          if job is not None:
            created = job.created_at
          else:
            created = datetime.fromtimestamp(entry.stat().st_mtime, timezone.utc)
        except OSError:
          continue
        if created.tzinfo is None:
          created = created.replace(tzinfo=timezone.utc)
        if now - created > retention:
          shutil.rmtree(entry, ignore_errors=True)
          if not entry.exists():
            removed.append(job_id)
    return removed

  def fail_interrupted(self) -> int:
    """Mark pending/running Jobs failed after a restart; return the count."""
    count = 0
    with self._lock:
      for entry in list(self.root.iterdir()):
        try:
          job = self.get(UUID(entry.name))
        except ValueError:
          continue
        if job is None or job.status not in ALLOWED:
          continue
        job.status = Status.failed
        job.error = INTERRUPTED_MESSAGE
        self._write(job)
        count += 1
    return count

  def _write(self, job: JobRecord) -> None:
    directory = self.job_dir(job.id)
    tmp = directory / (JOB_NAME + ".tmp")
    tmp.write_text(job.model_dump_json(), encoding="utf-8")
    os.replace(tmp, directory / JOB_NAME)
