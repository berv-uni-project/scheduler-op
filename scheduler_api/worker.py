"""Worker: runs one scheduling Job, normally inside a child process.

`run_job` is the child-process entry point and reports through a Pipe
connection. `compute_result` does the same work in-process and is used by
tests. Expected failures (bad format, no rooms, no courses) raise
`WorkerError`; any other exception from the legacy code propagates unchanged
so the runner can turn it into a generic failure.
"""
import contextlib
import io

from scheduler_api.core import hill_climbing as hc
from scheduler_api.core.bacafilez import Bacafile
from scheduler_api.core.class_cons import allcourse, allroom
from scheduler_api.core.genetic_algorithm import genetic_algorithm
from scheduler_api.core.simulated_annealing import simulated_annealing
from scheduler_api.schemas import EntryOut, RoomOut, ScheduleResult

ANNEALING_PARAMETER = 0.8
GENETIC_POPULATION = 400


class WorkerError(Exception):
  """A user-facing failure; the message is safe to show to the client."""


def reset_state():
  """Clear the class-level parser state and the module-level invalid list."""
  allcourse.courselist.clear()
  allcourse.id = 0
  allroom.roomlist.clear()
  allroom.id = 0
  hc.invalid_course = []


def _run_hill_climbing(c, a):
  x = hc.hillclimbing(c, a)
  x.start()
  return x.var


def _run_simulated_annealing(c, a):
  x = simulated_annealing(c, a, ANNEALING_PARAMETER)
  x.simulate()
  return x.var


def _run_genetic_algorithm(c, a):
  x = genetic_algorithm(c, a, GENETIC_POPULATION)
  x.genetic_start()
  return x.all_strings[x.idx]


DISPATCH = {
  "hill_climbing": _run_hill_climbing,
  "simulated_annealing": _run_simulated_annealing,
  "genetic_algorithm": _run_genetic_algorithm,
}


def _build_result(var, rooml):
  return ScheduleResult(
    entries=[
      EntryOut(
        course=v.course,
        room=v.room,
        day=v.day,
        start_hour=v.start,
        end_hour=v.end,
      )
      for v in var
    ],
    conflicts=hc.gettotalconflictpersks(var),
    rooms=[
      RoomOut(
        name=r.room_id,
        start_hour=r.start,
        end_hour=r.end,
        days=[d for d in range(1, 6) if r.validday.day[d]],
      )
      for r in rooml.roomlist
    ],
    invalid_courses=[co.courseid for co in hc.invalid_course],
  )


def compute_result(path, algorithm):
  """Run `algorithm` on the file at `path` and return a ScheduleResult.

  Raises WorkerError for an invalid format, no rooms or no courses. Any other
  exception from the parser or an algorithm propagates.
  """
  algorithm = getattr(algorithm, "value", algorithm)
  run = DISPATCH.get(algorithm)
  if run is None:
    raise WorkerError("Unknown algorithm")
  reset_state()
  b = Bacafile()
  try:
    format_ok = b.checkFormat(path)
  except UnicodeDecodeError:
    format_ok = False
  if not format_ok:
    raise WorkerError("The file format is invalid")
  c = allcourse(path, b)
  a = allroom(path, b)
  missing = []
  if a.maxID() == 0:
    missing.append("rooms")
  if c.maxID() == 0:
    missing.append("courses")
  if missing:
    raise WorkerError("The file contains no " + " and no ".join(missing))
  # The legacy algorithms print progress; keep the child's stdout clean.
  with contextlib.redirect_stdout(io.StringIO()):
    var = run(c, a)
  return _build_result(var, a)


def run_job(path, algorithm, conn):
  """Child-process entry point: send ("ok", dict) or ("error", message).

  Unexpected exceptions are not caught here; the process exits abnormally and
  the runner reports a generic failure.
  """
  try:
    try:
      result = compute_result(path, algorithm)
    except WorkerError as e:
      conn.send(("error", str(e)))
      return
    conn.send(("ok", result.model_dump()))
  finally:
    conn.close()
