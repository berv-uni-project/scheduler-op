"""Property test for Job status transitions (Requirement 4.5)."""
import tempfile
import unittest

from hypothesis import given, settings, strategies as st

from scheduler_api.schemas import ScheduleResult, Status
from scheduler_api.store import JobStore
from scheduler_api.validators import Algorithm

ALLOWED_PAIRS = {
  (Status.pending, Status.running),
  (Status.running, Status.succeeded),
  (Status.running, Status.failed),
}

EMPTY_RESULT = ScheduleResult(entries=[], conflicts=0, rooms=[], invalid_courses=[])


class StatusTransitionProperty(unittest.TestCase):

  # Feature: reactive-ui-api, Property 7: Job status transitions follow the allowed order
  # **Validates: Requirements 4.5**
  @settings(max_examples=100, deadline=None)
  @given(st.lists(st.sampled_from(list(Status)), max_size=15))
  def test_only_allowed_transitions_apply(self, requested):
    with tempfile.TemporaryDirectory() as root:
      store = JobStore(root)
      job = store.create(Algorithm.hill_climbing, input_bytes=b"x")
      current = Status.pending
      self.assertEqual(store.get(job.id).status, current)
      for new in requested:
        applied = store.transition(
          job.id,
          new,
          result=EMPTY_RESULT if new == Status.succeeded else None,
          error="boom" if new == Status.failed else None,
        )
        self.assertEqual(applied, (current, new) in ALLOWED_PAIRS)
        stored = store.get(job.id).status
        if applied:
          current = new
        self.assertEqual(stored, current)
