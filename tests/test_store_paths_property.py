"""Property test for stored Job paths (Requirement 2.6)."""
import tempfile
import unittest
from pathlib import Path
from uuid import UUID

from hypothesis import given, settings, strategies as st

from scheduler_api.store import INPUT_NAME, JobStore
from scheduler_api.validators import Algorithm

HOSTILE = st.sampled_from([
  "../../etc/passwd", "..\\..\\windows\\system32", "C:\\evil.txt", "C:evil.txt",
  "/abs/path.txt", "\\\\server\\share\\x.txt", "a\x00b.txt", "..", ".", "",
  "input.txt", "job.json", "é/ü.txt", "日本語.txt", "\u202etxt.exe",
])
FILENAMES = st.one_of(HOSTILE, st.text(max_size=60))


class StoredPathProperty(unittest.TestCase):

  # Feature: reactive-ui-api, Property 5: Stored paths are server-generated and contained
  # **Validates: Requirements 2.6**
  @settings(max_examples=100, deadline=None)
  @given(FILENAMES, st.binary(max_size=64))
  def test_paths_are_server_generated_and_contained(self, filename, body):
    # JobStore.create has no filename parameter, so a client-supplied name
    # cannot reach a path; the filename is generated to model hostile input
    # arriving with the upload.
    with tempfile.TemporaryDirectory() as tmp:
      root = Path(tmp) / "jobs"
      store = JobStore(root)
      job = store.create(Algorithm.hill_climbing, input_bytes=body)
      path = store.input_path(job.id)

      self.assertTrue(path.resolve().is_relative_to(root.resolve()))
      self.assertEqual(path.name, INPUT_NAME)
      self.assertEqual(path.parent.parent.resolve(), root.resolve())
      self.assertEqual(UUID(path.parent.name), job.id)
      self.assertNotEqual(path.parent.name, filename)
      self.assertEqual(path.read_bytes(), body)
      self.assertEqual(
        sorted(p.relative_to(root).parts for p in root.rglob("*")),
        sorted([(path.parent.name,), (path.parent.name, INPUT_NAME),
                (path.parent.name, "job.json")]),
      )
