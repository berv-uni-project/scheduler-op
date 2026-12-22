"""Input validation for job creation: algorithm choice, upload filename, size cap."""

from enum import Enum

MAX_BYTES = 1024 * 1024
ALLOWED_EXTENSION = ".txt"
_CHUNK = 64 * 1024


class InputError(ValueError):
  """The request input is invalid (maps to HTTP 422)."""


class TooLarge(Exception):
  """The upload exceeds the size limit (maps to HTTP 413)."""


class Algorithm(str, Enum):
  hill_climbing = "hill_climbing"
  simulated_annealing = "simulated_annealing"
  genetic_algorithm = "genetic_algorithm"


DEFAULT_ALGORITHM = Algorithm.hill_climbing


def parse_algorithm(value: str | None) -> Algorithm:
  """Return the Algorithm for a form value. None or empty selects the default."""
  if value is None or value == "":
    return DEFAULT_ALGORITHM
  try:
    return Algorithm(value)
  except ValueError:
    allowed = ", ".join(a.value for a in Algorithm)
    raise InputError(f"Invalid algorithm. Allowed values: {allowed}") from None


def validate_filename(name: str) -> None:
  """Raise InputError unless the lower-cased extension after the last dot is txt."""
  if not name or not name.lower().endswith(ALLOWED_EXTENSION):
    raise InputError(f"Only {ALLOWED_EXTENSION} files are allowed")


async def read_capped(upload, limit: int = MAX_BYTES) -> bytes:
  """Read an upload (async read(size)) and raise TooLarge if it exceeds limit bytes."""
  data = bytearray()
  while True:
    chunk = await upload.read(min(_CHUNK, limit + 1 - len(data)))
    if not chunk:
      break
    data += chunk
    if len(data) > limit:
      raise TooLarge(f"File exceeds the {limit} byte limit")
  return bytes(data)
