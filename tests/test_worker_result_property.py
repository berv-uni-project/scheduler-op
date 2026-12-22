"""Property test for the worker's ScheduleResult.

# Feature: reactive-ui-api, Property 10: Schedule Result is self-consistent
"""
import contextlib
import os
import tempfile

from hypothesis import HealthCheck, assume, given, settings, strategies as st

from scheduler_api import worker
from scheduler_api.core.hill_climbing import CSPvar, gettotalconflictpersks

ALGORITHMS = ["hill_climbing", "simulated_annealing", "genetic_algorithm"]

GA_ATTEMPTS = 30

ROOM_NAMES = ["R1", "R2", "R3", "Lab"]

days_st = st.lists(st.integers(1, 5), min_size=1, max_size=5, unique=True).map(sorted)


@st.composite
def hour_window(draw):
  start = draw(st.integers(7, 15))
  end = draw(st.integers(start + 1, 17))
  return start, end


def fits(room, start, end, sks, cdays):
  _, rs, re_, rdays = room
  if not set(rdays) & set(cdays):
    return False
  return sks <= min(re_, end) - max(rs, start)


@st.composite
def case_strategy(draw):
  names = draw(st.lists(st.sampled_from(ROOM_NAMES), min_size=1, max_size=3, unique=True))
  rooms = []
  for name in names:
    start, end = draw(hour_window())
    rooms.append((name, start, end, draw(days_st)))
  courses = []
  # The legacy algorithms need at least two courses, and every course must
  # fit in some room (otherwise they crash instead of listing it as invalid).
  for i in range(draw(st.integers(2, 3))):
    start, end = draw(hour_window())
    sks = draw(st.integers(1, 3))
    constraint = draw(st.sampled_from(["-"] + names))
    cdays = draw(days_st)
    assume(any(fits(r, start, end, sks, cdays) for r in rooms))
    courses.append((f"C{i}", constraint, start, end, sks, cdays))
  return rooms, courses


def render(rooms, courses):
  def days(d):
    return ",".join(str(x) for x in d)

  lines = ["Ruangan"]
  for name, s, e, d in rooms:
    lines.append(f"{name};{s:02d}.00;{e:02d}.00;{days(d)}")
  lines += ["", "Jadwal"]
  for cid, con, s, e, sks, d in courses:
    lines.append(f"{cid};{con};{s:02d}.00;{e:02d}.00;{sks};{days(d)}")
  return "\n".join(lines) + "\n"


@settings(
  max_examples=100,
  deadline=None,
  suppress_health_check=[HealthCheck.too_slow],
)
@given(case=case_strategy(), algorithm=st.sampled_from(ALGORITHMS))
def test_schedule_result_is_self_consistent(case, algorithm):
  # Feature: reactive-ui-api, Property 10: Schedule Result is self-consistent
  # Validates: Requirements 6.1, 6.2, 6.3
  rooms, courses = case
  with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "input.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
      f.write(render(rooms, courses))
    result = None
    # The legacy genetic algorithm crashes in `mutation` (`self.action[loop]`
    # on a list) whenever the random walk picks a mutation. That bug is kept
    # on purpose (Req 12.2), so retry the random run and discard the example if
    # it never gets past it.
    attempts = GA_ATTEMPTS if algorithm == "genetic_algorithm" else 1
    for _ in range(attempts):
      try:
        result = worker.compute_result(path, algorithm)
        break
      except AttributeError as e:
        if algorithm != "genetic_algorithm" or "change" not in str(e):
          raise
      finally:
        worker.reset_state()
    assume(result is not None)

  room_names = [r.name for r in result.rooms]
  # Req 6.2: rooms equal the rooms parsed from the file.
  assert [(r.name, r.start_hour, r.end_hour, r.days) for r in result.rooms] == rooms

  # Req 6.1: every entry is well formed and uses a known room.
  for e in result.entries:
    assert 1 <= e.day <= 5
    assert e.start_hour <= e.end_hour
    assert e.room in room_names

  # Req 6.3: conflicts match the reference function over the returned entries.
  room_ids = {name: i for i, name in enumerate(room_names)}
  var = [
    CSPvar(i, e.course, e.start_hour, e.end_hour, e.day, e.room, room_ids[e.room])
    for i, e in enumerate(result.entries)
  ]
  assert result.conflicts == gettotalconflictpersks(var)
