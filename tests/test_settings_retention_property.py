"""Property test for RETENTION_HOURS parsing (Requirement 8.4)."""

import re
import unittest

from hypothesis import given, settings, strategies as st

from scheduler_api.settings import DEFAULT_RETENTION_HOURS, load_settings


def expected_retention(raw):
  text = raw.strip()
  if re.fullmatch(r"[0-9]+", text) and int(text) > 0:
    return int(text)
  return DEFAULT_RETENTION_HOURS


positive_int_strings = st.integers(min_value=1, max_value=10**9).map(str)
digit_strings = st.text(alphabet="0123456789", min_size=1, max_size=12)
mixed_strings = st.one_of(
  st.text(max_size=20),
  positive_int_strings,
  digit_strings,
  st.integers(min_value=-10**6, max_value=0).map(str),
  st.floats(allow_nan=False, allow_infinity=False).map(str),
  positive_int_strings.map(lambda s: " " + s + "\t"),
)


class RetentionSettingParsingProperty(unittest.TestCase):
  # Feature: reactive-ui-api, Property 12: Retention setting parsing
  # **Validates: Requirements 8.4**
  @settings(max_examples=200)
  @given(raw=mixed_strings)
  def test_retention_hours_parsing(self, raw):
    result = load_settings({"RETENTION_HOURS": raw}).retention_hours
    self.assertEqual(result, expected_retention(raw))

  def test_unset_uses_default(self):
    self.assertEqual(load_settings({}).retention_hours, DEFAULT_RETENTION_HOURS)
    self.assertEqual(DEFAULT_RETENTION_HOURS, 24)


if __name__ == "__main__":
  unittest.main()
