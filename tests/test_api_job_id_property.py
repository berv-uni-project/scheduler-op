"""Property test for malformed Job identifiers on GET /api/jobs/{job_id}."""
import tempfile
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from pydantic import TypeAdapter, ValidationError

from scheduler_api.main import create_app
from scheduler_api.settings import Settings

_tmp = tempfile.TemporaryDirectory()
_app = create_app(Settings(
  port=8000,
  job_dir=Path(_tmp.name),
  retention_hours=24,
  max_concurrent_jobs=1,
  max_unfinished_jobs=10,
  cors_origins=(),
))
_client = TestClient(_app)
_uuid_adapter = TypeAdapter(UUID)


def _is_valid_uuid(text):
  """True if Pydantic or the stdlib accepts the text as a UUID."""
  try:
    _uuid_adapter.validate_python(text)
    return True
  except ValidationError:
    pass
  try:
    UUID(text)
    return True
  except ValueError:
    return False


# Text without '/', surrogates and NUL; percent-encoded below so that '?', '#',
# '%', spaces and non-ASCII characters stay inside a single path segment.
_text = st.text(
  alphabet=st.characters(
    blacklist_characters="/\x00",
    blacklist_categories=("Cs",),
  ),
  min_size=1,
  max_size=60,
)

# Near-misses: a valid UUID that is truncated, extended or has a bad character.
_near_miss = st.uuids().flatmap(lambda u: st.sampled_from([
  str(u)[:-1],
  str(u) + "0",
  str(u)[:-1] + "g",
  str(u).replace("-", "_"),
  str(u) + "/x",
]))

segments = st.one_of(_text, _near_miss.map(lambda s: s.replace("/", ""))).filter(
  lambda s: s and s not in (".", "..") and not _is_valid_uuid(s)
)


# Feature: reactive-ui-api, Property 8: Malformed Job identifiers give 422
# **Validates: Requirements 4.9**
@settings(max_examples=100, deadline=None,
          suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(segments)
def test_malformed_job_identifiers_give_422(segment):
  response = _client.get("/api/jobs/" + quote(segment, safe=""))
  assert response.status_code == 422
  assert isinstance(response.json()["detail"], str)


def test_malformed_job_identifier_examples():
  for segment in ["abc", "123", "not-a-uuid", "0" * 31, "0" * 33]:
    assert _client.get("/api/jobs/" + segment).status_code == 422
