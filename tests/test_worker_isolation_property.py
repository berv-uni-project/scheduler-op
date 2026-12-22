"""Property test: parser state does not leak between Jobs (worker level)."""
import multiprocessing
import os
import tempfile

from hypothesis import HealthCheck, given, settings, strategies as st

SPAWN = multiprocessing.get_context("spawn")
CHILD_TIMEOUT = 120


def _child(contents, conn):
  """Run each file in order in this fresh process; send the last result."""
  from scheduler_api.worker import compute_result
  result = None
  with tempfile.TemporaryDirectory() as tmp:
    for i, text in enumerate(contents):
      path = os.path.join(tmp, "input%d.txt" % i)
      with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write(text)
      result = compute_result(path, "hill_climbing")
  conn.send({
    "rooms": [r.model_dump() for r in result.rooms],
    "invalid_courses": list(result.invalid_courses),
  })
  conn.close()


def run_in_fresh_process(contents):
  parent, child = SPAWN.Pipe(duplex=False)
  p = SPAWN.Process(target=_child, args=(contents, child))
  p.start()
  child.close()
  try:
    assert parent.poll(CHILD_TIMEOUT), "worker process timed out"
    out = parent.recv()
  finally:
    p.join(5)
    if p.is_alive():
      p.terminate()
      p.join()
  assert p.exitcode == 0
  return out


def _hour(h):
  return "%02d.00" % h


def _days(days):
  return ",".join(str(d) for d in sorted(days))


day_sets = st.sets(st.integers(1, 5), min_size=1, max_size=5)


@st.composite
def case_files(draw):
  """A small valid Test Case File with 1-3 rooms and 1-4 courses.

  Some courses use '-' with a long duration so they can be invalid.
  """
  n_rooms = draw(st.integers(1, 3))
  rooms = []
  for i in range(n_rooms):
    start = draw(st.integers(7, 15))
    end = draw(st.integers(start + 1, 18))
    rooms.append(("R%d" % i, start, end, draw(day_sets)))
  n_courses = draw(st.integers(1, 4))
  courses = []
  for i in range(n_courses):
    if draw(st.booleans()):
      # Unconstrained room, free window: may end up as an invalid course.
      start = draw(st.integers(7, 15))
      end = draw(st.integers(start + 1, 18))
      room, days = "-", draw(day_sets)
    else:
      # Fixed room: the legacy initializer crashes when no room can host a
      # fixed-room course, so keep the course inside the room it names.
      room, r_start, r_end, r_days = draw(st.sampled_from(rooms))
      start = draw(st.integers(r_start, r_end - 1))
      end = draw(st.integers(start + 1, r_end))
      days = draw(st.sets(st.sampled_from(sorted(r_days)), min_size=1))
    duration = draw(st.integers(1, end - start))
    courses.append(("C%d" % i, room, start, end, duration, days))
  lines = ["Ruangan"]
  for name, s, e, days in rooms:
    lines.append("%s;%s;%s;%s" % (name, _hour(s), _hour(e), _days(days)))
  lines.append("")
  lines.append("Jadwal")
  for name, room, s, e, dur, days in courses:
    lines.append("%s;%s;%s;%s;%d;%s" % (name, room, _hour(s), _hour(e), dur, _days(days)))
  return "\n".join(lines) + "\n"


# Feature: reactive-ui-api, Property 9: Parser state does not leak between Jobs
# Validates: Requirements 5.4
# Each example spawns two Python processes, which is slow, so the test sets
# deadline=None. It still runs 100 examples.
@settings(
  max_examples=100,
  deadline=None,
  suppress_health_check=[HealthCheck.too_slow],
)
@given(a=case_files(), b=case_files())
def test_parser_state_does_not_leak_between_jobs(a, b):
  after_a = run_in_fresh_process([a, b])
  alone = run_in_fresh_process([b])
  assert after_a["rooms"] == alone["rooms"]
  assert after_a["invalid_courses"] == alone["invalid_courses"]
