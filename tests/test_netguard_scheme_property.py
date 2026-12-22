"""Property test for URL scheme validation (Requirement 1.3)."""
import unittest

from hypothesis import given, settings, strategies as st

from scheduler_api.netguard import check_scheme
from scheduler_api.validators import InputError


def random_case(word):
  return st.tuples(*[st.booleans() for _ in word]).map(
    lambda flags: "".join(c.upper() if f else c for c, f in zip(word, flags))
  )


accepted_schemes = st.one_of(random_case("http"), random_case("https"))

# RFC 3986 scheme syntax: a letter, then letters, digits, "+", "-" or ".".
other_schemes = st.one_of(
  st.sampled_from(["ftp", "file", "javascript", "gopher", "data", "ws", "wss", "httpx", "http2", "ssh"]),
  st.from_regex(r"[A-Za-z][A-Za-z0-9+.\-]{0,10}", fullmatch=True),
).filter(lambda s: s.lower() not in ("http", "https"))

rest = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789./:?#=&%-_", max_size=30).map(
  lambda tail: "//example.com/" + tail
)


class SchemeValidationProperty(unittest.TestCase):
  # Feature: reactive-ui-api, Property 1: Only http and https schemes are accepted
  # **Validates: Requirements 1.3**
  @settings(max_examples=200, deadline=None)
  @given(scheme=accepted_schemes, tail=rest)
  def test_http_and_https_are_accepted_in_any_case(self, scheme, tail):
    check_scheme(f"{scheme}:{tail}")

  # Feature: reactive-ui-api, Property 1: Only http and https schemes are accepted
  # **Validates: Requirements 1.3**
  @settings(max_examples=200, deadline=None)
  @given(scheme=other_schemes, tail=rest)
  def test_other_schemes_are_rejected(self, scheme, tail):
    with self.assertRaises(InputError):
      check_scheme(f"{scheme}:{tail}")

  # Feature: reactive-ui-api, Property 1: Only http and https schemes are accepted
  # **Validates: Requirements 1.3**
  @settings(max_examples=100, deadline=None)
  @given(tail=st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789./?#=&%-_", min_size=1, max_size=30))
  def test_urls_without_scheme_are_rejected(self, tail):
    with self.assertRaises(InputError):
      check_scheme("/" + tail)


if __name__ == "__main__":
  unittest.main()
