"""End-to-end tests: each sample file and each algorithm through the real API and runner.

Validates: Requirements 3.4, 4.3, 12.1
"""
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scheduler_api.main import create_app
from scheduler_api.settings import Settings

DOCS = Path(__file__).resolve().parent.parent / "docs"
SAMPLES = ["Testcase.txt", "Testcase1.txt", "Testcase2.txt", "Testcase3.txt"]
ALGORITHMS = ["hill_climbing", "simulated_annealing", "genetic_algorithm"]
POLL_INTERVAL = 0.5
POLL_TIMEOUT = 180.0  # above the 120 second Job limit
TERMINAL = {"succeeded", "failed"}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
  settings = Settings(
    port=8000,
    job_dir=tmp_path_factory.mktemp("jobs"),
    retention_hours=24,
    max_concurrent_jobs=2,
    max_unfinished_jobs=20,
    cors_origins=(),
  )
  with TestClient(create_app(settings)) as c:
    yield c


def run_job(client, sample: str, algorithm: str) -> dict:
  data = (DOCS / sample).read_bytes()
  resp = client.post(
    "/api/jobs",
    files={"file": (sample, data, "text/plain")},
    data={"algorithm": algorithm},
  )
  assert resp.status_code == 202, resp.text
  job_id = resp.json()["id"]
  deadline = time.monotonic() + POLL_TIMEOUT
  while True:
    view = client.get(f"/api/jobs/{job_id}").json()
    if view["status"] in TERMINAL:
      return view
    assert time.monotonic() < deadline, f"Job {job_id} did not finish: {view}"
    time.sleep(POLL_INTERVAL)


@pytest.mark.parametrize("algorithm", ALGORITHMS)
@pytest.mark.parametrize("sample", SAMPLES)
def test_sample_file_succeeds(client, sample, algorithm):
  view = run_job(client, sample, algorithm)
  assert view["status"] == "succeeded", view.get("error")
  assert view["algorithm"] == algorithm
  result = view["result"]
  assert result is not None
  assert result["rooms"]
  assert isinstance(result["conflicts"], int)
  assert isinstance(result["entries"], list)
