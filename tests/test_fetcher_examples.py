"""Example tests for the Input Fetcher: redirects, timeout, HTTP error statuses.

Validates: Requirements 1.4, 1.5, 1.6, 1.7
"""
import asyncio

import httpx
import pytest

from scheduler_api import fetcher
from scheduler_api.fetcher import FetchError, fetch_source_url
from scheduler_api.netguard import resolve_public

PUBLIC_IP = "93.184.216.34"


@pytest.fixture(autouse=True)
def no_dns(monkeypatch):
  """Resolve the fake public host locally; IP literals use the real guard."""

  def fake_resolve(host, port):
    if host == "example.com":
      return [PUBLIC_IP]
    return resolve_public(host, port)

  monkeypatch.setattr(fetcher, "resolve_public", fake_resolve)


def _fetch(handler_or_transport, url="http://example.com/a.txt", **kwargs):
  transport = handler_or_transport
  if callable(transport) and not isinstance(transport, httpx.AsyncBaseTransport):
    transport = httpx.MockTransport(transport)
  return asyncio.run(fetch_source_url(url, transport=transport, **kwargs))


def test_success_returns_body():
  assert _fetch(lambda request: httpx.Response(200, content=b"ok")) == b"ok"


@pytest.mark.parametrize(
  "location",
  [
    "http://127.0.0.1/secret",
    "http://10.0.0.5/secret",
    "http://169.254.169.254/latest/meta-data",
    "http://[::1]/secret",
  ],
)
def test_redirect_to_non_public_address_is_rejected(location):
  calls = []

  def handler(request):
    calls.append(request.url.host)
    return httpx.Response(302, headers={"location": location})

  with pytest.raises(FetchError, match="not allowed"):
    _fetch(handler)
  assert calls == [PUBLIC_IP]  # the private target was never requested


def test_redirect_to_file_scheme_is_rejected():
  calls = []

  def handler(request):
    calls.append(str(request.url))
    return httpx.Response(302, headers={"location": "file:///etc/passwd"})

  with pytest.raises(FetchError, match="not allowed"):
    _fetch(handler)
  assert len(calls) == 1


def test_redirect_to_public_host_is_followed():
  def handler(request):
    if request.headers["host"] == "example.com" and request.url.path == "/a.txt":
      return httpx.Response(301, headers={"location": "/b.txt"})
    return httpx.Response(200, content=b"final")

  assert _fetch(handler) == b"final"


def test_stalled_stream_hits_timeout():
  class Stalled(httpx.AsyncByteStream):
    async def __aiter__(self):
      yield b"partial"
      await asyncio.sleep(30)
      yield b"never"

  def handler(request):
    return httpx.Response(200, stream=Stalled())

  with pytest.raises(FetchError, match="exceeded the 0.2 second limit"):
    _fetch(handler, timeout=0.2)


@pytest.mark.parametrize("status", [404, 500])
def test_error_status_message_includes_code(status):
  with pytest.raises(FetchError) as info:
    _fetch(lambda request: httpx.Response(status))
  assert str(status) in str(info.value)
