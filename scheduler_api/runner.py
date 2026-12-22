"""Job Runner: bounded concurrency, a per-Job deadline and one process per Job."""
import asyncio
import logging
import multiprocessing
import time
from uuid import UUID

from scheduler_api import worker
from scheduler_api.fetcher import FetchError, fetch_source_url
from scheduler_api.file_validator import summarize, validate_file
from scheduler_api.schemas import ScheduleResult, Status, ValidationIssue

logger = logging.getLogger(__name__)

FETCH_TIMEOUT = 10.0
FORMAT_INVALID = "The file format is invalid"
GENERIC_FAILURE = "The scheduler failed unexpectedly"

# Spawn gives each Job a fresh interpreter, so the legacy class-level state is private.
_CONTEXT = multiprocessing.get_context("spawn")


def _time_limit_message(job_timeout: float) -> str:
  return f"Time limit of {job_timeout:g} seconds exceeded"


class JobRunner:
  def __init__(self, store, max_concurrent: int, job_timeout: float = 120.0,
               worker_target=None):
    """worker_target(path, algorithm, conn) runs in the child process.

    It defaults to worker.run_job. With the spawn start method it must be a
    picklable, module-level function.
    """
    self.store = store
    self.job_timeout = job_timeout
    self.worker_target = worker_target or worker.run_job
    self._semaphore = asyncio.Semaphore(max_concurrent)
    self._tasks: set[asyncio.Task] = set()

  def submit(self, job_id: UUID) -> None:
    """Schedule the Job and return immediately. Needs a running event loop."""
    task = asyncio.get_running_loop().create_task(self._run(job_id))
    self._tasks.add(task)  # keep a reference so the task is not collected
    task.add_done_callback(self._tasks.discard)

  async def _run(self, job_id: UUID) -> None:
    try:
      async with self._semaphore:
        await self._execute(job_id)
    except asyncio.CancelledError:
      raise
    except Exception:
      logger.exception("Job %s failed unexpectedly", job_id)
      self._fail(job_id, GENERIC_FAILURE)

  def _fail(self, job_id: UUID, message: str) -> None:
    self.store.transition(job_id, Status.failed, error=message)

  async def _execute(self, job_id: UUID) -> None:
    if not self.store.transition(job_id, Status.running):
      return  # unknown, expired or already handled
    deadline = time.monotonic() + self.job_timeout
    job = self.store.get(job_id)
    if job is None:
      return

    if job.source_url:
      fetch_timeout = min(FETCH_TIMEOUT, max(deadline - time.monotonic(), 0.0))
      try:
        data = await fetch_source_url(job.source_url, timeout=fetch_timeout)
      except FetchError as e:
        self._fail(job_id, str(e))
        return
      self.store.input_path(job_id).write_bytes(data)

    # OSError and other exceptions propagate to _run (generic failure).
    errors = await asyncio.to_thread(validate_file, self.store.input_path(job_id))
    if errors:
      shown, total = summarize(errors)
      self.store.transition(
        job_id, Status.failed, error=FORMAT_INVALID,
        validation_errors=[ValidationIssue(line=e.line, message=e.message) for e in shown],
        validation_error_total=total,
      )
      return

    remaining = deadline - time.monotonic()
    if remaining <= 0:
      self._fail(job_id, _time_limit_message(self.job_timeout))
      return

    outcome = await self._run_worker(job_id, job.algorithm.value, deadline)
    kind, payload = outcome
    if kind == "ok":
      try:
        result = ScheduleResult.model_validate(payload)
      except ValueError:
        logger.exception("Job %s returned an invalid result", job_id)
        self._fail(job_id, GENERIC_FAILURE)
        return
      self.store.transition(job_id, Status.succeeded, result=result)
    else:
      self._fail(job_id, payload)

  async def _run_worker(self, job_id: UUID, algorithm: str, deadline: float):
    """Run the worker process; return ("ok", dict) or ("error", message)."""
    parent_conn, child_conn = _CONTEXT.Pipe(duplex=False)
    proc = _CONTEXT.Process(
      target=self.worker_target,
      args=(str(self.store.input_path(job_id)), algorithm, child_conn),
      daemon=True,
    )
    try:
      await asyncio.to_thread(proc.start)
      child_conn.close()  # the parent must drop its copy so a dead child gives EOF
      remaining = max(deadline - time.monotonic(), 0.0)
      ready = await asyncio.to_thread(parent_conn.poll, remaining)
      if not ready:
        logger.warning("Job %s exceeded the %s second limit", job_id, self.job_timeout)
        proc.kill()
        return ("error", _time_limit_message(self.job_timeout))
      try:
        message = parent_conn.recv()
      except (EOFError, OSError):
        await asyncio.to_thread(proc.join, 1.0)
        logger.error("Worker for Job %s exited with code %s without a result",
                     job_id, proc.exitcode)
        return ("error", GENERIC_FAILURE)
      if (isinstance(message, tuple) and len(message) == 2
          and message[0] in ("ok", "error")):
        return message
      logger.error("Worker for Job %s sent an unexpected message", job_id)
      return ("error", GENERIC_FAILURE)
    finally:
      parent_conn.close()
      if not child_conn.closed:
        child_conn.close()
      await asyncio.shield(asyncio.to_thread(self._reap, proc))

  @staticmethod
  def _reap(proc) -> None:
    """Make sure the child is gone: let it exit briefly, else kill it."""
    if proc.pid is None:
      return
    proc.join(1.0)
    if proc.is_alive():
      proc.kill()
      proc.join()
    proc.close()
