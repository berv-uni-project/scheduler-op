"""Network guard: scheme check, IP classification, and public-only resolution."""
import ipaddress
import socket
from urllib.parse import urlsplit

try:
  from scheduler_api.validators import InputError
except ImportError:  # validators.py not available yet; keep a compatible type
  class InputError(ValueError):
    """Raised when client input is invalid."""


class BlockedAddress(Exception):
  """Raised when a host resolves to a non-public address."""


ALLOWED_SCHEMES = ("http", "https")

# Carrier-grade NAT (RFC 6598). Not flagged by is_private on all versions.
_CGNAT = ipaddress.ip_network("100.64.0.0/10")


def check_scheme(url: str) -> None:
  """Accept only http and https URLs (case-insensitive scheme)."""
  try:
    scheme = urlsplit(url).scheme
  except ValueError:
    raise InputError("The source URL is invalid") from None
  if scheme.lower() not in ALLOWED_SCHEMES:
    raise InputError("The source URL is invalid: only http and https are allowed")


def is_public_ip(ip) -> bool:
  """Return True only for addresses that are not in a non-public class."""
  if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
    ip = ip.ipv4_mapped
  if (
    ip.is_loopback
    or ip.is_private
    or ip.is_link_local
    or ip.is_multicast
    or ip.is_reserved
    or ip.is_unspecified
  ):
    return False
  if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT:
    return False
  return True


def resolve_public(host: str, port: int) -> list[str]:
  """Resolve host and return its addresses; raise BlockedAddress if any is non-public."""
  host = host.strip("[]")
  try:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
  except (socket.gaierror, UnicodeError, ValueError):
    raise BlockedAddress("The URL is not allowed: host could not be resolved") from None
  addresses: list[str] = []
  for info in infos:
    raw = info[4][0].split("%", 1)[0]
    try:
      ip = ipaddress.ip_address(raw)
    except ValueError:
      raise BlockedAddress("The URL is not allowed") from None
    if not is_public_ip(ip):
      raise BlockedAddress("The URL is not allowed: it resolves to a non-public address")
    if raw not in addresses:
      addresses.append(raw)
  if not addresses:
    raise BlockedAddress("The URL is not allowed: host could not be resolved")
  return addresses
