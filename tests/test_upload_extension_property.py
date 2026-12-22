"""Property test for the upload extension check (Requirement 2.4)."""

import unittest

from hypothesis import given, settings, strategies as st

from scheduler_api.validators import InputError, validate_filename


def has_txt_extension(name):
  return "." in name and name.rsplit(".", 1)[1].lower() == "txt"


def accepted(name):
  try:
    validate_filename(name)
  except InputError:
    return False
  return True


def random_case(text):
  return st.lists(st.booleans(), min_size=len(text), max_size=len(text)).map(
    lambda flags: "".join(c.upper() if f else c for c, f in zip(text, flags))
  )


stems = st.text(max_size=20)
txt_names = st.tuples(stems, random_case("txt")).map(lambda t: t[0] + "." + t[1])
other_ext_names = st.tuples(
  stems, st.sampled_from(["csv", "txt.bak", "tx", "txtx", "", "pdf", "TXT "])
).map(lambda t: t[0] + "." + t[1])
filenames = st.one_of(st.text(max_size=30), txt_names, other_ext_names)


class UploadExtensionCheckProperty(unittest.TestCase):
  # Feature: reactive-ui-api, Property 4: Upload extension check
  # **Validates: Requirements 2.4**
  @settings(max_examples=200, deadline=None)
  @given(filenames)
  def test_accepts_iff_lowercased_extension_is_txt(self, name):
    self.assertEqual(accepted(name), has_txt_extension(name), repr(name))


if __name__ == "__main__":
  unittest.main()
