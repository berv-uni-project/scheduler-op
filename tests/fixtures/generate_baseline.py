"""Record characterization baselines from the legacy modules.

HISTORICAL: `scheduler_op/` was removed from the working tree in the Django
removal. This script only runs after restoring it from git history, for example
`git checkout <commit-before-removal> -- scheduler_op`. The committed
`baseline.json` is what the tests use, so the script is not needed to run them.

Run from the repository root with the legacy modules restored in
`scheduler_op/`:

  python tests/fixtures/generate_baseline.py

Writes `tests/fixtures/baseline.json`. Each record holds the seed, the conflict
total from `gettotalconflictpersks`, the entry list, the room list and the
invalid courses. When an algorithm raises, the record stores the exception
type and message in `error` instead.

The legacy modules crashed on 10 of the 24 cases. Three bugs were later fixed in
`scheduler_api/core/`: `initialize` checked `R is None` where it should check
for an empty list, `selection` indexed past the end when every fitness value
was <= 0, and `mutation` read `self.action.change` on a list. Those 10 records
were re-recorded from the fixed `scheduler_api.core` code with the same seeds.
The other 14 records are still the legacy output, which the fixes do not change.
Running this script against `scheduler_op/` reproduces the old `error` records.
"""
import contextlib
import io
import json
import os
import random
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from scheduler_op import hill_climbing as hc  # noqa: E402
from scheduler_op.bacafilez import Bacafile  # noqa: E402
from scheduler_op.class_cons import allcourse, allroom  # noqa: E402
from scheduler_op.genetic_algorithm import genetic_algorithm  # noqa: E402
from scheduler_op.simulated_annealing import simulated_annealing  # noqa: E402

FILES = ["Testcase.txt", "Testcase1.txt", "Testcase2.txt", "Testcase3.txt"]
SEEDS = [1, 2]
# Same parameters as the legacy view: 0.8 for annealing, 400 strings for GA.
ALGORITHMS = ["hill_climbing", "simulated_annealing", "genetic_algorithm"]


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


def run(algorithm, path, seed):
  b = Bacafile()
  if not b.checkFormat(path):
    return {"error": "format check failed"}
  c = allcourse(path, b)
  a = allroom(path, b)
  random.seed(seed)
  record = {"seed": seed}
  try:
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
    record["conflicts"] = hc.gettotalconflictpersks(var)
    record["entries"] = entries_of(var)
    record["rooms"] = rooms_of(a)
    record["invalid_courses"] = [co.courseid for co in hc.invalid_course]
  except Exception as e:  # recorded as part of the legacy behavior
    record["error"] = {"type": type(e).__name__, "message": str(e)}
  return record


def main():
  baseline = {}
  for name in FILES:
    path = os.path.join(ROOT, "docs", name)
    for algorithm in ALGORITHMS:
      for seed in SEEDS:
        key = "%s|%s|%d" % (name, algorithm, seed)
        baseline[key] = run(algorithm, path, seed)
        r = baseline[key]
        print(key, r.get("conflicts", r.get("error")), file=sys.stderr)
  out = os.path.join(ROOT, "tests", "fixtures", "baseline.json")
  with open(out, "w", encoding="utf-8", newline="\n") as f:
    json.dump(baseline, f, indent=2, sort_keys=True)
    f.write("\n")


if __name__ == "__main__":
  main()
