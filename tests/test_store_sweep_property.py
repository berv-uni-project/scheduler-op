"""Property test for the retention sweep (Requirement 8.2)."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from hypothesis import given, settings, strategies as st

from scheduler_api.store import JobStore
from scheduler_api.validators import Algorithm

NOW = st.datetimes(
  min_value=datetime(2001, 1, 1), max_value=datetime(2100, 1, 1),
  timezones=st.just(timezone.utc),
)
RETENTION_SECONDS = st.integers(min_value=1, max_value=10**6)
# Ages straddle the retention period; negative ages are creation times in the future.
AGE_OFFSETS = st.lists(st.integers(min_value=-1000, max_value=2 * 10**6), max_size=8)


def snapshot(directory: Path) -> dict:
  return {p.name: p.read_bytes() for p in directory.iterdir()}


class RetentionSweepProperty(unittest.TestCase):

  # Feature: reactive-ui-api, Property 11: Retention sweep removes exactly the expired Jobs
  # **Validates: Requirements 8.2**
  @settings(max_examples=100, deadline=None)
  @given(NOW, RETENTION_SECONDS, AGE_OFFSETS, st.booleans())
  def test_sweep_removes_exactly_expired_jobs(self, now, retention_s, ages, at_boundary):
    retention = timedelta(seconds=retention_s)
    if at_boundary:
      ages = ages + [retention_s, retention_s + 1]
    with tempfile.TemporaryDirectory() as tmp:
      root = Path(tmp) / "jobs"
      store = JobStore(root)

      expired, kept = {}, {}
      for index, age in enumerate(ages):
        job = store.create(Algorithm.hill_climbing, input_bytes=b"input %d" % index)
        job.created_at = now - timedelta(seconds=age)
        store._write(job)
        (expired if age > retention_s else kept)[job.id] = snapshot(store.job_dir(job.id))

      removed = store.sweep(now, retention)

      self.assertEqual(set(removed), set(expired))
      for job_id in expired:
        self.assertFalse(store.job_dir(job_id).exists())
        self.assertIsNone(store.get(job_id))
      for job_id, before in kept.items():
        self.assertEqual(snapshot(store.job_dir(job_id)), before)
        self.assertIsNotNone(store.get(job_id))
      self.assertEqual(
        sorted(p.name for p in root.iterdir()),
        sorted(str(job_id) for job_id in kept),
      )

      # Idempotent: a second sweep removes nothing and changes nothing.
      self.assertEqual(store.sweep(now, retention), [])
      self.assertEqual(
        sorted(p.name for p in root.iterdir()),
        sorted(str(job_id) for job_id in kept),
      )
      for job_id, before in kept.items():
        self.assertEqual(snapshot(store.job_dir(job_id)), before)
