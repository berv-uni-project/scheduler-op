"""Example tests for the File_Validator.
Validates: Requirements 2.8, 2.9, 3.6, 4.8, 5.6, 5.7, 7.1, 7.2, 8.1
"""
from pathlib import Path

import pytest

from scheduler_api.file_validator import validate_file, validate_text

DOCS = Path(__file__).resolve().parent.parent / "docs"
SAMPLES = ["Testcase.txt", "Testcase1.txt", "Testcase2.txt", "Testcase3.txt"]


@pytest.mark.parametrize("name", SAMPLES)
def test_sample_files_report_no_errors(name):
  assert validate_file(DOCS / name) == []


def test_testcase2_has_credits_above_window_and_repeated_ids_and_is_valid():
  text = (DOCS / "Testcase2.txt").read_text(encoding="utf-8")
  course_lines = text.split("Jadwal", 1)[1].strip().splitlines()
  ids = []
  over_window = 0
  for line in course_lines:
    fields = line.split(";")
    ids.append(fields[0])
    hours = int(fields[3].split(".")[0]) - int(fields[2].split(".")[0])
    if int(fields[4]) > hours:
      over_window += 1
  assert over_window > 0
  assert len(ids) != len(set(ids))
  assert validate_text(text) == []


@pytest.mark.parametrize("text", ["", "\n", "  \r\n\t\n\n"])
def test_empty_or_blank_file_reports_empty(text):
  errors = validate_text(text)
  assert len(errors) == 1
  assert "empty" in errors[0].message


def test_room_line_after_jadwal_is_reported():
  text = "Ruangan\nR1;07.00;12.00;1\nJadwal\nC1;-;07.00;09.00;2;1\nR2;07.00;12.00;1\n"
  errors = validate_text(text)
  assert [e.line for e in errors] == [5]


def test_room_line_wrong_field_count_names_expected_and_actual():
  errors = validate_text("Ruangan\nR1;07.00;12.00\nJadwal\nC1;-;07.00;09.00;2;1\n")
  assert len(errors) == 1
  assert errors[0].line == 2
  assert "4" in errors[0].message and "3" in errors[0].message


def test_course_line_wrong_field_count_names_expected_and_actual():
  errors = validate_text("Ruangan\nR1;07.00;12.00;1\nJadwal\nC1;-;07.00;09.00;1\n")
  assert len(errors) == 1
  assert errors[0].line == 4
  assert "6" in errors[0].message and "5" in errors[0].message


def test_credits_above_window_and_repeated_ids_are_accepted():
  text = (
    "Ruangan\nR1;07.00;12.00;1\nR1;07.00;12.00;2\n"
    "Jadwal\nC1;-;07.00;08.00;5;1\nC1;R1;07.00;08.00;5;2\n"
  )
  assert validate_text(text) == []


@pytest.mark.parametrize("data", [b"\xff\xfe\x00bad", b"Ruangan\n\xc3\x28\n"])
def test_invalid_utf8_reports_encoding_error(tmp_path, data):
  path = tmp_path / "bad.txt"
  path.write_bytes(data)
  errors = validate_file(path)
  assert len(errors) == 1
  assert errors[0].line == 1
  assert "UTF-8" in errors[0].message


@pytest.mark.parametrize("name", SAMPLES)
def test_validation_leaves_file_bytes_unchanged(tmp_path, name):
  path = tmp_path / name
  path.write_bytes((DOCS / name).read_bytes())
  before = path.read_bytes()
  validate_file(path)
  assert path.read_bytes() == before


def test_invalid_file_bytes_unchanged(tmp_path):
  path = tmp_path / "bad.txt"
  data = b"Ruangan\r\nR1;25.00;12.00;9\r\n\r\n"
  path.write_bytes(data)
  assert validate_file(path) != []
  assert path.read_bytes() == data
