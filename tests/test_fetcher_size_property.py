"""Property test for the fetch size limit (Requirement 1.6)."""
import asyncio
import unittest
from unittest import mock

import httpx
from hypothesis import given, settings, strategies as st

from scheduler_api import fetcher
from scheduler_api.fetcher import FetchError, fetch_source_url
from scheduler_api.validators import MAX_BYTES

# Bias sizes toward the limit, where off-by-one errors would show.
sizes = st.one_of(
  st.integers(min_value=0, max_value=2048),
  st.integers(min_value=MAX_BYTES - 3, max_value=MAX_BYTES + 3),
  st.integers(min_value=0, max_value=MAX_BYTES + 4096),
)


@st.composite
def deliveries(draw):
  size = draw(sizes)
  pattern = draw(st.binary(min_size=1, max_size=32))
  body = (pattern * (size // len(pattern) + 1))[:size]
  cuts = draw(st.lists(st.integers(min_value=0, max_value=size), max_size=12))
  points = [0, *sorted(cuts), size]
  chunks = [body[a:b] for a, b in zip(points, points[1:])]  # empty chunks allowed
  with_length = draw(st.booleans())
  return body, chunks, with_length


def _fetch(chunks, with_length):
  total = sum(len(c) for c in chunks)

  async def stream():
    for chunk in chunks:
      yield chunk

  def handler(request):
    headers = {"Content-Length": str(total)} if with_length else {}
    return httpx.Response(200, headers=headers, content=stream())

  async def run():
    return await fetch_source_url(
      "http://example.com/file.txt",
      transport=httpx.MockTransport(handler),
    )

  # Avoid real DNS: resolve every host to a fixed public address.
  with mock.patch.object(fetcher, "resolve_public", return_value=["93.184.216.34"]):
    return asyncio.run(run())


class FetchSizeLimitProperty(unittest.TestCase):
  # Feature: reactive-ui-api, Property 3: Size limit is exact regardless of how the body is delivered
  # **Validates: Requirements 1.6**
  @settings(max_examples=100, deadline=None)
  @given(delivery=deliveries())
  def test_limit_is_exact_for_any_chunking_and_content_length(self, delivery):
    body, chunks, with_length = delivery
    if len(body) <= MAX_BYTES:
      self.assertEqual(_fetch(chunks, with_length), body)
    else:
      with self.assertRaises(FetchError):
        _fetch(chunks, with_length)


if __name__ == "__main__":
  unittest.main()
