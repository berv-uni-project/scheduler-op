"""Property tests for scheduler_api.file_validator.

Shared generators for valid files come first. Later tests append below.
"""
import unittest
from hypothesis import given, settings, strategies as st
from scheduler_api.file_validator import validate_text

# ---------------------------------------------------------------- generators

# IDs: non-empty, no whitespace, no ';'. '-' is excluded so it never
# collides with the "any room" constraint.
_ID_ALPHABET = st.characters(
  whitelist_categories=("Lu", "Ll", "Nd"), max_codepoint=0x7F
)
ids = st.text(_ID_ALPHABET, min_size=1, max_size=8)


def fmt_time(minutes):
  return "%02d.%02d" % divmod(minutes, 60)


@st.composite
def time_windows(draw):
  """(start, end) Time_Value strings with start < end."""
  start = draw(st.integers(0, 24 * 60 - 2))
  end = draw(st.integers(start + 1, 24 * 60 - 1))
  return fmt_time(start), fmt_time(end)


days = st.lists(
  st.integers(1, 5), min_size=1, max_size=5, unique=True
).map(lambda ds: ",".join(str(d) for d in ds))


@st.composite
def room_records(draw):
  start, end = draw(time_windows())
  return (draw(ids), start, end, draw(days))


@st.composite
def valid_files(draw):
  """Return (room_lines, course_lines) of a valid Test_Case_File.

  Room IDs and course IDs may repeat. Credits may exceed the window.
  """
  rooms = draw(st.lists(room_records(), min_size=1, max_size=6))
  room_ids = [r[0] for r in rooms]
  courses = []
  for _ in range(draw(st.integers(1, 6))):
    start, end = draw(time_windows())
    courses.append((
      draw(ids),
      draw(st.sampled_from(["-"] + room_ids)),
      start,
      end,
      str(draw(st.integers(1, 30))),
      draw(days),
    ))
  return (
    [";".join(r) for r in rooms],
    [";".join(c) for c in courses],
  )


def render(room_lines, course_lines, newline="\n", trailing_newline=True):
  lines = ["Ruangan"] + room_lines + ["Jadwal"] + course_lines
  text = newline.join(lines)
  return text + newline if trailing_newline else text


# ---------------------------------------------------------------- properties

def _mixed_case(draw, word):
  return "".join(
    c.upper() if draw(st.booleans()) else c.lower() for c in word
  )


@st.composite
def harmless_variations(draw):
  rooms, courses = draw(valid_files())
  # Repeat room lines and course lines (Req 5.7, 5.8).
  rooms = rooms + [draw(st.sampled_from(rooms)) for _ in range(draw(st.integers(0, 3)))]
  courses = courses + [draw(st.sampled_from(courses)) for _ in range(draw(st.integers(0, 3)))]
  lines = (
    [_mixed_case(draw, "Ruangan")] + rooms
    + [_mixed_case(draw, "Jadwal")] + courses
  )
  # Insert blank lines anywhere after the first line, and at the end
  # (Req 2.5).
  out = [lines[0]]
  for line in lines[1:]:
    out.extend([""] * draw(st.integers(0, 2)))
    out.append(line)
  out.extend([""] * draw(st.integers(0, 3)))
  newline = draw(st.sampled_from(["\n", "\r\n"]))
  text = newline.join(out)
  if draw(st.booleans()):
    text += newline
  return text


class HarmlessVariationsTest(unittest.TestCase):
  # Feature: input-file-format-validation, Property 1: Harmless variations are accepted
  # Validates: Requirements 2.5, 2.6, 2.7, 5.7, 5.8
  @settings(max_examples=100, deadline=None)
  @given(harmless_variations())
  def test_harmless_variations_are_accepted(self, text):
    self.assertEqual(validate_text(text), [])


if __name__ == "__main__":
  unittest.main()


class StructuralDamageTest(unittest.TestCase):
  # Feature: input-file-format-validation, Property 2: Structural damage is rejected
  # Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.9
  @staticmethod
  @st.composite
  def _damaged_files(draw):
    rooms, courses = draw(valid_files())
    kind = draw(st.sampled_from([
      "no_room_header", "no_schedule_header", "dup_schedule_header",
      "no_rooms", "no_courses", "room_after_schedule",
    ]))
    lines = None
    if kind == "no_room_header":
      lines = rooms + ["Jadwal"] + courses
    elif kind == "no_schedule_header":
      lines = ["Ruangan"] + rooms + courses
    elif kind == "dup_schedule_header":
      lines = ["Ruangan"] + rooms + ["Jadwal"] + courses
      idx = draw(st.integers(1 + len(rooms), len(lines)))
      lines.insert(idx, "Jadwal")
    elif kind == "no_rooms":
      lines = ["Ruangan", "Jadwal"] + courses
    elif kind == "no_courses":
      lines = ["Ruangan"] + rooms + ["Jadwal"]
    else:
      moved = draw(st.sampled_from(rooms))
      pos = draw(st.integers(0, len(courses)))
      after = list(courses)
      after.insert(pos, moved)
      lines = ["Ruangan"] + rooms + ["Jadwal"] + after
    newline = draw(st.sampled_from(["\n", "\r\n"]))
    return newline.join(lines) + newline

  @settings(max_examples=100, deadline=None)
  @given(_damaged_files.__func__())
  def test_structural_damage_is_rejected(self, text):
    self.assertNotEqual(validate_text(text), [])


# ---------------------------------------------------------------- property 4

class StartPrecedesEndTest(unittest.TestCase):
  # Feature: input-file-format-validation, Property 4: Start must precede end
  # Validates: Requirements 3.4, 4.5
  @settings(max_examples=150, deadline=None)
  @given(
    st.integers(0, 24 * 60 - 1),
    st.integers(0, 24 * 60 - 1),
    st.sampled_from(["room", "course"]),
    ids,
    days,
  )
  def test_line_accepted_iff_start_before_end(self, a, b, kind, ident, day_list):
    start, end = fmt_time(a), fmt_time(b)
    if kind == "room":
      rooms = [";".join((ident, start, end, day_list))]
      courses = [";".join(("C1", "-", "08.00", "09.00", "1", day_list))]
    else:
      rooms = [";".join((ident, "00.00", "23.59", day_list))]
      courses = [";".join(("C1", "-", start, end, "1", day_list))]
    errors = validate_text(render(rooms, courses))
    if a < b:
      self.assertEqual(errors, [])
    else:
      self.assertTrue(errors)
      # Header is line 1, room line is line 2, "Jadwal" line 3, course line 4.
      self.assertEqual({e.line for e in errors}, {2 if kind == "room" else 4})


# ---------------------------------------------------------------- Property 3

import re as _re_p3

_P3_TIME_RE = _re_p3.compile(r"([01][0-9]|2[0-3])\.([0-5][0-9])")
_P3_PLAIN = st.characters(min_codepoint=33, max_codepoint=126, blacklist_characters=";")


@st.composite
def _p3_time_candidates(draw):
  """Time-like strings, mostly near the valid pattern, plus free text."""
  near = st.builds(
    lambda h, sep, m: "%02d%s%02d" % (h, sep, m) if sep is not None else "%02d%02d" % (h, m),
    st.integers(0, 99), st.sampled_from([".", ":", ",", "-", None]), st.integers(0, 99),
  )
  loose = st.builds(
    lambda h, sep, m: "%s%s%s" % (h, sep, m),
    st.integers(0, 120), st.sampled_from([".", ":"]), st.integers(0, 120),
  )
  free = st.text(_P3_PLAIN, min_size=0, max_size=8)
  return draw(st.one_of(near, loose, free))


class TimeValueValidityTest(unittest.TestCase):
  # Feature: input-file-format-validation, Property 3: Time_Value validity
  # Validates: Requirements 3.3, 4.4, 5.1, 5.4, 5.5
  @settings(max_examples=200, deadline=None)
  @given(_p3_time_candidates(), st.sampled_from(["room_start", "room_end", "course_start", "course_end"]))
  def test_time_field_accepted_iff_hh_mm(self, candidate, position):
    # Keep the other time of the pair valid and ordered around the candidate.
    if position.endswith("start"):
      start, end = candidate, "23.59"
    else:
      start, end = "00.00", candidate
    valid = _P3_TIME_RE.fullmatch(candidate) is not None
    if valid and (candidate == "23.59" if position.endswith("start") else candidate == "00.00"):
      return  # would equal its partner, which is a Property 4 concern
    if position.startswith("room"):
      text = render(["R1;%s;%s;1,2" % (start, end)], ["C1;-;08.00;10.00;1;1"])
    else:
      text = render(["R1;07.00;18.00;1,2"], ["C1;-;%s;%s;1;1" % (start, end)])
    errors = validate_text(text)
    self.assertEqual(errors == [], valid, (candidate, position, errors))


# Feature: input-file-format-validation, Property 6: Field-count enforcement
@st.composite
def wrong_count_files(draw):
  """Return (text, error_line_number, expected, actual)."""
  rooms, courses = draw(valid_files())
  in_rooms = draw(st.booleans())
  expected = 4 if in_rooms else 6
  actual = draw(st.integers(1, 10).filter(lambda n: n != expected))
  fields = draw(st.lists(ids, min_size=actual, max_size=actual))
  if actual == 1 and fields[0].lower() in ("ruangan", "jadwal"):
    fields = ["x" + fields[0]]
  bad = ";".join(fields)
  if in_rooms:
    index = draw(st.integers(0, len(rooms) - 1))
    rooms[index] = bad
    line_number = 2 + index
  else:
    index = draw(st.integers(0, len(courses) - 1))
    courses[index] = bad
    line_number = 2 + len(rooms) + 1 + index
  return render(rooms, courses), line_number, expected, actual


class FieldCountEnforcementTest(unittest.TestCase):
  # Feature: input-file-format-validation, Property 6: Field-count enforcement
  # Validates: Requirements 3.1, 3.6, 4.1, 4.8
  @settings(max_examples=100, deadline=None)
  @given(wrong_count_files())
  def test_wrong_field_count_is_reported_with_counts(self, case):
    text, line_number, expected, actual = case
    errors = validate_text(text)
    messages = [e.message for e in errors if e.line == line_number]
    self.assertTrue(
      any(str(expected) in m and str(actual) in m for m in messages),
      (line_number, expected, actual, errors),
    )


# Feature: input-file-format-validation, Property 5: Day_List validity
# Validates: Requirements 3.5, 4.7, 5.2, 5.3
import re as _re_p5

_p5_valid_days = st.lists(
  st.integers(1, 5), min_size=1, max_size=6
).map(lambda ds: ",".join(str(d) for d in ds))
_p5_days = st.one_of(_p5_valid_days, st.text(alphabet="0123456789,-", max_size=12))


def _p5_is_valid_day_list(value):
  if not _re_p5.fullmatch(r"[1-5](,[1-5])*", value):
    return False
  digits = value.split(",")
  return len(set(digits)) == len(digits)


class DayListValidityTest(unittest.TestCase):
  @settings(max_examples=200, deadline=None)
  @given(valid_files(), _p5_days, st.booleans())
  def test_day_list_accepted_iff_valid(self, files, day_field, on_room_line):
    room_lines, course_lines = list(files[0]), list(files[1])
    target = room_lines if on_room_line else course_lines
    fields = target[0].split(";")
    fields[-1] = day_field
    target[0] = ";".join(fields)
    errors = validate_text(render(room_lines, course_lines))
    self.assertEqual(errors == [], _p5_is_valid_day_list(day_field))


# ---------------------------------------------------------------- Property 8

_p8_credits = st.one_of(
  st.integers(1, 10**6).map(str),
  st.integers(-50, 0).map(str),
  st.text(alphabet="0123456789+-.eEx", min_size=0, max_size=6),
)


class CreditsValidityTest(unittest.TestCase):
  # Feature: input-file-format-validation, Property 8: Credits validity
  # Validates: Requirements 4.6, 5.6
  @settings(max_examples=200, deadline=None)
  @given(_p8_credits, time_windows(), ids, days)
  def test_credits_accepted_iff_positive_integer(self, credits, window, ident, day_list):
    start, end = window
    rooms = [";".join(("R1", "00.00", "23.59", day_list))]
    courses = [";".join((ident, "-", start, end, credits, day_list))]
    valid = _re_p5.fullmatch(r"[1-9][0-9]*", credits) is not None
    errors = validate_text(render(rooms, courses))
    self.assertEqual(errors == [], valid, (credits, window, errors))


# Feature: input-file-format-validation, Property 11: Validator never raises on arbitrary bytes
class ArbitraryBytesNeverRaiseTest(unittest.TestCase):
  """**Validates: Requirements 7.1**"""

  @settings(max_examples=150, deadline=None)
  @given(data=st.binary(max_size=2000))
  def test_validate_file_never_raises_on_bytes(self, data):
    import tempfile
    from pathlib import Path
    from scheduler_api.file_validator import validate_file
    with tempfile.TemporaryDirectory() as d:
      p = Path(d) / "input.txt"
      p.write_bytes(data)
      result = validate_file(p)
    self.assertIsInstance(result, list)
    try:
      data.decode("utf-8")
    except UnicodeDecodeError:
      self.assertTrue(result)

  @settings(max_examples=150, deadline=None)
  @given(text=st.text(max_size=2000))
  def test_validate_text_never_raises_on_any_string(self, text):
    self.assertIsInstance(validate_text(text), list)


class IdValidityTest(unittest.TestCase):
  # Feature: input-file-format-validation, Property 7: ID validity
  # Validates: Requirements 3.2, 4.2
  _candidates = st.text(
    st.characters(
      blacklist_categories=("Cs",),
      blacklist_characters=";\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029",
    ),
    min_size=0, max_size=8,
  ) | st.builds(
    lambda a, ws, b: a + ws + b,
    ids, st.sampled_from([" ", "\t", "\xa0", "\u3000"]), ids,
  )

  @staticmethod
  def _is_valid_id(value):
    return value != "" and not any(c.isspace() for c in value)

  @settings(max_examples=200, deadline=None)
  @given(valid_files(), _candidates, st.booleans())
  def test_id_accepted_iff_nonempty_without_whitespace(
      self, files, candidate, on_room_line):
    room_lines, course_lines = list(files[0]), list(files[1])
    target = room_lines if on_room_line else course_lines
    fields = target[0].split(";")
    fields[0] = candidate
    target[0] = ";".join(fields)
    if on_room_line:
      # Drop room references so renaming the room cannot break them.
      course_lines = [
        ";".join(f[:1] + ["-"] + f[2:])
        for f in (line.split(";") for line in course_lines)
      ]
    errors = validate_text(render(room_lines, course_lines))
    self.assertEqual(errors == [], self._is_valid_id(candidate), errors)


class RoomConstraintResolutionTest(unittest.TestCase):
  # Feature: input-file-format-validation, Property 9: Room constraint resolution
  # Validates: Requirements 4.3, 4.10
  @settings(max_examples=200, deadline=None)
  @given(
    valid_files(),
    st.one_of(st.just("-"), ids),
    st.booleans(),
    st.data(),
  )
  def test_constraint_accepted_iff_dash_or_declared_room(
    self, files, free_id, pick_declared, data
  ):
    rooms, courses = files
    declared = {r.split(";")[0] for r in rooms}
    if pick_declared:
      constraint = data.draw(st.sampled_from(sorted(declared)))
    else:
      constraint = free_id
    fields = courses[0].split(";")
    fields[1] = constraint
    courses = [";".join(fields)] + courses[1:]
    errors = validate_text(render(rooms, courses))
    expected_ok = constraint == "-" or constraint in declared
    self.assertEqual(errors == [], expected_ok, (constraint, errors))
    if not expected_ok:
      self.assertTrue(any(e.line == 3 + len(rooms) for e in errors))


# ---------------------------------------------------------------- Property 10

# Feature: input-file-format-validation, Property 10: Errors are collected, ordered and well-formed
# Validates: Requirements 3.7, 4.9, 6.1, 6.2, 6.3
_P10_ROOM_FIELDS = [(0, "room"), (1, "start"), (2, "end"), (3, "days")]
_P10_COURSE_FIELDS = [
  (0, "course"), (1, "room constraint"), (2, "start"), (3, "end"),
  (4, "credits"), (5, "days"),
]
_P10_BAD_VALUES = {
  "room": "a b",
  "course": "a b",
  "room constraint": "no such room",
  "start": "99.99",
  "end": "ab",
  "credits": "0",
  "days": "6,6",
}


@st.composite
def corrupted_files(draw):
  """Return (text, {line_number: field_name}) with distinct corrupted lines."""
  rooms, courses = draw(valid_files())
  room_rows = [r.split(";") for r in rooms]
  course_rows = [c.split(";") for c in courses]
  # 1-based numbers: "Ruangan" is 1, rooms follow, then "Jadwal", then courses.
  candidates = (
    [(2 + i, "room", i) for i in range(len(room_rows))]
    + [(3 + len(room_rows) + i, "course", i) for i in range(len(course_rows))]
  )
  chosen = draw(st.lists(
    st.sampled_from(candidates), min_size=1, max_size=len(candidates),
    unique_by=lambda c: c[0],
  ))
  corrupted = {}
  for line_number, kind, index in chosen:
    fields = _P10_ROOM_FIELDS if kind == "room" else _P10_COURSE_FIELDS
    field_index, name = draw(st.sampled_from(fields))
    row = room_rows[index] if kind == "room" else course_rows[index]
    row[field_index] = _P10_BAD_VALUES[name]
    corrupted[line_number] = name
  text = render([";".join(r) for r in room_rows], [";".join(c) for c in course_rows])
  return text, corrupted


class ErrorsCollectedOrderedWellFormedTest(unittest.TestCase):
  @settings(max_examples=150, deadline=None)
  @given(corrupted_files())
  def test_errors_are_collected_ordered_and_well_formed(self, case):
    text, corrupted = case
    errors = validate_text(text)
    line_count = len(text.splitlines())
    # Collected: every corrupted line is reported and names its field.
    for line_number, name in corrupted.items():
      messages = [e.message for e in errors if e.line == line_number]
      self.assertTrue(
        any('"%s"' % name in m for m in messages),
        (line_number, name, errors),
      )
    # Ordered by non-decreasing line number.
    numbers = [e.line for e in errors]
    self.assertEqual(numbers, sorted(numbers))
    # Well-formed.
    for e in errors:
      self.assertTrue(1 <= e.line <= line_count, e)
      self.assertTrue(e.message)


# Feature: input-file-format-validation, Property 13: Report summary keeps the first 50 and the total
class SummarizeKeepsFirst50Property(unittest.TestCase):
  """Validates: Requirements 6.5, 6.6, 6.7"""

  @settings(max_examples=100, deadline=None)
  @given(st.lists(st.integers(1, 10000), max_size=200))
  def test_summarize_first_50_and_total(self, lines):
    from scheduler_api.file_validator import ValidationError, summarize
    errors = [ValidationError(line=n, message="m%d" % i) for i, n in enumerate(lines)]
    shown, total = summarize(errors)
    self.assertEqual(total, len(errors))
    self.assertEqual(len(shown), min(50, len(errors)))
    self.assertEqual(shown, errors[:min(50, len(errors))])


# Feature: input-file-format-validation, Property 12: Round trip with the Parser
class TestProperty12ParserRoundTrip(unittest.TestCase):
  """Validates: Requirements 8.2"""

  @settings(max_examples=100, deadline=None)
  @given(
    valid_files().filter(
      lambda f: not any(
        line.split(";")[0].lower() in ("ruangan", "jadwal")
        for line in f[0] + f[1]
      )
    )
  )
  def test_round_trip_with_parser(self, files):
    import os
    import tempfile
    from scheduler_api.core.bacafilez import Bacafile
    from scheduler_api.core.class_cons import allcourse, allroom
    from scheduler_api.file_validator import validate_file

    room_lines, course_lines = files
    fd, path = tempfile.mkstemp(suffix=".txt")
    try:
      with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(render(room_lines, course_lines))
      self.assertEqual(validate_file(path), [])
      b = Bacafile()
      rooms = allroom(path, b)
      courses = allcourse(path, b)
      got_rooms = [
        (
          r.room_id, r.start, r.end,
          [d for d in range(1, 6) if r.validday.day[d]],
        )
        for r in rooms.roomlist
      ]
      got_courses = [
        (
          c.courseid, c.room_cons, c.start, c.end, c.sks,
          [d for d in range(1, 6) if c.validday.day[d]],
        )
        for c in courses.courselist
      ]
    finally:
      os.remove(path)

    def hour(t):
      return int(t[:2])

    def day_list(s):
      return sorted(int(d) for d in s.split(","))

    exp_rooms = []
    for line in room_lines:
      rid, s, e, d = line.split(";")
      exp_rooms.append((rid, hour(s), hour(e), day_list(d)))
    exp_courses = []
    for line in course_lines:
      cid, rc, s, e, sks, d = line.split(";")
      exp_courses.append((cid, rc, hour(s), hour(e), int(sks), day_list(d)))
    self.assertEqual(got_rooms, exp_rooms)
    self.assertEqual(got_courses, exp_courses)


# Feature: input-file-format-validation, Property 15: checkFormat agrees with the validator
class CheckFormatAgreesWithValidatorTest(unittest.TestCase):
  """**Validates: Requirements 8.5**"""

  @staticmethod
  def _agrees(text):
    import os
    import tempfile
    from scheduler_api.core.bacafilez import Bacafile
    from scheduler_api.file_validator import (
      validate_file, KIND_NO_ROOMS, KIND_NO_COURSES)
    fd, path = tempfile.mkstemp(suffix=".txt")
    try:
      with os.fdopen(fd, "wb") as f:
        f.write(text.encode("utf-8"))
      lenient = {KIND_NO_ROOMS, KIND_NO_COURSES}
      other_errors = [e for e in validate_file(path) if e.kind not in lenient]
      return Bacafile().checkFormat(path) == (other_errors == [])
    finally:
      os.remove(path)

  @settings(max_examples=100, deadline=None)
  @given(files=valid_files(), damage=st.integers(0, 3))
  def test_generated_files(self, files, damage):
    room_lines, course_lines = files
    if damage == 1:
      room_lines = []
    elif damage == 2:
      course_lines = []
    elif damage == 3:
      course_lines = course_lines + ["bad;line"]
    self.assertTrue(self._agrees(render(room_lines, course_lines)))

  @settings(max_examples=100, deadline=None)
  @given(text=st.text(max_size=200))
  def test_arbitrary_text(self, text):
    self.assertTrue(self._agrees(text))

from scheduler_api.schemas import Status as _P14Status, ValidationIssue as _P14Issue
from scheduler_api.store import JobStore as _P14Store
from scheduler_api.validators import Algorithm as _P14Algorithm

# Feature: input-file-format-validation, Property 14: Job record round trip
class JobRecordRoundTripPropertyTest(unittest.TestCase):
  """**Validates: Requirements 6.9**"""

  @settings(max_examples=100, deadline=None)
  @given(
    issues=st.lists(
      st.builds(
        _P14Issue,
        line=st.integers(0, 10**6),
        message=st.text(st.characters(blacklist_categories=("Cs",)), max_size=40),
      ),
      max_size=50,
    ),
    extra=st.integers(0, 10**6),
  )
  def test_failed_record_round_trip(self, issues, extra):
    import tempfile
    total = len(issues) + extra
    with tempfile.TemporaryDirectory() as root:
      store = _P14Store(root)
      job = store.create(list(_P14Algorithm)[0], input_bytes=b"x")
      self.assertTrue(store.transition(job.id, _P14Status.running))
      self.assertTrue(store.transition(
        job.id, _P14Status.failed, error="The file format is invalid",
        validation_errors=issues, validation_error_total=total,
      ))
      back = store.get(job.id)
    self.assertEqual(back.validation_errors, issues)
    self.assertEqual(back.validation_error_total, total)
