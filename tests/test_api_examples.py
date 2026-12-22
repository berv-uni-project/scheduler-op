"""Example tests for the HTTP API using TestClient and a stub runner.

Validates: Requirements 1.1, 2.1, 2.2, 2.3, 2.5, 3.2, 4.8, 6.5, 9.1, 9.3,
10.2, 10.3, 11.4, 11.5
"""
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scheduler_api.main import create_app
from scheduler_api.settings import Settings
from scheduler_api.validators import MAX_BYTES

ALLOWED_ORIGIN = "http://allowed.example"
BLOCKED_ORIGIN = "http://blocked.example"
TXT = ("case.txt", b"anything", "text/plain")


class StubRunner:
  """Records submitted job ids and never starts a process or touches the network."""

  def __init__(self):
    self.submitted = []

  def submit(self, job_id):
    self.submitted.append(job_id)


def make_client(tmp_path: Path, **overrides) -> TestClient:
  values = dict(
    port=8000,
    job_dir=tmp_path / "jobs",
    retention_hours=24,
    max_concurrent_jobs=2,
    max_unfinished_jobs=20,
    cors_origins=(ALLOWED_ORIGIN,),
  )
  values.update(overrides)
  app = create_app(Settings(**values))
  app.state.runner = StubRunner()
  return TestClient(app)


@pytest.fixture
def client(tmp_path):
  with make_client(tmp_path) as c:
    yield c


def test_create_via_url(client):
  resp = client.post("/api/jobs", data={"url": "https://example.com/a.txt"})
  assert resp.status_code == 202
  job_id = uuid.UUID(resp.json()["id"])
  assert client.app.state.runner.submitted == [job_id]
  view = client.get(f"/api/jobs/{job_id}").json()
  assert view["status"] == "pending"
  assert view["id"] == str(job_id)


def test_create_via_upload(client):
  resp = client.post("/api/jobs", files={"file": TXT},
                     data={"algorithm": "genetic_algorithm"})
  assert resp.status_code == 202
  view = client.get(f"/api/jobs/{resp.json()['id']}").json()
  assert view["status"] == "pending"
  assert view["algorithm"] == "genetic_algorithm"


def test_both_inputs_rejected(client):
  resp = client.post("/api/jobs", files={"file": TXT},
                     data={"url": "https://example.com/a.txt"})
  assert resp.status_code == 422
  assert isinstance(resp.json()["detail"], str)


def test_neither_input_rejected(client):
  resp = client.post("/api/jobs", data={})
  assert resp.status_code == 422
  assert isinstance(resp.json()["detail"], str)


def test_default_algorithm_is_hill_climbing(client):
  resp = client.post("/api/jobs", data={"url": "https://example.com/a.txt"})
  view = client.get(f"/api/jobs/{resp.json()['id']}").json()
  assert view["algorithm"] == "hill_climbing"


def test_upload_at_limit_accepted(client):
  big = ("big.txt", b"a" * MAX_BYTES, "text/plain")
  assert client.post("/api/jobs", files={"file": big}).status_code == 202


def test_upload_over_limit_gives_413(client):
  big = ("big.txt", b"a" * (MAX_BYTES + 1), "text/plain")
  assert client.post("/api/jobs", files={"file": big}).status_code == 413


def test_unknown_job_gives_404(client):
  assert client.get(f"/api/jobs/{uuid.uuid4()}").status_code == 404


def test_no_list_endpoint(client):
  client.post("/api/jobs", data={"url": "https://example.com/a.txt"})
  for path in ("/api/jobs", "/api/jobs/"):
    resp = client.get(path)
    assert resp.status_code in (404, 405)
    assert "id" not in resp.text or resp.status_code == 405


def test_no_auth_required(client):
  # No credentials or cookies are sent anywhere in these tests.
  resp = client.post("/api/jobs", data={"url": "https://example.com/a.txt"})
  assert resp.status_code == 202
  assert client.get(f"/api/jobs/{resp.json()['id']}").status_code == 200
  assert client.get("/api/health").status_code == 200


def test_cors_allowed_origin(client):
  resp = client.get("/api/health", headers={"Origin": ALLOWED_ORIGIN})
  assert resp.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN


def test_cors_disallowed_origin_has_no_headers(client):
  resp = client.get("/api/health", headers={"Origin": BLOCKED_ORIGIN})
  assert resp.status_code == 200
  assert not any(k.lower().startswith("access-control-") for k in resp.headers)


def test_cors_headers_absent_when_allow_list_empty(tmp_path):
  with make_client(tmp_path, cors_origins=()) as c:
    resp = c.get("/api/health", headers={"Origin": ALLOWED_ORIGIN})
    assert not any(k.lower().startswith("access-control-") for k in resp.headers)


def test_unfinished_limit_gives_429(tmp_path):
  with make_client(tmp_path, max_unfinished_jobs=1) as c:
    data = {"url": "https://example.com/a.txt"}
    assert c.post("/api/jobs", data=data).status_code == 202
    resp = c.post("/api/jobs", data=data)
    assert resp.status_code == 429
    assert len(c.app.state.runner.submitted) == 1


def test_health(client):
  resp = client.get("/api/health")
  assert resp.status_code == 200
  assert resp.json() == {"status": "ok"}


def test_static_root_served_from_same_origin(client):
  resp = client.get("/")
  assert resp.status_code == 200
  assert "text/html" in resp.headers["content-type"]


def test_openapi_contains_result_schema(client):
  resp = client.get("/openapi.json")
  assert resp.status_code == 200
  schemas = resp.json()["components"]["schemas"]
  assert {"ScheduleResult", "EntryOut", "RoomOut", "JobView"} <= set(schemas)
  assert {"entries", "conflicts", "rooms", "invalid_courses"} <= set(
    schemas["ScheduleResult"]["properties"])
