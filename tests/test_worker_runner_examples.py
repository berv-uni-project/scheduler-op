"""Example and integration tests for the worker and the Job Runner.

Validates: Requirements 3.4, 4.1, 4.6, 4.7, 5.1, 5.2, 5.3, 6.4, 10.1

The legacy genetic algorithm can crash at random (AttributeError in
`mutation`), so every test that touches it uses a fake instead.
"""
import asyncio
import os
import time

import pytest

from scheduler_api import runner as runner_module
from scheduler_api import worker
from scheduler_api.core.hill_climbing import CSPvar
from scheduler_api.runner import GENERIC_FAILURE, JobRunner
from scheduler_api.schemas import Status
from scheduler_api.store import JobStore
from scheduler_api.validators import Algorithm

VALID = (
  "Ruangan\n"
  "R1;07.00;14.00;1,2,3,4,5\n"
  "R2;07.00;14.00;1,2,3,4,5\n"
  "\n"
  "Jadwal\n"
  "C1;-;07.00;12.00;2;1,2,3,4,5\n"
  "C2;-;07.00;12.00;2;1,2,3,4,5\n"
  "C3;R1;07.00;12.00;2;1,2,3,4,5\n"
)

NO_ROOMS = (
  "Ruangan\n"
  "\n"
  "Jadwal\n"
  "C1;-;07.00;12.00;2;1,2,3,4,5\n"
)

NO_COURSES = (
  "Ruangan\n"
  "R1;07.00;14.00;1,2,3,4,5\n"
  "\n"
  "Jadwal\n"
)

# C9 needs 5 hours but the only room is open 2 hours, so no room is compatible.
INVALID_COURSE = (
  "Ruangan\n"
  "R1;07.00;14.00;1,2,3,4,5\n"
  "R2;07.00;14.00;1,2,3,4,5\n"
  "\n"
  "Jadwal\n"
  "C1;-;07.00;12.00;2;1,2,3,4,5\n"
  "C2;-;07.00;12.00;2;1,2,3,4,5\n"
  "C9;-;07.00;09.00;5;1,2,3,4,5\n"
)

BAD_FORMAT = "this is not a test case file\n"


def write(tmp_path, text, name="input.txt"):
  path = tmp_path / name
  path.write_text(text, encoding="utf-8", newline="\n")
  return str(path)


@pytest.fixture(autouse=True)
def clean_state():
  worker.reset_state()
  yield
  worker.reset_state()


class FakeConn:
  def __init__(self):
    self.sent = []
    self.closed = False

  def send(self, message):
    self.sent.append(message)

  def close(self):
    self.closed = True


# ---------------------------------------------------------------- worker


def test_format_invalid_file_raises_worker_error(tmp_path):
  # Validates: Requirements 5.1, 5.2
  with pytest.raises(worker.WorkerError, match="file format is invalid"):
    worker.compute_result(write(tmp_path, BAD_FORMAT), "hill_climbing")


def test_run_job_reports_format_error_through_the_pipe(tmp_path):
  # Validates: Requirements 5.2
  conn = FakeConn()
  worker.run_job(write(tmp_path, BAD_FORMAT), "hill_climbing", conn)
  assert conn.sent == [("error", "The file format is invalid")]
  assert conn.closed


def test_undecodable_file_is_reported_as_invalid_format(tmp_path):
  # Validates: Requirements 5.2
  path = tmp_path / "input.txt"
  path.write_bytes(b"\xff\xfe\x00\x81\n")
  with pytest.raises(worker.WorkerError, match="file format is invalid"):
    worker.compute_result(str(path), "hill_climbing")


def test_no_rooms_names_rooms(tmp_path):
  # Validates: Requirements 5.3
  with pytest.raises(worker.WorkerError) as info:
    worker.compute_result(write(tmp_path, NO_ROOMS), "hill_climbing")
  assert "rooms" in str(info.value)
  assert "courses" not in str(info.value)


def test_no_courses_names_courses(tmp_path):
  # Validates: Requirements 5.3
  with pytest.raises(worker.WorkerError) as info:
    worker.compute_result(write(tmp_path, NO_COURSES), "hill_climbing")
  assert "courses" in str(info.value)
  assert "rooms" not in str(info.value)


def test_run_job_reports_missing_part_through_the_pipe(tmp_path):
  # Validates: Requirements 5.3
  conn = FakeConn()
  worker.run_job(write(tmp_path, NO_ROOMS), "hill_climbing", conn)
  assert conn.sent[0][0] == "error"
  assert "rooms" in conn.sent[0][1]


def test_invalid_course_is_listed_in_the_result(tmp_path):
  # Validates: Requirements 6.4
  result = worker.compute_result(write(tmp_path, INVALID_COURSE), "hill_climbing")
  assert result.invalid_courses == ["C9"]
  assert {e.course for e in result.entries} == {"C1", "C2"}


def test_valid_file_has_no_invalid_courses(tmp_path):
  # Validates: Requirements 6.4
  result = worker.compute_result(write(tmp_path, VALID), "hill_climbing")
  assert result.invalid_courses == []
  assert {e.course for e in result.entries} == {"C1", "C2", "C3"}


def test_run_job_sends_ok_with_result_dict(tmp_path):
  # Validates: Requirements 5.1, 6.4
  conn = FakeConn()
  worker.run_job(write(tmp_path, INVALID_COURSE), "hill_climbing", conn)
  kind, payload = conn.sent[0]
  assert kind == "ok"
  assert payload["invalid_courses"] == ["C9"]
  assert conn.closed


def test_unexpected_exception_propagates_from_run_job(tmp_path, monkeypatch):
  # Validates: Requirements 4.6 (the runner turns it into a generic failure)
  def boom(c, a):
    raise RuntimeError("boom")

  monkeypatch.setitem(worker.DISPATCH, "hill_climbing", boom)
  conn = FakeConn()
  with pytest.raises(RuntimeError):
    worker.run_job(write(tmp_path, VALID), "hill_climbing", conn)
  assert conn.sent == []
  assert conn.closed


def _fake_algorithm(calls, label, param=None):
  """Build a fake legacy algorithm class that records its construction."""

  class Fake:
    def __init__(self, c, a, *args):
      calls.append((label, type(c).__name__, type(a).__name__) + args)
      self.var = [CSPvar(0, "C1", 7, 8, 1, "R1", 0)]
      self.all_strings = [self.var]
      self.idx = 0

    def start(self):
      calls.append((label, "run"))

    simulate = start
    genetic_start = start

  return Fake


@pytest.mark.parametrize("algorithm, expected", [
  ("hill_climbing", [("hill_climbing", "allcourse", "allroom"), ("hill_climbing", "run")]),
  ("simulated_annealing",
   [("simulated_annealing", "allcourse", "allroom", 0.8), ("simulated_annealing", "run")]),
  ("genetic_algorithm",
   [("genetic_algorithm", "allcourse", "allroom", 400), ("genetic_algorithm", "run")]),
])
def test_dispatch_runs_only_the_selected_algorithm(tmp_path, monkeypatch, algorithm, expected):
  # Validates: Requirements 3.4
  calls = []
  monkeypatch.setattr(worker.hc, "hillclimbing", _fake_algorithm(calls, "hill_climbing"))
  monkeypatch.setattr(worker, "simulated_annealing", _fake_algorithm(calls, "simulated_annealing"))
  monkeypatch.setattr(worker, "genetic_algorithm", _fake_algorithm(calls, "genetic_algorithm"))

  result = worker.compute_result(write(tmp_path, VALID), algorithm)

  assert calls == expected
  assert [(e.course, e.room, e.day, e.start_hour, e.end_hour) for e in result.entries] == [
    ("C1", "R1", 1, 7, 8)
  ]


def test_dispatch_accepts_the_algorithm_enum(tmp_path, monkeypatch):
  # Validates: Requirements 3.4
  calls = []
  monkeypatch.setattr(worker, "simulated_annealing", _fake_algorithm(calls, "sa"))
  worker.compute_result(write(tmp_path, VALID), Algorithm.simulated_annealing)
  assert calls[0][0] == "sa"


def test_unknown_algorithm_is_rejected(tmp_path):
  # Validates: Requirements 3.4
  with pytest.raises(worker.WorkerError, match="Unknown algorithm"):
    worker.compute_result(write(tmp_path, VALID), "nope")


# ---------------------------------------------------------------- runner
# Worker targets run in a spawned child, so they must be module-level.


def fake_ok(path, algorithm, conn):
  conn.send(("ok", {"entries": [], "conflicts": 0, "rooms": [], "invalid_courses": []}))
  conn.close()


def fake_slow_ok(path, algorithm, conn):
  time.sleep(1.5)
  fake_ok(path, algorithm, conn)


def fake_hang(path, algorithm, conn):
  time.sleep(120)


def fake_raise(path, algorithm, conn):
  raise RuntimeError("secret internals at C:\\private\\path")


def fake_exit(path, algorithm, conn):
  os._exit(3)


def fake_bad_message(path, algorithm, conn):
  conn.send("garbage")
  conn.close()


def make_store(tmp_path):
  return JobStore(tmp_path / "jobs")


def new_job(store, text=VALID, algorithm=Algorithm.hill_climbing):
  return store.create(algorithm, text.encode("utf-8"))


async def wait_terminal(store, job_ids, timeout=90.0):
  end = time.monotonic() + timeout
  while time.monotonic() < end:
    jobs = [store.get(j) for j in job_ids]
    if all(j.status in (Status.succeeded, Status.failed) for j in jobs):
      return jobs
    await asyncio.sleep(0.05)
  raise AssertionError("jobs did not finish: %s" % [store.get(j).status for j in job_ids])


def run_one(store, runner, job):
  async def go():
    runner.submit(job.id)
    return (await wait_terminal(store, [job.id]))[0]

  return asyncio.run(go())


def test_runner_succeeds_with_the_real_worker(tmp_path):
  # Validates: Requirements 3.4, 5.1, 6.4
  store = make_store(tmp_path)
  job = new_job(store, INVALID_COURSE)
  done = run_one(store, JobRunner(store, 1), job)
  assert done.status == Status.succeeded
  assert done.result.invalid_courses == ["C9"]
  assert done.error is None


def test_runner_fails_job_on_invalid_format(tmp_path):
  # Validates: Requirements 5.1, 5.2
  store = make_store(tmp_path)
  job = new_job(store, BAD_FORMAT)
  done = run_one(store, JobRunner(store, 1), job)
  assert done.status == Status.failed
  assert done.error == "The file format is invalid"
  assert done.result is None


@pytest.mark.parametrize("text, missing", [(NO_ROOMS, "no room lines"), (NO_COURSES, "no course lines")])
def test_runner_fails_job_with_missing_part(tmp_path, text, missing):
  # Validates: Requirements 5.3, 6.4, 6.5
  store = make_store(tmp_path)
  job = new_job(store, text)
  done = run_one(store, JobRunner(store, 1), job)
  assert done.status == Status.failed
  assert done.error == "The file format is invalid"
  assert any(missing in issue.message for issue in done.validation_errors)


@pytest.mark.parametrize("target", [fake_raise, fake_exit, fake_bad_message])
def test_worker_crash_gives_generic_message(tmp_path, caplog, target):
  # Validates: Requirements 4.6
  store = make_store(tmp_path)
  job = new_job(store)
  done = run_one(store, JobRunner(store, 1, worker_target=target), job)
  assert done.status == Status.failed
  assert done.error == GENERIC_FAILURE
  assert "Traceback" not in done.error
  assert "secret" not in done.error
  assert "private" not in done.error
  assert "secret" not in (store.job_dir(job.id) / "job.json").read_text(encoding="utf-8")


def test_exception_in_runner_gives_generic_message(tmp_path, monkeypatch, caplog):
  # Validates: Requirements 4.6
  store = make_store(tmp_path)
  job = new_job(store)
  runner = JobRunner(store, 1)

  async def boom(*args, **kwargs):
    raise RuntimeError("secret internals at /private/path")

  monkeypatch.setattr(runner, "_run_worker", boom)
  done = run_one(store, runner, job)
  assert done.status == Status.failed
  assert done.error == GENERIC_FAILURE
  assert "secret" not in done.error and "Traceback" not in done.error
  # The detail is logged server-side only.
  assert any("secret internals" in (r.exc_text or "") or r.exc_info for r in caplog.records)


def test_deadline_kills_a_stuck_worker(tmp_path):
  # Validates: Requirements 4.7
  store = make_store(tmp_path)
  job = new_job(store)
  runner = JobRunner(store, 1, job_timeout=2.0, worker_target=fake_hang)
  started = time.monotonic()
  done = run_one(store, runner, job)
  elapsed = time.monotonic() - started
  assert done.status == Status.failed
  assert done.error == "Time limit of 2 seconds exceeded"
  assert elapsed < 30  # the 120 second sleep was cut short


def test_deadline_message_uses_the_configured_limit():
  # Validates: Requirements 4.7
  assert runner_module._time_limit_message(120.0) == "Time limit of 120 seconds exceeded"


def test_concurrency_cap_limits_running_jobs(tmp_path):
  # Validates: Requirements 10.1
  cap, total = 2, 5
  store = make_store(tmp_path)
  jobs = [new_job(store) for _ in range(total)]
  runner = JobRunner(store, cap, worker_target=fake_slow_ok)

  async def go():
    for j in jobs:
      runner.submit(j.id)
    peak = 0
    saw_waiting = False
    end = time.monotonic() + 120
    while time.monotonic() < end:
      statuses = [store.get(j.id).status for j in jobs]
      running = statuses.count(Status.running)
      peak = max(peak, running)
      assert running <= cap
      if running == cap and statuses.count(Status.pending) > 0:
        saw_waiting = True
      if all(s in (Status.succeeded, Status.failed) for s in statuses):
        break
      await asyncio.sleep(0.02)
    return peak, saw_waiting, [store.get(j.id) for j in jobs]

  peak, saw_waiting, done = asyncio.run(go())
  assert peak == cap
  assert saw_waiting  # extra Jobs stayed pending while the slots were busy
  assert [j.status for j in done] == [Status.succeeded] * total


def test_submit_does_not_block(tmp_path):
  # Validates: Requirements 4.1
  store = make_store(tmp_path)
  job = new_job(store)
  runner = JobRunner(store, 1, worker_target=fake_slow_ok)

  async def go():
    t0 = time.monotonic()
    runner.submit(job.id)
    submit_time = time.monotonic() - t0
    status_right_after = store.get(job.id).status
    # The event loop keeps ticking while the worker runs.
    ticks = 0
    while store.get(job.id).status not in (Status.succeeded, Status.failed):
      await asyncio.sleep(0.05)
      ticks += 1
    return submit_time, status_right_after, ticks

  submit_time, status_right_after, ticks = asyncio.run(go())
  assert submit_time < 0.5
  assert status_right_after == Status.pending
  assert ticks >= 5
  assert store.get(job.id).status == Status.succeeded
