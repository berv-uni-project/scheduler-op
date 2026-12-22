"""Characterization tests for the relocated core modules.

Each case seeds `random`, runs one algorithm from `scheduler_api.core` on one
sample file and compares the result to `tests/fixtures/baseline.json`, which
was recorded from the legacy modules (see `tests/fixtures/generate_baseline.py`).
Records with an `error` field are legacy crashes; the relocated code must raise
the same exception type and message.
"""
import contextlib
import io
import json
import os
import random

import pytest

from scheduler_api.core import hill_climbing as hc
from scheduler_api.core.bacafilez import Bacafile
from scheduler_api.core.class_cons import allcourse, allroom
from scheduler_api.core.genetic_algorithm import genetic_algorithm
from scheduler_api.core.simulated_annealing import simulated_annealing

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
with open(
  os.path.join(ROOT, "tests", "fixtures", "baseline.json"), encoding="utf-8"
) as _f:
  BASELINE = json.load(_f)


def reset_state():
  """Clear the class-level parser state and the module-level invalid list."""
  allcourse.courselist.clear()
  allcourse.id = 0
  allroom.roomlist.clear()
  allroom.id = 0
  hc.invalid_course = []


def entries_of(var):
  return [
    {
      "course": v.course,
      "room": v.room,
      "day": v.day,
      "start_hour": v.start,
      "end_hour": v.end,
    }
    for v in var
  ]


def rooms_of(rooml):
  return [
    {
      "name": r.room_id,
      "start_hour": r.start,
      "end_hour": r.end,
      "days": [d for d in range(1, 6) if r.validday.day[d]],
    }
    for r in rooml.roomlist
  ]


def run_algorithm(algorithm, path, seed):
  b = Bacafile()
  assert b.checkFormat(path)
  c = allcourse(path, b)
  a = allroom(path, b)
  random.seed(seed)
  with contextlib.redirect_stdout(io.StringIO()):
    if algorithm == "hill_climbing":
      x = hc.hillclimbing(c, a)
      x.start()
      var = x.var
    elif algorithm == "simulated_annealing":
      x = simulated_annealing(c, a, 0.8)
      x.simulate()
      var = x.var
    else:
      x = genetic_algorithm(c, a, 400)
      x.genetic_start()
      var = x.all_strings[x.idx]
  return {
    "seed": seed,
    "conflicts": hc.gettotalconflictpersks(var),
    "entries": entries_of(var),
    "rooms": rooms_of(a),
    "invalid_courses": [co.courseid for co in hc.invalid_course],
  }


@pytest.fixture(autouse=True)
def clean_state():
  reset_state()
  yield
  reset_state()


@pytest.mark.parametrize("key", sorted(BASELINE))
def test_matches_baseline(key):
  name, algorithm, seed = key.split("|")
  expected = BASELINE[key]
  path = os.path.join(ROOT, "docs", name)
  if "error" in expected:
    with pytest.raises(Exception) as info:
      run_algorithm(algorithm, path, int(seed))
    assert type(info.value).__name__ == expected["error"]["type"]
    assert str(info.value) == expected["error"]["message"]
  else:
    assert run_algorithm(algorithm, path, int(seed)) == expected
