"""Smoke tests for deployment and scope constraints.

Validates: Requirements 8.1, 9.2, 11.2, 11.3, 12.1, 12.3
"""
import re
from pathlib import Path

from scheduler_api.main import create_app
from scheduler_api.settings import load_settings

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_ROUTE_WORDS = ("login", "logout", "register", "signup", "session", "auth")
FORBIDDEN_PACKAGES = (
  "django", "dj-database-url", "dj-static", "whitenoise", "psycopg2",
  "psycopg", "sqlalchemy", "pymysql", "mysqlclient", "asyncpg", "peewee",
)


def _route_paths(app) -> set[str]:
  paths = set(app.openapi()["paths"])
  for route in app.routes:
    path = getattr(route, "path", None)
    if isinstance(path, str):
      paths.add(path)
    for sub in getattr(route, "routes", None) or []:
      sub_path = getattr(sub, "path", None)
      if isinstance(sub_path, str):
        paths.add(sub_path)
  return paths


def _requirement_names() -> set[str]:
  names = set()
  for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
    line = line.split("#", 1)[0].strip()
    if not line or line.startswith("-"):
      continue
    names.add(re.split(r"[=<>!~\[;\s]", line, maxsplit=1)[0].lower().replace("_", "-"))
  return names


def test_no_login_registration_or_session_routes(tmp_path, monkeypatch):
  monkeypatch.setenv("JOB_DIR", str(tmp_path))
  app = create_app(load_settings())
  paths = _route_paths(app)
  assert "/api/jobs" in paths
  for path in paths:
    if path == "/docs/oauth2-redirect":  # built-in Swagger UI helper
      continue
    lowered = path.lower()
    assert not any(word in lowered for word in FORBIDDEN_ROUTE_WORDS), path


def test_requirements_have_no_django_or_database_packages():
  names = _requirement_names()
  assert names
  for name in names:
    assert name not in FORBIDDEN_PACKAGES, name
    assert not name.startswith("django"), name


def test_ci_matrix_lists_python_314_and_315():
  text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
  match = re.search(r"python-version:\s*\[([^\]]*)\]", text)
  assert match, "python-version matrix not found"
  versions = {v.strip().strip("'\"") for v in match.group(1).split(",")}
  assert {"3.14", "3.15"} <= versions
  assert "pytest" in text


def test_dockerfile_starts_uvicorn_on_port():
  dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
  startup = (ROOT / "startup.sh").read_text(encoding="utf-8")
  assert "startup.sh" in dockerfile
  assert re.search(r"uvicorn\s+scheduler_api\.main:app", startup)
  assert re.search(r"--port\s+\"?\$\{?PORT", startup)
  assert "manage.py" not in dockerfile + startup
  assert "gunicorn" not in dockerfile + startup
