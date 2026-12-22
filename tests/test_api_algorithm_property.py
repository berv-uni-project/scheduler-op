"""Property test for the `algorithm` form field of POST /api/jobs."""
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from scheduler_api.main import create_app
from scheduler_api.settings import Settings
from scheduler_api.validators import Algorithm

VALID = [a.value for a in Algorithm]
URL = "http://example.com/testcase.txt"


class NoOpRunner:
  """Stands in for JobRunner so no job is ever executed."""

  def __init__(self):
    self.submitted = []

  def submit(self, job_id):
    self.submitted.append(job_id)


_tmp = tempfile.TemporaryDirectory()
_app = create_app(Settings(
  port=8000,
  job_dir=Path(_tmp.name),
  retention_hours=24,
  max_concurrent_jobs=1,
  max_unfinished_jobs=10**9,
  cors_origins=(),
))
_app.state.runner = NoOpRunner()
_client = TestClient(_app)

# An empty value means "not chosen" and selects the default, so it is not
# an invalid algorithm; it is covered by the example test below.
invalid_algorithms = st.text().filter(lambda s: s != "" and s not in VALID)


def _post(algorithm):
  return _client.post("/api/jobs", data={"url": URL, "algorithm": algorithm})


# Feature: reactive-ui-api, Property 6: Algorithm field accepts exactly the three values
# **Validates: Requirements 3.1, 3.3**
@settings(max_examples=100, deadline=None,
          suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.one_of(st.sampled_from(VALID), invalid_algorithms))
def test_algorithm_field_accepts_exactly_three_values(value):
  response = _post(value)
  if value in VALID:
    assert response.status_code == 202
  else:
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)


def test_algorithm_field_edge_values():
  for value in ["Hill_Climbing", " hill_climbing", "hill_climbing ", "hill-climbing", "\x00"]:
    assert _post(value).status_code == 422
  assert _post("").status_code == 202
  assert _client.post("/api/jobs", data={"url": URL}).status_code == 202
