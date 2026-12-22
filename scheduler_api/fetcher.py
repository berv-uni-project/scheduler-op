"""Fetch a Source URL safely: public addresses only, pinned IP, size and time caps."""
import asyncio
from urllib.parse import urljoin

import httpx

from scheduler_api.netguard import BlockedAddress, check_scheme, resolve_public
from scheduler_api.validators import MAX_BYTES, InputError

_REDIRECT_STATUSES = (301, 302, 303, 307, 308)
_DEFAULT_PORTS = {"http": 80, "https": 443}


class FetchError(Exception):
  """Fetching the Source URL failed. The message is safe to show to the user."""


def _format_limit(max_bytes: int) -> str:
  if max_bytes % (1024 * 1024) == 0:
    return f"{max_bytes // (1024 * 1024)} MiB"
  return f"{max_bytes} bytes"


def _format_seconds(timeout: float) -> str:
  return f"{timeout:g} second"


async def _read_limited(response: httpx.Response, max_bytes: int) -> bytes:
  limit_text = _format_limit(max_bytes)
  too_large = FetchError(f"The file exceeds the {limit_text} limit")
  declared = response.headers.get("content-length")
  if declared is not None:
    try:
      if int(declared) > max_bytes:
        raise too_large
    except ValueError:
      pass  # Ignore a malformed header; the streaming count still applies.
  data = bytearray()
  async for chunk in response.aiter_bytes():
    data += chunk
    if len(data) > max_bytes:
      raise too_large
  return bytes(data)


async def _fetch(
  client: httpx.AsyncClient, url: str, max_bytes: int, max_redirects: int
) -> bytes:
  current = url
  for hop in range(max_redirects + 1):
    try:
      check_scheme(current)
      parsed = httpx.URL(current)
    except (InputError, httpx.InvalidURL):
      raise FetchError("The URL is not allowed") from None
    host = parsed.host
    if not host:
      raise FetchError("The URL is not allowed")
    port = parsed.port or _DEFAULT_PORTS[parsed.scheme.lower()]
    try:
      addresses = await asyncio.to_thread(resolve_public, host, port)
    except BlockedAddress:
      raise FetchError("The URL is not allowed") from None
    # Pin the validated address; keep the original Host header and TLS SNI name.
    pinned = parsed.copy_with(host=addresses[0])
    host_header = host if parsed.port is None else f"{host}:{parsed.port}"
    request = client.build_request(
      "GET",
      pinned,
      headers={"Host": host_header, "Accept-Encoding": "identity"},
      extensions={"sni_hostname": host},
    )
    response = await client.send(request, stream=True)
    try:
      status = response.status_code
      if status in _REDIRECT_STATUSES:
        location = response.headers.get("location")
        if not location:
          raise FetchError(f"The server returned HTTP {status} without a redirect target")
        if hop >= max_redirects:
          raise FetchError("The URL redirected too many times")
        current = urljoin(current, location)
        continue
      if not 200 <= status < 300:
        raise FetchError(f"The server responded with HTTP {status}")
      return await _read_limited(response, max_bytes)
    finally:
      await response.aclose()
  raise FetchError("The URL redirected too many times")


async def fetch_source_url(
  url: str,
  *,
  max_bytes: int = MAX_BYTES,
  timeout: float = 10.0,
  max_redirects: int = 3,
  transport: httpx.AsyncBaseTransport | None = None,
) -> bytes:
  """Download url and return its body, or raise FetchError with a user-facing message.

  transport is injectable so tests can pass httpx.MockTransport.
  """
  try:
    async with asyncio.timeout(timeout):
      async with httpx.AsyncClient(
        transport=transport,
        follow_redirects=False,
        trust_env=False,
        timeout=None,
      ) as client:
        return await _fetch(client, url, max_bytes, max_redirects)
  except TimeoutError:
    raise FetchError(
      f"Fetching the URL exceeded the {_format_seconds(timeout)} limit"
    ) from None
  except httpx.TimeoutException:
    raise FetchError(
      f"Fetching the URL exceeded the {_format_seconds(timeout)} limit"
    ) from None
  except httpx.HTTPError:
    raise FetchError("The URL could not be fetched") from None
