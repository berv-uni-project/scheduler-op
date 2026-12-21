import os
import tempfile

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from hypothesis import given, settings as hsettings, strategies as st

from .bacafilez import Bacafile
from .class_cons import allcourse, allroom
from .genetic_algorithm import genetic_algorithm
from .hill_climbing import CSPvar, getallaction, gettotalconflictpersks, hillclimbing
from .simulated_annealing import simulated_annealing


class RoomIdExplorationTest(SimpleTestCase):
  """Bug condition exploration: rooms with different names must have distinct ids.

  Expected to FAIL on unfixed code (allroom passes builtin `id` to room()).
  Validates: Requirements 1.1, 2.1
  """

  def test_testcase_rooms_have_distinct_ids(self):
    path = os.path.join(settings.BASE_DIR, 'docs', 'Testcase.txt')
    rooms = allroom(path, Bacafile())
    names = [r.room_id for r in rooms.roomlist]
    self.assertEqual(names, ['7602', '7603', '7610', 'Labdas2'])
    ids = [r.id for r in rooms.roomlist]
    self.assertEqual(
      len(set(ids)), 4,
      'Expected 4 distinct room ids for %s, got %r' % (names, ids))


def _testcase_path():
  return os.path.join(settings.BASE_DIR, 'docs', 'Testcase.txt')


def _load_testcase():
  b = Bacafile()
  path = _testcase_path()
  courses = allcourse(path, b)
  rooms = allroom(path, b)
  return courses, rooms


class RoomPreservationTest(SimpleTestCase):
  """Behavior that must be identical before and after the room id fix.

  None of these assert on room id values.
  Validates: Requirements 3.1, 3.2, 3.3, 3.4
  """

  def test_parsed_room_fields(self):
    rooms = allroom(_testcase_path(), Bacafile())
    parsed = [
      (r.room_id, r.start, r.end,
       [i for i in range(1, 6) if r.validday.day[i]])
      for r in rooms.roomlist
    ]
    self.assertEqual(parsed, [
      ('7602', 7, 14, [1, 2, 3, 4, 5]),
      ('7603', 7, 14, [1, 3, 5]),
      ('7610', 9, 12, [1, 2, 3, 4, 5]),
      ('Labdas2', 10, 14, [2, 4]),
    ])

  def test_fixed_room_actions_use_constrained_room(self):
    courses, rooms = _load_testcase()
    fixed = {c.courseid: c.room_cons for c in courses.courselist
             if c.room_cons != '-'}
    self.assertEqual(
      fixed, {'IF2110': '7602', 'IF2170': '7610', 'IF3110': '7602',
              'IF3170': '7602'})
    actions = getallaction(courses, rooms)
    for courseid, room_name in fixed.items():
      course_actions = [a for a in actions if a.change.course == courseid]
      self.assertTrue(course_actions, courseid)
      for a in course_actions:
        self.assertEqual(a.change.room, room_name)
    # IF2110: 5 days x start hours 7 and 8 in room 7602.
    if2110 = [a.change for a in actions if a.change.course == 'IF2110']
    self.assertEqual(len(if2110), 10)
    self.assertEqual({c.start for c in if2110}, {7, 8})
    self.assertEqual({c.day for c in if2110}, {1, 2, 3, 4, 5})

  def test_getvalidroom_for_unconstrained_courses(self):
    courses, rooms = _load_testcase()
    by_id = {c.courseid: c for c in courses.courselist}
    names = lambda cid: [r.room_id for r in rooms.getvalidroom(by_id[cid])]
    self.assertEqual(names('IF2130'), ['7602', '7603', 'Labdas2'])
    self.assertEqual(names('IF2150'), ['7602', '7603', '7610'])

  def test_repeated_construction_starts_from_empty_list(self):
    b = Bacafile()
    first = allroom(_testcase_path(), b)
    first_names = [r.room_id for r in first.roomlist]
    second = allroom(_testcase_path(), b)
    second_names = [r.room_id for r in second.roomlist]
    self.assertEqual(first_names, ['7602', '7603', '7610', 'Labdas2'])
    self.assertEqual(second_names, first_names)
    self.assertEqual(len(second.roomlist), 4)


class AlgorithmSmokeTest(SimpleTestCase):
  """Each algorithm runs on docs/Testcase.txt and returns a result.

  Validates: Requirements 3.5
  """

  def test_hill_climbing_returns_result(self):
    courses, rooms = _load_testcase()
    x = hillclimbing(courses, rooms)
    x.start()
    self.assertTrue(x.var)
    self.assertGreaterEqual(gettotalconflictpersks(x.var), 0)

  def test_simulated_annealing_returns_result(self):
    courses, rooms = _load_testcase()
    x = simulated_annealing(courses, rooms, 0.8)
    x.simulate()
    self.assertTrue(x.var)
    self.assertGreaterEqual(gettotalconflictpersks(x.var), 0)

  def test_genetic_algorithm_builds_population_and_crosses_over(self):
    # genetic_start() is not run: genetic_algorithm.mutation() raises
    # AttributeError ('list' object has no attribute 'change') on the
    # current code, independent of the room id bug.
    courses, rooms = _load_testcase()
    x = genetic_algorithm(courses, rooms, 10)
    self.assertEqual(len(x.all_strings), 10)
    self.assertTrue(x.all_strings[0])
    self.assertTrue(x.action)
    x.cross_over(1, 0, 1)
    self.assertGreaterEqual(gettotalconflictpersks(x.all_strings[0]), 0)
    self.assertTrue(0 <= x.selection() < 10)


# Property tests: generated room lists are written to a temporary file in the
# test-case format and parsed with allroom.

# Small alphabet so generated lists often repeat names.
_room_names = st.text(alphabet='ab12', min_size=1, max_size=2)
_hours = st.integers(min_value=7, max_value=18)


@st.composite
def _room_lines(draw):
  start = draw(_hours)
  end = draw(st.integers(min_value=start, max_value=18))
  days = draw(st.lists(st.integers(1, 5), min_size=1, max_size=5, unique=True))
  return (draw(_room_names), start, end, sorted(days))


_room_line_lists = st.lists(_room_lines(), min_size=1, max_size=8)


def _parse_rooms(lines):
  text = 'Ruangan\n'
  for name, start, end, days in lines:
    text += '%s;%02d.00;%02d.00;%s\n' % (
      name, start, end, ','.join(str(d) for d in days))
  text += '\nJadwal\n'
  with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, 'rooms.txt')
    with open(path, 'w') as f:
      f.write(text)
    return list(allroom(path, Bacafile()).roomlist)


class RoomPropertyTest(SimpleTestCase):

  @hsettings(max_examples=100, deadline=None)
  @given(_room_line_lists)
  def test_room_id_equality_matches_name_equality(self, lines):
    """Property 1: Room id equality matches name equality.

    **Validates: Requirements 2.1, 2.2**
    """
    rooms = _parse_rooms(lines)
    self.assertEqual(len(rooms), len(lines))
    for a in rooms:
      for b in rooms:
        self.assertEqual(a.id == b.id, a.room_id == b.room_id)

  @hsettings(max_examples=100, deadline=None)
  @given(
    _room_line_lists,
    st.data(),
    st.integers(1, 5),
    st.integers(1, 5),
    st.tuples(_hours, _hours),
    st.tuples(_hours, _hours),
  )
  def test_conflictcheck_matches_reference_model(
      self, lines, data, day1, day2, span1, span2):
    """Property 2: Conflict detection matches the reference model.

    **Validates: Requirements 2.3, 1.3**
    """
    rooms = _parse_rooms(lines)
    r1 = data.draw(st.sampled_from(rooms))
    r2 = data.draw(st.sampled_from(rooms))
    s1, e1 = min(span1), max(span1)
    s2, e2 = min(span2), max(span2)
    v1 = CSPvar(0, 'C1', s1, e1, day1, r1.room_id, r1.id)
    v2 = CSPvar(1, 'C2', s2, e2, day2, r2.room_id, r2.id)
    expected = (r1.id == r2.id and day1 == day2 and s1 <= e2 and s2 <= e1)
    self.assertEqual(v1.conflictcheck(v2), expected)
    if r1.id != r2.id:
      self.assertFalse(v1.conflictcheck(v2))
