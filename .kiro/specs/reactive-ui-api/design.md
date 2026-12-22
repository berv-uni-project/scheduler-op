# Design Document

## Overview

This design replaces the Django app with a FastAPI service and a no-build JavaScript frontend. A client creates a Job from a Source URL or an Upload, then polls the Job until it finishes. The Scheduling Algorithms run in a separate OS process per Job. Job state lives on the local filesystem with a retention sweep, so no database is needed.

### Key decisions

| Decision | Choice | Reason |
|---|---|---|
| Framework | FastAPI + Uvicorn | Pydantic validation, generated `/openapi.json` (Req 6.5), async fetching. |
| Job input encoding | `multipart/form-data` / urlencoded form fields only (`url`, `algorithm`, `file`) | One endpoint serves both the URL and Upload paths without content-type branching. |
| Job isolation | One `multiprocessing` process (spawn start method) per Job | The legacy modules keep state in class attributes (`allroom.roomlist`, `allcourse.courselist`) and a module global (`invalid_course`). A fresh process gives each Job private state (Req 5.4) and lets the runner kill a stuck Job (Req 4.7). |
| Storage | Directory per Job under `JOB_DIR` with `input.txt` and `job.json` | No database (Req 8.1). `job.json` survives a restart, and the sweep works from timestamps. |
| Frontend | Vanilla ES modules, hash router, no build step | Smallest stack that satisfies the "reactive, no full reload" goal. The legacy app used Vue and Buefy via CDN, so a framework can be added later without an API change. |
| Deployment | Single Uvicorn worker | The concurrency cap and unfinished-Job limit are enforced in-process (Req 10). |
| Package layout | New package `scheduler_api/`; legacy algorithm, parser and domain modules move into `scheduler_api/core/` | Keeps the algorithm code unchanged (Req 12.2). Only import paths change. |

Two defects in the legacy code are not carried over. `views.result` compares the query string `methode` to the integers `1` and `2`, so it always runs Hill Climbing. The new API selects the algorithm through an enum (Req 3). The legacy `hill_climbing.initialize` also writes the global `invalid_course`. The new worker reads it inside the Job process and returns it in the result (Req 6.4).

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[Frontend ES modules<br/>hash router + poller]
  end
  subgraph API[FastAPI process - single worker]
    R[Routes /api/*]
    V[Validators]
    F[Input Fetcher<br/>httpx + address guard]
    S[Job Store<br/>filesystem]
    JR[Job Runner<br/>semaphore + deadline]
    SW[Retention Sweeper]
    ST[Static files /]
  end
  W[Worker process per Job<br/>parser + algorithm]
  FS[(JOB_DIR/uuid/<br/>input.txt, job.json)]
  UI -->|POST /api/jobs| R
  UI -->|GET /api/jobs/id every 1-3 s| R
  R --> V --> S
  R --> JR
  JR --> F
  F -->|public URLs only| Net[(Internet)]
  F --> S
  JR -->|spawn, Pipe| W
  W --> JR --> S
  S <--> FS
  SW --> S
  UI -.static.-> ST
```

### Job lifecycle

```mermaid
sequenceDiagram
  participant C as Frontend
  participant A as API
  participant R as Job Runner
  participant W as Worker process
  C->>A: POST /api/jobs (url or file, algorithm)
  A->>A: validate, create Job (pending)
  A-->>C: 202 {id}
  A->>R: schedule(job_id) in background
  R->>R: acquire semaphore, status = running
  R->>R: obtain input (fetch URL or use stored upload)
  R->>W: spawn(input path, algorithm)
  W-->>R: result or error via Pipe (or killed at deadline)
  R->>R: status = succeeded / failed
  loop every 1-3 s while pending/running
    C->>A: GET /api/jobs/{id}
    A-->>C: {status, result?, error?}
  end
```

The 120-second limit (Req 4.7) is a deadline that starts when the Job enters `running`. The fetch gets at most 10 seconds of it. The worker gets the remaining time, and the runner kills the worker process when the deadline passes.

## Components and Interfaces

### Package layout

```
scheduler_api/
  main.py            # app factory, lifespan (startup sweep), static mount, CORS
  settings.py        # env parsing (Req 8.4, 10, 11.1)
  schemas.py         # Pydantic models
  routes.py          # /api/health, /api/jobs
  validators.py      # algorithm enum, filename extension, size cap
  netguard.py        # scheme check, IP classification, resolve + pin
  fetcher.py         # fetch_source_url()
  store.py           # JobStore: create/get/update/sweep, state machine
  runner.py          # JobRunner: semaphore, deadline, process control
  worker.py          # run_job(path, algorithm) executed in the child process
  core/              # relocated: bacafilez.py, class_cons.py, hill_climbing.py,
                     #            simulated_annealing.py, genetic_algorithm.py
web/
  index.html  app.js  api.js  router.js  views/{home,job,about}.js  styles.css
tests/
```

All Python files follow `.editorconfig` (2-space indent).

### HTTP interface

| Method and path | Request | Success | Errors |
|---|---|---|---|
| `GET /api/health` | none | 200 `{"status":"ok"}` | none |
| `POST /api/jobs` | form: `url?`, `file?`, `algorithm?` (default `hill_climbing`) | 202 `JobCreated` | 422 invalid input, 413 upload too large, 429 too many unfinished Jobs |
| `GET /api/jobs/{job_id}` | `job_id` is a UUID | 200 `JobView` | 404 unknown or expired, 422 malformed UUID |
| `GET /openapi.json`, `GET /docs` | none | generated schema | none |
| `GET /` and `/assets/*` | none | static frontend | none |

No endpoint lists Jobs, and no login or session route exists (Req 9). Error bodies use `{"detail": "<message>"}` with a string message.

`POST /api/jobs` validation order: exactly one of `url` / `file` (Req 2.2, 2.3), then algorithm (Req 3), then `.txt` extension and size for uploads (Req 2.4, 2.5), then URL scheme (Req 1.3), then the unfinished-Job limit (Req 10.2). Only after these checks does the API create the Job. The URL host and redirect checks need DNS and the network, so they run in the background and fail the Job (Req 1.4 to 1.7).

### Validators (`validators.py`)

```python
class Algorithm(str, Enum):
  hill_climbing = "hill_climbing"
  simulated_annealing = "simulated_annealing"
  genetic_algorithm = "genetic_algorithm"

MAX_BYTES = 1024 * 1024

def validate_filename(name: str) -> None          # raises InputError unless lower(ext) == ".txt"
async def read_capped(upload, limit=MAX_BYTES) -> bytes   # raises TooLarge if more than limit bytes
```

### Network guard (`netguard.py`)

```python
def check_scheme(url: str) -> None                 # http/https only, else InputError
def is_public_ip(ip: ipaddress._BaseAddress) -> bool
def resolve_public(host: str, port: int) -> list[str]   # raises BlockedAddress if any address is non-public
```

`is_public_ip` returns false for loopback, private, link-local, multicast, reserved, unspecified and carrier-grade NAT addresses. It unwraps IPv4-mapped IPv6 addresses before testing. `resolve_public` rejects the host if any resolved address is non-public.

### Input Fetcher (`fetcher.py`)

```python
async def fetch_source_url(url: str, *, max_bytes=MAX_BYTES, timeout=10.0, max_redirects=3) -> bytes
```

- Handles redirects manually. For each hop it re-runs `check_scheme` and `resolve_public` (Req 1.5).
- Connects to the validated IP and keeps the original `Host` header and TLS `sni_hostname`. This pins the address and prevents DNS rebinding between check and connect.
- Streams the body and aborts as soon as the byte count passes `max_bytes`, with or without a `Content-Length` header (Req 1.6).
- Applies one total timeout of 10 seconds (Req 1.6).
- Raises `FetchError` with a user-facing message for a non-2xx status (includes the code, Req 1.7), blocked address, timeout, and oversize.

### Job Store (`store.py`)

```python
class JobStore:
  def create(self, algorithm: Algorithm, input_bytes: bytes | None, url: str | None) -> Job
  def get(self, job_id: UUID) -> Job | None
  def transition(self, job_id: UUID, new: Status, *, result=None, error=None) -> bool
  def unfinished_count(self) -> int
  def sweep(self, now: datetime, retention: timedelta) -> list[UUID]   # returns removed ids
  def fail_interrupted(self) -> int                                    # startup recovery
```

- Each Job is `JOB_DIR/<uuid4>/`. Directory names are server-generated, and the client-supplied filename is never used in a path (Req 2.6).
- `job.json` is written to a temporary file, then moved with `os.replace` so readers never see a partial file.
- `ALLOWED = {pending: {running}, running: {succeeded, failed}}`. `transition` returns false and changes nothing for any other pair, including any move out of a terminal state (Req 4.5).
- `sweep` deletes each Job directory whose `created_at` is older than the Retention Period (Req 8.2). It also removes directories without a readable `job.json` once their modification time is older than the Retention Period. A background task runs it every 10 minutes, and the lifespan hook runs it once at startup (Req 8.3).
- `fail_interrupted` marks Jobs still `pending` or `running` after a restart as `failed` with the message "Interrupted by a server restart".

### Job Runner (`runner.py`)

```python
class JobRunner:
  def __init__(self, store, max_concurrent: int, job_timeout: float = 120.0)
  def submit(self, job_id: UUID) -> None        # creates an asyncio task, returns immediately
  async def _run(self, job_id: UUID) -> None
```

`_run` does the following:

1. Wait on an `asyncio.Semaphore(max_concurrent)`. The Job stays `pending` until a slot is free (Req 10.1).
2. Transition to `running`, then compute `deadline = now + job_timeout`.
3. If the Job has a Source URL, call `fetch_source_url` and write the bytes to `input.txt`. On `FetchError`, fail the Job with its message.
4. Spawn a `multiprocessing` process (spawn start method) that runs `worker.run_job(path, algorithm)` and sends one message through a `Pipe`. Wait for it in a thread with `asyncio.to_thread` and `Connection.poll(remaining)`.
5. On a result message, transition to `succeeded` or `failed`. If the deadline passes, terminate the process and fail the Job with "Time limit of 120 seconds exceeded" (Req 4.7). If the worker dies or raises an unexpected exception, fail the Job with "The scheduler failed unexpectedly" and log the traceback server-side only (Req 4.6).
6. Release the semaphore in a `finally` block.

### Worker (`worker.py`)

```python
def run_job(path: str, algorithm: str, conn) -> None
```

Runs inside the child process:

1. `Bacafile.checkFormat(path)`. On failure, send `("error", "The file format is invalid")` (Req 5.2).
2. Build `allcourse` and `allroom`. If either `maxID()` is 0, send an error naming the missing part (Req 5.3).
3. Dispatch through `{hill_climbing: hillclimbing(...).start, simulated_annealing: simulated_annealing(c, a, 0.8).simulate, genetic_algorithm: genetic_algorithm(c, a, 400).genetic_start}` (Req 3.4). The parameters 0.8 and 400 match the legacy view.
4. Build a `ScheduleResult` from the algorithm's `var` list, the room list, `gettotalconflictpersks(var)` and `hill_climbing.invalid_course`, then send `("ok", result_dict)`.

The file is read as UTF-8 with replacement for undecodable bytes. The legacy parser reads text with the platform default encoding, which this change does not touch.

### Frontend

- `router.js` maps `#/` (Home with the URL field and the upload control), `#/jobs/<id>` (Job view), and `#/about`. `popstate` and `hashchange` events drive rendering without page loads (Req 7.1, 7.8).
- `api.js` wraps `fetch` and throws a typed `NetworkError` when the request fails or the server is unreachable.
- `views/home.js` shows the URL field first and the file input second, and submits with `FormData` (Req 7.2, 7.3). After the 202 response it sets `location.hash = "#/jobs/" + id`.
- `views/job.js` polls `GET /api/jobs/{id}` every 2 seconds with `setTimeout` while the status is `pending` or `running`, and stops on `succeeded` or `failed` (Req 7.4 to 7.6). On `NetworkError` it shows a connection error with a Retry button (Req 7.7).
- The timetable is one grid per room (days 1 to 5 by hours 7 to 17, matching the legacy template), with course cells coloured per course. All API-provided strings are inserted with `textContent` or `setAttribute`, never `innerHTML` (Req 7.9).
- `views/about.js` renders the contributor list moved from `scheduler_op/contributor.py` and `views.about` into `web/contributors.json` (Req 7.10).

### Settings (`settings.py`)

| Variable | Default | Rule |
|---|---|---|
| `PORT` | 8000 | integer |
| `JOB_DIR` | `<tempdir>/scheduler-op-jobs` | path |
| `RETENTION_HOURS` | 24 | positive integer, else the default (Req 8.4) |
| `MAX_CONCURRENT_JOBS` | 2 | positive integer, else the default |
| `MAX_UNFINISHED_JOBS` | 20 | positive integer, else the default |
| `CORS_ORIGINS` | empty | comma-separated list. Empty means same-origin only and no CORS headers (Req 10.3) |

## Data Models

```python
class Status(str, Enum): pending, running, succeeded, failed

class RoomOut(BaseModel):
  name: str                 # room_id from the file
  start_hour: int
  end_hour: int
  days: list[int]           # subset of 1..5

class EntryOut(BaseModel):
  course: str
  room: str
  day: int                  # 1..5
  start_hour: int           # first occupied hour
  end_hour: int             # last occupied hour, inclusive (same meaning as legacy CSPvar.end)

class ScheduleResult(BaseModel):
  entries: list[EntryOut]
  conflicts: int            # gettotalconflictpersks of the final timetable
  rooms: list[RoomOut]
  invalid_courses: list[str]

class JobCreated(BaseModel): id: UUID

class JobView(BaseModel):
  id: UUID
  status: Status
  algorithm: Algorithm
  created_at: datetime
  result: ScheduleResult | None   # set only when succeeded
  error: str | None               # set only when failed
```

`job.json` stores the `JobView` fields plus `source_url` (optional). `input.txt` holds the Test Case File.

## Error Handling

| Situation | Where | Outcome |
|---|---|---|
| Both or neither of `url` / `file` | route | 422, message names the rule (Req 2.2, 2.3) |
| Unknown algorithm | route | 422, message lists the three values (Req 3.3) |
| Non-`.txt` upload | route | 422 (Req 2.4) |
| Upload over 1 MiB | route | 413 (Req 2.5) |
| URL scheme not http/https | route | 422 (Req 1.3) |
| Too many unfinished Jobs | route | 429 (Req 10.2) |
| Malformed UUID | path validation | 422 (Req 4.9) |
| Unknown or expired Job | route | 404 (Req 4.8) |
| Non-public address, bad redirect, timeout, oversize, non-2xx | runner via `FetchError` | Job `failed` with message (Req 1.4 to 1.7) |
| Invalid format, no rooms, no courses | worker | Job `failed` with message (Req 5.2, 5.3) |
| Algorithm exception or worker crash | runner | Job `failed`, generic message, traceback logged only (Req 4.6) |
| Deadline exceeded | runner | process killed, Job `failed` (Req 4.7) |
| Restart during a Job | startup | Job `failed` "Interrupted by a server restart" |
| API unreachable from the browser | frontend | connection error plus Retry (Req 7.7) |

The URL stored in `job.json` is never rendered unescaped, and error messages never include a stack trace or a filesystem path.

## Testing Strategy

- **Property-based tests** use Hypothesis (already in `requirements.txt`), at least 100 examples per property (`settings(max_examples=100)`). Each test carries a comment `# Feature: reactive-ui-api, Property N: <title>`.
- **Example tests** use `pytest` with FastAPI `TestClient` and `httpx.MockTransport` for the fetcher. They cover the HTTP contract, redirects, status codes, CORS, health, static root, and the 429 limit.
- **Integration tests** use a fake slow algorithm to check the concurrency cap (Req 10.1), the non-blocking response (Req 1.2, 4.1), and the time limit with a shortened `job_timeout` (Req 4.7). One end-to-end test runs each algorithm on `docs/Testcase.txt` to `Testcase3.txt`.
- **Characterization tests** run the relocated algorithms with `random.seed(...)` on the sample files and compare to values recorded from the legacy modules before the move (Req 12.2).
- **Frontend tests** (Node's built-in test runner with `jsdom`, or Playwright) cover polling, rendering, error display, the shareable link, and escaping with a mocked `fetch` and fake timers (Req 7). No build tool is added.
- **Smoke tests** check the route table for login routes (Req 9.2), `/openapi.json` for the result schema (Req 6.5), the Dockerfile `CMD`, the CI Python matrix, and absence of Django and database packages in `requirements.txt` (Req 8.1, 12.1, 12.3).
- Test files are plain `pytest` modules under `tests/`. CI changes from `python manage.py test` to `pytest`.

Not property-tested: UI rendering, deployment configuration, and process-level concurrency. They use the example, integration and smoke tests above.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system. It is a formal statement about what the system should do. Properties connect the human-readable requirements to machine-verifiable correctness guarantees.*

### Property 1: Only http and https schemes are accepted

*For any* URL string, `check_scheme` accepts it if and only if its scheme is `http` or `https` (case-insensitive).

**Validates: Requirements 1.3**

### Property 2: The address guard accepts exactly public addresses

*For any* IPv4 or IPv6 address, `is_public_ip` returns false when the address is loopback, private, link-local, multicast, reserved, unspecified or carrier-grade NAT, or an IPv4-mapped IPv6 address whose embedded IPv4 address falls in one of those classes. It returns true otherwise. *For any* hostname whose resolved set contains at least one non-public address, `resolve_public` raises `BlockedAddress`.

**Validates: Requirements 1.4, 1.5**

### Property 3: Size limit is exact regardless of how the body is delivered

*For any* body and any chunking of that body, with or without a `Content-Length` header, `fetch_source_url` returns the full body if its length is at most 1 MiB. It raises `FetchError` if the length is greater than 1 MiB.

**Validates: Requirements 1.6**

### Property 4: Upload extension check

*For any* filename, `validate_filename` accepts it if and only if the lower-cased extension after the last dot is `txt`.

**Validates: Requirements 2.4**

### Property 5: Stored paths are server-generated and contained

*For any* client-supplied filename, including path separators, `..`, drive prefixes, null bytes and Unicode, the path created by `JobStore.create` is inside `JOB_DIR`, its final component is `input.txt`, and its parent directory name is a valid UUID unrelated to the filename.

**Validates: Requirements 2.6**

### Property 6: Algorithm field accepts exactly the three values

*For any* string used as the `algorithm` value, `POST /api/jobs` accepts it if and only if it equals `hill_climbing`, `simulated_annealing` or `genetic_algorithm`. Every other value gets HTTP 422.

**Validates: Requirements 3.1, 3.3**

### Property 7: Job status transitions follow the allowed order

*For any* sequence of requested transitions applied to a new Job, the store applies a transition only if it is `pending` to `running`, `running` to `succeeded`, or `running` to `failed`. The status never moves backward and never leaves `succeeded` or `failed`.

**Validates: Requirements 4.5**

### Property 8: Malformed Job identifiers give 422

*For any* path segment that is not a valid UUID, `GET /api/jobs/{segment}` returns HTTP 422.

**Validates: Requirements 4.9**

### Property 9: Parser state does not leak between Jobs

*For any* two valid Test Case Files A and B processed in that order by the worker, the rooms and invalid courses in the result for B equal those produced when B is processed alone in a fresh process.

**Validates: Requirements 5.4**

### Property 10: Schedule Result is self-consistent

*For any* valid generated Test Case File and any Scheduling Algorithm, every entry in the result has `day` in 1 to 5, `start_hour <= end_hour`, and a room name that appears in `rooms`. The `rooms` list equals the rooms parsed from the file. `conflicts` equals the conflict total recomputed from the returned entries with the reference function `gettotalconflictpersks`.

**Validates: Requirements 6.1, 6.2, 6.3**

### Property 11: Retention sweep removes exactly the expired Jobs

*For any* set of Jobs with arbitrary creation times, any current time and any positive Retention Period, `sweep` removes the Jobs whose age exceeds the Retention Period together with their files, and leaves every other Job and its files unchanged. Sweeping twice gives the same result as sweeping once.

**Validates: Requirements 8.2**

### Property 12: Retention setting parsing

*For any* string value of `RETENTION_HOURS`, the setting equals the integer value when the string is a positive integer, and equals the default of 24 otherwise.

**Validates: Requirements 8.4**
