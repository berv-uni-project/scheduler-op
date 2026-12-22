import re
from dataclasses import dataclass
from pathlib import Path
MAX_ERRORS_REPORTED = 50
MAX_ECHO_LENGTH = 40
# Explicit [0-9] instead of \d so that non-ASCII digits are rejected.
# The `.` in the time pattern is escaped: it is a literal separator.
ID_PATTERN = re.compile(r"\S+")
TIME_PATTERN = re.compile(r"([01][0-9]|2[0-3])\.([0-5][0-9])")
DAY_LIST_PATTERN = re.compile(r"[1-5](,[1-5])*")
CREDITS_PATTERN = re.compile(r"[1-9][0-9]*")
@dataclass(frozen=True)
class ValidationError:
  line: int
  message: str
  # Optional machine-readable code; empty for errors that need none.
  kind: str = ""
KIND_NO_ROOMS = "no_rooms"
KIND_NO_COURSES = "no_courses"
def truncate(value, limit=MAX_ECHO_LENGTH):
  """Shorten an echoed field value so messages stay small."""
  if len(value) <= limit:
    return value
  return value[:limit] + "..."
def is_valid_id(field):
  return ID_PATTERN.fullmatch(field) is not None
def is_valid_time(field):
  return TIME_PATTERN.fullmatch(field) is not None
def parse_time(field):
  """Return (hh, mm) for a valid Time_Value, or None."""
  match = TIME_PATTERN.fullmatch(field)
  if match is None:
    return None
  return int(match.group(1)), int(match.group(2))
def is_time_before(start, end):
  """True when start is strictly earlier than end. Both must be valid Time_Values."""
  start_value = parse_time(start)
  end_value = parse_time(end)
  if start_value is None or end_value is None:
    return False
  return start_value < end_value
def is_valid_day_list(field):
  if DAY_LIST_PATTERN.fullmatch(field) is None:
    return False
  days = field.split(",")
  return len(days) == len(set(days))
def is_valid_credits(field):
  return CREDITS_PATTERN.fullmatch(field) is not None
def id_error(name, field):
  return f'field "{name}" must be non-empty and contain no whitespace, got "{truncate(field)}"'
def time_error(name, field):
  return f'field "{name}" must be HH.MM with HH 00-23 and MM 00-59, got "{truncate(field)}"'
def day_list_error(name, field):
  return f'field "{name}" must be a comma-separated list of distinct days 1-5, got "{truncate(field)}"'
def credits_error(name, field):
  return f'field "{name}" must be a positive integer, got "{truncate(field)}"'


ROOM_HEADER = "ruangan"
SCHEDULE_HEADER = "jadwal"
ROOM_FIELD_COUNT = 4
COURSE_FIELD_COUNT = 6


def _count_error(expected, actual):
  return f"expected {expected} fields separated by ';', got {actual}"


def _check_time_range(fields, start_index, errors, line_number):
  """Check start and end fields at start_index and start_index + 1."""
  start, end = fields[start_index], fields[start_index + 1]
  start_ok = is_valid_time(start)
  end_ok = is_valid_time(end)
  if not start_ok:
    errors.append(ValidationError(line_number, time_error("start", start)))
  if not end_ok:
    errors.append(ValidationError(line_number, time_error("end", end)))
  if start_ok and end_ok and not is_time_before(start, end):
    errors.append(ValidationError(
      line_number,
      f'field "start" ({start}) must be earlier than field "end" ({end})',
    ))


def _check_room_line(fields, errors, line_number, room_ids):
  if len(fields) != ROOM_FIELD_COUNT:
    errors.append(ValidationError(line_number, _count_error(ROOM_FIELD_COUNT, len(fields))))
    return
  if is_valid_id(fields[0]):
    room_ids.add(fields[0])
  else:
    errors.append(ValidationError(line_number, id_error("room", fields[0])))
  _check_time_range(fields, 1, errors, line_number)
  if not is_valid_day_list(fields[3]):
    errors.append(ValidationError(line_number, day_list_error("days", fields[3])))


def _check_course_line(fields, errors, line_number):
  if len(fields) != COURSE_FIELD_COUNT:
    errors.append(ValidationError(line_number, _count_error(COURSE_FIELD_COUNT, len(fields))))
    return False
  if not is_valid_id(fields[0]):
    errors.append(ValidationError(line_number, id_error("course", fields[0])))
  if fields[1] != "-" and not is_valid_id(fields[1]):
    errors.append(ValidationError(line_number, id_error("room constraint", fields[1])))
  _check_time_range(fields, 2, errors, line_number)
  if not is_valid_credits(fields[4]):
    errors.append(ValidationError(line_number, credits_error("credits", fields[4])))
  if not is_valid_day_list(fields[5]):
    errors.append(ValidationError(line_number, day_list_error("days", fields[5])))
  return True


def validate_text(text):
  """Validate Test_Case_File text and return all errors sorted by line number."""
  lines = text.splitlines()
  if all(not line.strip() for line in lines):
    return [ValidationError(1, "the file is empty")]

  errors = []
  room_ids = set()
  course_lines = []  # (line number, fields) of well-formed-length course lines
  state = "header"  # header -> rooms -> courses
  room_count = 0
  course_count = 0
  schedule_line = None
  last_line = len(lines)

  for index, raw in enumerate(lines):
    line_number = index + 1
    stripped = raw.strip()
    if not stripped:
      continue
    lowered = stripped.lower()

    if state == "header":
      if lowered == ROOM_HEADER:
        state = "rooms"
        continue
      errors.append(ValidationError(
        line_number, f'the first non-empty line must be "Ruangan", got "{truncate(stripped)}"'))
      state = "rooms"
      # Fall through so the line is still checked as a room line or header.

    if state == "rooms":
      if lowered == SCHEDULE_HEADER:
        state = "courses"
        schedule_line = line_number
        continue
      room_count += 1
      _check_room_line(raw.split(";"), errors, line_number, room_ids)
      continue

    # state == "courses"
    if lowered == SCHEDULE_HEADER:
      errors.append(ValidationError(line_number, 'duplicate "Jadwal" header'))
      continue
    course_count += 1
    fields = raw.split(";")
    if _check_course_line(fields, errors, line_number):
      course_lines.append((line_number, fields))

  for line_number, fields in course_lines:
    constraint = fields[1]
    if constraint != "-" and is_valid_id(constraint) and constraint not in room_ids:
      errors.append(ValidationError(
        line_number,
        f'field "room constraint" names room "{truncate(constraint)}" '
        'which is not declared in the room section',
      ))

  if room_count == 0:
    errors.append(ValidationError(
      schedule_line or last_line, 'no room lines between "Ruangan" and "Jadwal"',
      KIND_NO_ROOMS))
  if schedule_line is None:
    errors.append(ValidationError(last_line, 'missing "Jadwal" header'))
  elif course_count == 0:
    errors.append(ValidationError(last_line, 'no course lines after "Jadwal"', KIND_NO_COURSES))

  errors.sort(key=lambda error: error.line)
  return errors


def validate_file(path):
  """Validate a Test_Case_File on disk. OSError propagates to the caller."""
  data = Path(path).read_bytes()
  try:
    text = data.decode("utf-8")
  except UnicodeDecodeError:
    return [ValidationError(1, "the file is not valid UTF-8 text")]
  return validate_text(text)


def summarize(errors):
  """Return the first MAX_ERRORS_REPORTED errors in order and the total count."""
  return list(errors[:MAX_ERRORS_REPORTED]), len(errors)
