# Implementation Plan: Reactive UI and API

## Overview

Build the FastAPI service and the no-build frontend alongside the legacy Django app. Move the algorithm, parser and domain modules into `scheduler_api/core/` without behavior changes. Remove Django only after the new test suite passes on the sample files. Implementation language is Python 3.13+ (2-space indent per `.editorconfig`); the frontend is plain JavaScript ES modules.

## Tasks

- [x] 1. Scaffold the new package and relocate the core modules
  - [x] 1.1 Record characterization baselines from the legacy modules
    - Run the legacy `hillclimbing`, `simulated_annealing` and `genetic_algorithm` on `docs/Testcase.txt` to `docs/Testcase3.txt` with fixed `random.seed` values
    - Store the conflict totals and entry lists as fixtures in `tests/fixtures/baseline.json`
    - _Requirements: 12.2_
  - [x] 1.2 Create `scheduler_api/` and update dependencies
    - Add `scheduler_api/__init__.py` and an empty `tests/` package
    - Add `fastapi`, `uvicorn`, `httpx`, `python-multipart` and `pytest` to `requirements.txt` with pinned versions; keep `hypothesis`
    - Keep Django entries until task 8.4
    - _Requirements: 11.1, 11.2_
  - [x] 1.3 Move the parser, domain and algorithm modules into `scheduler_api/core/`
    - Move `bacafilez.py`, `class_cons.py`, `hill_climbing.py`, `simulated_annealing.py`, `genetic_algorithm.py`; change only import paths
    - Leave the legacy app importing from its original location until task 8.4 (copy, then delete the originals at 8.4)
    - _Requirements: 12.2_
  - [x] 1.4 Write characterization tests against the baselines
    - Seed `random`, run each relocated algorithm on each sample file, and compare to `baseline.json`
    - _Requirements: 12.2_
  - [x] 1.5 Implement `settings.py`
    - Parse `PORT`, `JOB_DIR`, `RETENTION_HOURS`, `MAX_CONCURRENT_JOBS`, `MAX_UNFINISHED_JOBS`, `CORS_ORIGINS` with the defaults and fallbacks from the design
    - _Requirements: 8.4, 10.1, 10.2, 10.3, 11.1_
  - [x] 1.6 Write property test for retention setting parsing
    - **Property 12: Retention setting parsing**
    - **Validates: Requirements 8.4**

- [x] 2. Implement input validation and the Input Fetcher
  - [x] 2.1 Implement `validators.py`
    - `Algorithm` enum, `validate_filename`, `read_capped`, and the `InputError` / `TooLarge` exceptions
    - _Requirements: 2.4, 2.5, 3.1, 3.2, 3.3_
  - [x] 2.2 Write property test for upload extension check
    - **Property 4: Upload extension check**
    - **Validates: Requirements 2.4**
  - [x] 2.3 Implement `netguard.py`
    - `check_scheme`, `is_public_ip` (including IPv4-mapped IPv6 unwrapping), `resolve_public`
    - _Requirements: 1.3, 1.4_
  - [x] 2.4 Write property test for scheme validation
    - **Property 1: Only http and https schemes are accepted**
    - **Validates: Requirements 1.3**
  - [x] 2.5 Write property test for the address guard
    - **Property 2: The address guard accepts exactly public addresses**
    - **Validates: Requirements 1.4, 1.5**
  - [x] 2.6 Implement `fetcher.py`
    - Manual redirect handling with per-hop checks, IP pinning with `Host` header and `sni_hostname`, streaming size cap, 10-second total timeout, `FetchError` messages including the HTTP status code
    - _Requirements: 1.4, 1.5, 1.6, 1.7_
  - [x] 2.7 Write property test for the size limit
    - **Property 3: Size limit is exact regardless of how the body is delivered**
    - Use `httpx.MockTransport` with generated chunk splits and an optional `Content-Length`
    - **Validates: Requirements 1.6**
  - [x] 2.8 Write example tests for the fetcher
    - Redirect to a private IP, redirect to `file://`, stalled stream hitting the timeout, 404 and 500 statuses
    - _Requirements: 1.4, 1.5, 1.6, 1.7_

- [x] 3. Implement the Job Store
  - [x] 3.1 Implement `store.py` and the Pydantic models in `schemas.py`
    - Directory per Job, atomic `job.json` writes, `create`, `get`, `transition` with the allowed-transition table, `unfinished_count`
    - _Requirements: 2.6, 4.2, 4.5, 8.1_
  - [x] 3.2 Implement `sweep` and `fail_interrupted`
    - Delete Jobs older than the Retention Period and orphan directories; mark leftover `pending`/`running` Jobs as `failed`
    - _Requirements: 8.2, 8.3_
  - [x] 3.3 Write property test for status transitions
    - **Property 7: Job status transitions follow the allowed order**
    - **Validates: Requirements 4.5**
  - [x] 3.4 Write property test for stored paths
    - **Property 5: Stored paths are server-generated and contained**
    - **Validates: Requirements 2.6**
  - [x] 3.5 Write property test for the retention sweep
    - **Property 11: Retention sweep removes exactly the expired Jobs**
    - **Validates: Requirements 8.2**

- [x] 4. Implement the worker and the Job Runner
  - [x] 4.1 Implement `worker.py`
    - Format check, room/course presence checks, algorithm dispatch table with parameters 0.8 and 400, build `ScheduleResult` including `invalid_courses`, send result through the pipe
    - _Requirements: 3.4, 5.1, 5.2, 5.3, 5.4, 6.1, 6.2, 6.3, 6.4_
  - [x] 4.2 Implement `runner.py`
    - Semaphore, deadline accounting, fetch step, spawn-based process per Job, kill on deadline, generic failure message with server-side logging
    - _Requirements: 1.2, 4.1, 4.6, 4.7, 10.1_
  - [x] 4.3 Write property test for result consistency
    - **Property 10: Schedule Result is self-consistent**
    - Generate valid Test Case Files with Hypothesis; run `worker.run_job` in-process; compare `conflicts` with `gettotalconflictpersks` over the returned entries
    - **Validates: Requirements 6.1, 6.2, 6.3**
  - [x] 4.4 Write property test for parser state isolation
    - **Property 9: Parser state does not leak between Jobs**
    - **Validates: Requirements 5.4**
  - [x] 4.5 Write example and integration tests for worker and runner
    - Format-invalid file, no rooms, no courses, invalid-course listing, per-algorithm dispatch with spies, injected exception, shortened-deadline kill, concurrency cap with a slow fake, non-blocking submit
    - _Requirements: 3.4, 4.1, 4.6, 4.7, 5.1, 5.2, 5.3, 6.4, 10.1_

- [x] 5. Implement the HTTP API and app wiring
  - [x] 5.1 Implement `routes.py`
    - `POST /api/jobs` with the documented validation order, 202 response, background submit; `GET /api/jobs/{job_id}` with UUID path type; string `detail` error bodies; 429 on the unfinished-Job limit
    - _Requirements: 1.1, 1.2, 1.3, 2.1, 2.2, 2.3, 2.4, 2.5, 3.1, 3.2, 3.3, 4.2, 4.3, 4.4, 4.8, 4.9, 9.3, 10.2_
  - [x] 5.2 Implement `main.py`
    - App factory, lifespan hook (startup sweep, `fail_interrupted`, periodic sweeper task), `GET /api/health`, CORS allow-list, static mount at `/`, no auth or login routes
    - _Requirements: 6.5, 8.3, 9.1, 9.2, 10.3, 11.4, 11.5_
  - [x] 5.3 Write property test for the algorithm field
    - **Property 6: Algorithm field accepts exactly the three values**
    - **Validates: Requirements 3.1, 3.3**
  - [x] 5.4 Write property test for malformed Job identifiers
    - **Property 8: Malformed Job identifiers give 422**
    - **Validates: Requirements 4.9**
  - [x] 5.5 Write API example tests with `TestClient`
    - Create via URL and via upload, both/neither input, default algorithm, oversize upload at the limit and limit + 1, unknown UUID, no list endpoint, no auth required, CORS allowed and disallowed origins, 429 with a small limit, health, static root, `/openapi.json` contains the result schema
    - _Requirements: 1.1, 2.1, 2.2, 2.3, 2.5, 3.2, 4.8, 6.5, 9.1, 9.3, 10.2, 10.3, 11.4, 11.5_

- [x] 6. Checkpoint: backend complete
  - Run `pytest`; ensure all tests pass and ask the user if questions arise.

- [x] 7. Build the frontend in `web/`
  - [x] 7.1 Create `index.html`, `router.js` and `api.js`
    - Hash router for `#/`, `#/jobs/<id>`, `#/about`; `fetch` wrapper that throws `NetworkError`
    - _Requirements: 7.1, 7.8_
  - [x] 7.2 Implement the Home view
    - URL field as the primary input, upload control as the alternative, algorithm selector, `FormData` submit without reload, redirect to the Job hash
    - _Requirements: 7.2, 7.3, 7.8_
  - [x] 7.3 Implement the Job view and timetable renderer
    - Poll every 2 seconds while `pending`/`running`; render per-room grids, conflict count and invalid courses on success; show the error on failure; connection error with Retry; all text inserted with `textContent`
    - _Requirements: 7.4, 7.5, 7.6, 7.7, 7.9_
  - [x] 7.4 Implement the About view
    - Move contributor data and images from `scheduler_op/views.py` and `static/` into `web/contributors.json` and `web/assets/`
    - _Requirements: 7.10_
  - [x] 7.5 Write frontend tests with mocked `fetch` and fake timers
    - Polling interval and stop conditions, success rendering, failure message, network error and retry, shareable link load, HTML escaping
    - _Requirements: 7.3, 7.4, 7.5, 7.6, 7.7, 7.8, 7.9_

- [x] 8. Deployment, end-to-end verification and legacy removal
  - [x] 8.1 Update deployment files
    - Rewrite `Dockerfile` (no Postgres build deps; run Uvicorn on `$PORT`), `startup.sh`, `docker-compose.yml`, `heroku.yml`, `app.json`
    - _Requirements: 11.1, 11.2, 12.3_
  - [x] 8.2 Update CI
    - Change `.github/workflows/django.yml` (rename to `ci.yml`) to install dependencies and run `pytest` on Python 3.13 and 3.14
    - _Requirements: 11.3_
  - [x] 8.3 Write end-to-end tests on the sample files
    - For each of `docs/Testcase.txt` to `Testcase3.txt` and each algorithm: create a Job through the API, poll until a terminal status, assert `succeeded`
    - _Requirements: 3.4, 4.3, 12.1_
  - [x] 8.4 Remove the legacy Django app
    - Only after tasks 6 and 8.3 pass: delete `scheduler/`, `scheduler_op/`, `manage.py`, `templates/`, Django `static/`, Django migrations and Django, dj-database-url, dj-static, whitenoise and psycopg2 from `requirements.txt`
    - _Requirements: 12.1_
  - [x] 8.5 Update the README
    - Document the new commands (install, run with Uvicorn, test with pytest), environment variables, and the URL/upload workflow
    - _Requirements: 12.3_
  - [x] 8.6 Write smoke tests
    - No login routes, no Django or database packages in `requirements.txt`, CI matrix lists 3.13 and 3.14, `Dockerfile` starts Uvicorn on `$PORT`
    - _Requirements: 8.1, 9.2, 11.2, 11.3, 12.1, 12.3_

- [x] 9. Final checkpoint
  - Run `pytest` and the frontend tests; ensure everything passes and ask the user if questions arise.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2"] },
    { "id": 1, "tasks": ["1.3", "1.5"] },
    { "id": 2, "tasks": ["1.4", "1.6", "2.1", "2.3", "3.1"] },
    { "id": 3, "tasks": ["2.2", "2.4", "2.5", "2.6", "3.2", "3.3", "3.4"] },
    { "id": 4, "tasks": ["2.7", "2.8", "3.5", "4.1"] },
    { "id": 5, "tasks": ["4.2", "4.3", "4.4"] },
    { "id": 6, "tasks": ["4.5", "5.1"] },
    { "id": 7, "tasks": ["5.2"] },
    { "id": 8, "tasks": ["5.3", "5.4", "5.5"] },
    { "id": 9, "tasks": ["6"] },
    { "id": 10, "tasks": ["7.1", "7.4"] },
    { "id": 11, "tasks": ["7.2", "7.3"] },
    { "id": 12, "tasks": ["7.5", "8.1", "8.2", "8.3"] },
    { "id": 13, "tasks": ["8.4", "8.5"] },
    { "id": 14, "tasks": ["8.6", "9"] }
  ]
}
```
