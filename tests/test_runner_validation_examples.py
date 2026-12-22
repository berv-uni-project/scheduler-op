"""Runner and API examples for input file format validation.

Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5, 6.4, 6.5, 6.7, 6.8, 7.3, 7.4,
8.3, 8.4
"""
import logging
import time
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from scheduler_api import runner as runner_module
from scheduler_api.main import create_app
from scheduler_api.runner import FORMAT_INVALID, GENERIC_FAILURE
from scheduler_api.settings import Settings

VALID = (
  "Ruangan\n"
  "R1;07.00;14.00;1,2,3,4,5\n"
  "\n"
  "Jadwal\n"
  "C1;-;07.00;12.00;2;1,2,3,4,5\n"
)

# Line 2 has a bad end time and line 5 has bad credits.
BAD = (
  "Ruangan\n"
  "R1;07.00;25.00;1,2,3,4,5\n"
  "\n"
  "Jadwal\n"
  "C1;-;07.00;12.00;x;1,2,3,4,5\n"
)

OK_PAYLOAD = {"entries": [], "conflicts": 0, "rooms": [], "invalid_courses": []}
SOURCE_URL = "http://8.8.8.8/case.txt"


@pytest.fixture
def worker_calls(monkeypatch):
  """Replace the worker spawn with a recorder that returns a successful result."""
  calls = []

  async def fake_run_worker(self, job_id, algorithm, deadline):
    calls.append(job_id)
    return ("ok", OK_PAYLOAD)

  monkeypatch.setattr(runner_module.JobRunner, "_run_worker", fake_run_worker)
  return calls


@pytest.fixture
def client(tmp_path):
  settings = Settings(
    port=8000,
    job_dir=tmp_path / "jobs",
    retention_hours=24,
    max_concurrent_jobs=2,
    max_unfinished_jobs=20,
    cors_origins=(),
  )
  with TestClient(create_app(settings)) as c:
    yield c


def wait_done(client, job_id, timeout=30.0):
  end = time.monotonic() + timeout
  while time.monotonic() < end:
    view = client.get(f"/api/jobs/{job_id}").json()
    if view["status"] in ("succeeded", "failed"):
      return view
    time.sleep(0.02)
  raise AssertionError("job did not finish")


def post_upload(client, text):
  resp = client.post("/api/jobs", files={"file": ("case.txt", text.encode(), "text/plain")})
  assert resp.status_code == 202
  return resp.json()["id"]


def use_source(monkeypatch, handler):
  """Make the runner fetch Source URLs through an httpx.MockTransport."""
  original = runner_module.fetch_source_url
  transport = httpx.MockTransport(handler)

  async def fetch(url, **kwargs):
    return await original(url, transport=transport, **kwargs)

  monkeypatch.setattr(runner_module, "fetch_source_url", fetch)


def test_bad_upload_fails_without_spawning_worker(client, worker_calls):
  # Validates: Requirements 1.1, 1.3, 6.4, 6.5, 6.7, 6.8
  view = wait_done(client, post_upload(client, BAD))
  assert worker_calls == []
  assert view["status"] == "failed"
  assert view["error"] == FORMAT_INVALID
  assert view["result"] is None
  assert [e["line"] for e in view["validation_errors"]] == [2, 5]
  assert all(e["message"] for e in view["validation_errors"])
  assert view["validation_error_total"] == 2


def test_bad_source_url_body_fails_without_spawning_worker(client, monkeypatch, worker_calls):
  # Validates: Requirements 1.2, 1.3, 6.8
  use_source(monkeypatch, lambda request: httpx.Response(200, content=BAD.encode()))
  resp = client.post("/api/jobs", data={"url": SOURCE_URL})
  assert resp.status_code == 202
  view = wait_done(client, resp.json()["id"])
  assert worker_calls == []
  assert view["status"] == "failed"
  assert view["error"] == FORMAT_INVALID
  assert [e["line"] for e in view["validation_errors"]] == [2, 5]
  assert view["validation_error_total"] == 2


def test_valid_upload_reaches_worker_and_carries_null(client, worker_calls):
  # Validates: Requirements 1.4, 6.8
  job_id = post_upload(client, VALID)
  view = wait_done(client, job_id)
  assert worker_calls == [uuid.UUID(job_id)]
  assert view["status"] == "succeeded"
  assert view["validation_errors"] is None
  assert view["validation_error_total"] is None


def test_valid_source_url_body_reaches_worker(client, monkeypatch, worker_calls):
  # Validates: Requirements 1.2, 1.4
  use_source(monkeypatch, lambda request: httpx.Response(200, content=VALID.encode()))
  resp = client.post("/api/jobs", data={"url": SOURCE_URL})
  view = wait_done(client, resp.json()["id"])
  assert len(worker_calls) == 1
  assert view["status"] == "succeeded"


def test_other_failed_jobs_carry_null(client, monkeypatch):
  # Validates: Requirements 6.8
  async def worker_error(self, job_id, algorithm, deadline):
    return ("error", "Time limit of 1 seconds exceeded")

  monkeypatch.setattr(runner_module.JobRunner, "_run_worker", worker_error)
  view = wait_done(client, post_upload(client, VALID))
  assert view["status"] == "failed"
  assert view["error"] == "Time limit of 1 seconds exceeded"
  assert view["validation_errors"] is None
  assert view["validation_error_total"] is None

  use_source(monkeypatch, lambda request: httpx.Response(404))
  resp = client.post("/api/jobs", data={"url": SOURCE_URL})
  view = wait_done(client, resp.json()["id"])
  assert view["status"] == "failed"
  assert view["validation_errors"] is None
  assert view["validation_error_total"] is None


def test_missing_input_file_gives_generic_failure(client, worker_calls, caplog):
  # Validates: Requirements 7.3
  from scheduler_api.validators import Algorithm
  store = client.app.state.store
  job = store.create(Algorithm.hill_climbing)  # no input.txt

  async def submit():  # the runner needs the app's running event loop
    client.app.state.runner.submit(job.id)

  with caplog.at_level(logging.ERROR):
    client.portal.call(submit)
    view = wait_done(client, job.id)
  assert worker_calls == []
  assert view["status"] == "failed"
  assert view["error"] == GENERIC_FAILURE
  assert "Traceback" not in view["error"]
  assert view["validation_errors"] is None
  assert view["validation_error_total"] is None


def test_raising_validator_gives_generic_failure(client, monkeypatch, worker_calls, caplog):
  # Validates: Requirements 7.4
  def boom(path):
    raise RuntimeError("secret internals at C:\\private\\path")

  monkeypatch.setattr(runner_module, "validate_file", boom)
  with caplog.at_level(logging.ERROR):
    view = wait_done(client, post_upload(client, VALID))
  assert worker_calls == []
  assert view["status"] == "failed"
  assert view["error"] == GENERIC_FAILURE
  assert "secret" not in str(view) and "Traceback" not in str(view)
  assert view["validation_errors"] is None
  assert any("secret internals" in (r.exc_text or "") for r in caplog.records)


def test_slow_validation_does_not_block_health(client, monkeypatch, worker_calls):
  # Validates: Requirements 1.5
  original = runner_module.validate_file

  def slow(path):
    time.sleep(1.5)
    return original(path)

  monkeypatch.setattr(runner_module, "validate_file", slow)
  job_id = post_upload(client, VALID)
  time.sleep(0.2)  # let the runner enter the validator
  started = time.monotonic()
  resp = client.get("/api/health")
  elapsed = time.monotonic() - started
  assert resp.status_code == 200
  assert elapsed < 1.0
  assert client.get(f"/api/jobs/{job_id}").json()["status"] == "running"
  assert wait_done(client, job_id)["status"] == "succeeded"


def test_openapi_lists_every_earlier_job_view_field(client):
  # Validates: Requirements 8.4
  props = client.get("/openapi.json").json()["components"]["schemas"]["JobView"]["properties"]
  for name in ("id", "status", "algorithm", "created_at", "result", "error"):
    assert name in props
  assert "validation_errors" in props
  assert "validation_error_total" in props
