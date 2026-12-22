# Design Document

## Overview

This feature replaces the partial `Bacafile.checkFormat` check with a dedicated validator that checks a Test_Case_File completely before the Worker runs. It addresses GitHub issue #5 (structure check plus a specific pattern per line type) in the current FastAPI and JavaScript architecture described in `reactive-ui-api`.

### Key decisions

| Decision | Choice | Reason |
|---|---|---|
| Validator module | New pure module `scheduler_api/file_validator.py`. `validate_text(text) -> list[ValidationError]` has no I/O. `validate_file(path)` reads bytes, decodes UTF-8 and calls it. | Testable directly and with property-based tests. Both the Job Runner and the legacy `checkFormat` wrapper can use it. |
| Where validation runs | In `JobRunner._execute`, after the input exists (upload bytes or fetched Source URL content) and before `_run_worker`. | One place covers both input paths (Req 1.1, 1.2). A bad file never pays for a spawned process (Req 1.3). |
| Not in `POST /api/jobs` | The route keeps its extension and size checks. | A Source URL file does not exist at request time, so route-level validation would cover only half of the inputs. Returning 202 for every accepted request keeps one client flow. |
| Off the event loop | `await asyncio.to_thread(validate_file, path)` | The validator is CPU-bound for up to 1 MiB. The thread keeps the API responsive (Req 1.5). |
| Error transport | The Job still fails with the message "The file format is invalid". Two new optional Job fields carry the detail: `validation_errors` (first 50) and `validation_error_total`. | Existing clients and tests that read `error` keep working (Req 8.3, 8.4). The detail is structured, so the Frontend does not parse text. |
| Collect all errors | The validator keeps going after an error. | The user fixes everything in one pass (Req 6.1). |
| Field-by-field checks | Lines are split on `;` and each field is checked with an anchored `re.fullmatch`. | Gives per-field messages and fixes the old regex bug where `.` matched any character. The patterns are anchored and have no nested quantifiers, so matching time is linear in line length. |
| Parser untouched | `allroom`, `allcourse` and the parsing helpers in `bacafilez.py` do not change. `Bacafile.checkFormat` returns True when `validate_file(filename)` reports no error other than the no-rooms and no-courses errors, so the Worker keeps its older messages (Req 8.3). | Keeps the characterization tests and `tests/fixtures/generate_baseline.py` working (Req 8.2, 8.5). `worker.compute_result` keeps calling it as a second line of defence. |
| No credits-versus-window rule | A course whose credits exceed its time window is valid. | `docs/Testcase2.txt` contains such courses, and the algorithms report them as unscheduled (Req 5.6). |
| Repeated IDs | Repeated room and course IDs are valid. | The Parser maps equal room names to one room, and the samples repeat course IDs (Req 5.7, 5.8). |

Out of scope: changing the file format, client-side validation, and returning format errors from `POST /api/jobs`.

## Architecture

```mermaid
flowchart TD
  A[POST /api/jobs url or file] --> B[routes.create_job]
  B -->|202 id| C[JobRunner._execute]
  C --> D{source_url?}
  D -- yes --> E[fetch_source_url, write input.txt]
  D -- no --> F[input.txt already stored]
  E --> G[validate_file in thread]
  F --> G
  G -->|errors| H[transition failed: error, validation_errors, validation_error_total]
  G -->|no errors| I[spawn Worker]
  G -. OSError or unexpected exception .-> J[transition failed: generic message]
  I --> K[transition succeeded or failed]
  H --> L[GET /api/jobs/id]
  K --> L
  L --> M[Frontend job view]
```

Validation state machine inside `validate_text`:

```mermaid
stateDiagram-v2
  [*] --> ExpectRoomHeader
  ExpectRoomHeader --> Rooms: Ruangan
  Rooms --> Courses: Jadwal
  Rooms --> Rooms: room line or blank
  Courses --> Courses: course line or blank
  Courses --> [*]: end of file
```

## Components and Interfaces

### `scheduler_api/file_validator.py` (new)

```python
@dataclass(frozen=True)
class ValidationError:
  line: int      # 1-based
  message: str   # human-readable reason

MAX_ERRORS_REPORTED = 50

def validate_text(text: str) -> list[ValidationError]: ...
def validate_file(path: str | Path) -> list[ValidationError]: ...   # raises OSError if unreadable
def summarize(errors: list[ValidationError]) -> tuple[list[ValidationError], int]: ...
    # returns (first MAX_ERRORS_REPORTED errors, total count)
```

Field rules used by `validate_text`:

| Field | Rule |
|---|---|
| Header | `line.strip().lower() == "ruangan"` or `"jadwal"` |
| ID | `re.fullmatch(r"\S+", field)` |
| Time_Value | `re.fullmatch(r"([01]\d\|2[0-3])\.([0-5]\d)", field)` |
| Day_List | `re.fullmatch(r"[1-5](,[1-5])*", field)` and no repeated digit |
| Credits | `re.fullmatch(r"[1-9]\d*", field)` |
| Room_Constraint | `"-"` or an ID in the set of room IDs collected from the room section |

Processing steps:

1. Split with `text.splitlines()`. This handles `\n` and `\r\n` (Req 2.6).
2. If every line is blank, return one error "the file is empty" (Req 2.8).
3. Skip blank lines. The first non-blank line must be the Room_Header (Req 2.1).
4. In the room section, a non-blank line is either the Schedule_Header (switch state; a second one is an error, Req 2.2) or a Room_Line checked for four fields and each field rule.
5. In the course section, a non-blank line is a Course_Line checked for six fields. A four-field line gets the normal field-count error, which covers a Room_Line after the header (Req 2.9).
6. Room constraints are checked after the first pass against the collected room IDs, so that a malformed room line does not hide constraint errors. A room line that fails only on a time or day rule still contributes its ID.
7. At the end, report a missing room line (Req 2.3), a missing Schedule_Header (Req 2.2) and a missing course line (Req 2.4).
8. Sort errors by line number (stable) and return.

Start and end are compared as `(hh, mm)` tuples, and an error is reported when `start >= end` (Req 3.4, 4.5). Messages name the field, for example `line 7: field "credits" must be a positive integer, got "3x"`. Echoed values are truncated to 40 characters. Messages for a wrong field count state the expected and the actual count (Req 3.6, 4.8).

`validate_file` reads with `Path.read_bytes()` (which closes the file and never writes, Req 7.2) and decodes as UTF-8. On `UnicodeDecodeError` it returns one error on line 1 with an encoding message (Req 7.1). `OSError` propagates.

### `scheduler_api/schemas.py` (modified)

```python
class ValidationIssue(BaseModel):
  line: int
  message: str

class JobView(BaseModel):
  ...                                              # existing fields unchanged
  validation_errors: list[ValidationIssue] | None = None
  validation_error_total: int | None = None
```

`JobRecord` inherits both fields, so `job.json` stores them (Req 6.9). Records written before this change load with `None` for both.

### `scheduler_api/store.py` (modified)

`JobStore.transition` gains two keyword arguments, `validation_errors: list[ValidationIssue] | None = None` and `validation_error_total: int | None = None`. They are stored only when the new status is `failed`. The state machine (`ALLOWED`) is unchanged.

### `scheduler_api/runner.py` (modified)

`_execute` gets one step between the fetch and the `remaining <= 0` check:

```python
errors = await asyncio.to_thread(validate_file, self.store.input_path(job_id))
if errors:
  shown, total = summarize(errors)
  self.store.transition(
    job_id, Status.failed, error=FORMAT_INVALID,       # "The file format is invalid"
    validation_errors=[ValidationIssue(line=e.line, message=e.message) for e in shown],
    validation_error_total=total,
  )
  return
```

An `OSError` or any other exception from `validate_file` propagates to `_run`, which already logs the traceback and fails the Job with `GENERIC_FAILURE` (Req 7.3, 7.4). The time spent validating counts against the existing deadline.

### `scheduler_api/core/bacafilez.py` (modified)

`checkFormat(filename)` returns True when `validate_file(filename)` reports no error other than the no-rooms and no-courses errors (`KIND_NO_ROOMS`, `KIND_NO_COURSES`). The file imports the validator from `scheduler_api.file_validator`, which has no dependency on `core`, so there is no import cycle. The other methods are untouched.

### `scheduler_api/worker.py` (unchanged)

`compute_result` still calls `checkFormat` and raises `WorkerError("The file format is invalid")`. After the runner change this branch is reached only when the Worker is called directly, as in the existing tests.

### Frontend (`web/`)

- New pure helper `web/validation.js` exports `buildValidationErrors(doc, errors, total)`. It returns a `<ul class="validation-errors">` with one `<li>` per error, written as `Line N: reason`, followed by a `<p class="validation-more">` reading "and K more errors not shown" when `total > errors.length` (Req 6.10, 6.11). All text goes through `textContent` (Req 6.12).
- `web/views/job.js`: in the `failed` branch, when `job.validation_errors` is a non-empty array, show the error message followed by the list. Otherwise behaviour is unchanged.
- `web/styles.css`: a few rules for the list.

## Data Models

`ValidationError` is an in-memory dataclass. `ValidationIssue` is its serialised form (`line`, `message`).

Example Job_View for a failed validation:

```json
{
  "id": "…",
  "status": "failed",
  "algorithm": "hill_climbing",
  "created_at": "…",
  "result": null,
  "error": "The file format is invalid",
  "validation_errors": [
    {"line": 3, "message": "field \"end\" must be HH.MM with HH 00-23 and MM 00-59, got \"25.00\""}
  ],
  "validation_error_total": 1
}
```

## Error Handling

| Condition | Behavior |
|---|---|
| Format errors | All collected and sorted. The Job fails with "The file format is invalid", the first 50 errors and the total (Req 6.1 to 6.7). |
| Invalid UTF-8 | One line-1 encoding error in the same format (Req 7.1). |
| No rooms or no courses | Reported by the validator as a structural error. The older Worker messages remain for direct Worker calls (Req 8.3). |
| Input file unreadable | `OSError` reaches `_run`. The Job fails with the generic message and the traceback is logged only (Req 7.3). |
| Unexpected validator exception | Same path as above (Req 7.4). |
| Messages echo file content | Echoed values are truncated to 40 characters. The Frontend uses `textContent`. |
| Old `job.json` without the new fields | Loads with `None` for both fields. |

## Testing Strategy

- **Property-based tests** use Hypothesis (already in `requirements.txt`) with `settings(max_examples=100)` or more. Each test has a comment `# Feature: input-file-format-validation, Property N: <title>`. Generators build valid files from lists of room and course records, then mutate them. The tests live in `tests/test_file_validator_property.py`.
- **Example tests** in `tests/test_file_validator_examples.py` and `tests/test_runner_validation_examples.py`:
  - The four `docs/Testcase*.txt` files report no errors (Req 8.1), including the Testcase2 credits and repeated-ID cases.
  - Empty and blank-only files, a room line after `Jadwal`, expected and actual counts in messages, file bytes unchanged after validation (Req 2.8, 2.9, 7.2).
  - Runner tests with a fake worker target: a bad upload fails without spawning the Worker (Req 1.1, 1.3), a bad Source URL body fails the same way via `httpx.MockTransport` (Req 1.2), a valid file reaches the Worker (Req 1.4), the Job carries the message and fields (Req 6.4 to 6.8), a missing input file and a patched raising validator give the generic failure (Req 7.3, 7.4).
  - A slow validation does not block `GET /api/health` (Req 1.5).
  - `/openapi.json` still contains every earlier `JobView` field (Req 8.4).
- **Frontend tests** use the existing Node test runner under `web/tests` with a mocked `getJob` and fake timers: the list renders with line numbers (Req 6.10), the "K more" note appears only when the total exceeds the list (Req 6.11), and a message containing `<img onerror=…>` becomes text (Req 6.12).
- CI runs `pytest`, so no CI change is needed.

Not property-tested: UI rendering, runner orchestration and API schema compatibility. They use the example tests above.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system. It is a formal statement about what the system should do. Properties connect the human-readable requirements to machine-verifiable correctness guarantees.*

### Property 1: Harmless variations are accepted

*For any* generated valid file, inserting blank lines between or after lines, converting line endings to `\r\n`, changing the letter case of the two headers, and repeating room lines or course lines SHALL leave the Validation_Report empty.

**Validates: Requirements 2.5, 2.6, 2.7, 5.7, 5.8**

### Property 2: Structural damage is rejected

*For any* generated valid file, removing the room header, removing or duplicating the schedule header, removing all room lines, removing all course lines, or moving a room line after the schedule header SHALL produce a non-empty Validation_Report.

**Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.9**

### Property 3: Time_Value validity

*For any* string used as a time field on a room or course line, the validator SHALL accept the field if and only if it matches `HH.MM` with HH in 00 to 23, MM in 00 to 59 and a literal `.` separator.

**Validates: Requirements 3.3, 4.4, 5.1, 5.4, 5.5**

### Property 4: Start must precede end

*For any* pair of valid Time_Values on a room or course line, the line SHALL be accepted if and only if start is earlier than end.

**Validates: Requirements 3.4, 4.5**

### Property 5: Day_List validity

*For any* string used as a day field on a room or course line, the validator SHALL accept the field if and only if it is a comma-separated list of digits from 1 to 5 with no repeats.

**Validates: Requirements 3.5, 4.7, 5.2, 5.3**

### Property 6: Field-count enforcement

*For any* generated room line with a field count other than four, or course line with a field count other than six, the Validation_Report SHALL contain an error for that line whose message contains both the expected and the actual count.

**Validates: Requirements 3.1, 3.6, 4.1, 4.8**

### Property 7: ID validity

*For any* string used as a room ID or course ID, the validator SHALL accept it if and only if it is non-empty and contains no whitespace.

**Validates: Requirements 3.2, 4.2**

### Property 8: Credits validity

*For any* string used as the credits field, the validator SHALL accept it if and only if it is a positive integer, regardless of the course time window.

**Validates: Requirements 4.6, 5.6**

### Property 9: Room constraint resolution

*For any* generated file, a course line SHALL be accepted on its room constraint if and only if the constraint is `-` or equals a room ID declared in the room section.

**Validates: Requirements 4.3, 4.10**

### Property 10: Errors are collected, ordered and well-formed

*For any* generated valid file in which N distinct lines are corrupted independently, the Validation_Report SHALL contain at least one error whose line number is that of each corrupted line and whose message names the corrupted field, SHALL be ordered by non-decreasing line number, and every error SHALL have a line number from 1 to the file's line count and a non-empty message.

**Validates: Requirements 3.7, 4.9, 6.1, 6.2, 6.3**

### Property 11: Validator never raises on arbitrary bytes

*For any* byte string written to a file, `validate_file` SHALL return a list of errors without raising, and an input that is not valid UTF-8 SHALL produce a non-empty report. *For any* string, `validate_text` SHALL return a list without raising.

**Validates: Requirements 7.1**

### Property 12: Round trip with the Parser

*For any* generated valid set of rooms and courses, serializing it to the file format, validating it (empty report) and parsing it with `allroom` and `allcourse` SHALL yield the original room and course values.

**Validates: Requirements 8.2**

### Property 13: Report summary keeps the first 50 and the total

*For any* Validation_Report of any length, `summarize` SHALL return the first `min(50, n)` errors in their original order and SHALL return the total `n`.

**Validates: Requirements 6.5, 6.6, 6.7**

### Property 14: Job record round trip

*For any* list of at most 50 `ValidationIssue` values and any non-negative total at least as large as the list length, a failed `JobRecord` written by `JobStore` and read back SHALL contain equal `validation_errors` and `validation_error_total`.

**Validates: Requirements 6.9**

### Property 15: `checkFormat` agrees with the validator

*For any* generated or arbitrary text written to a file, `Bacafile.checkFormat(path)` SHALL return `True` if and only if `validate_file(path)` returns no error other than the "no room lines" and "no course lines" errors (`KIND_NO_ROOMS`, `KIND_NO_COURSES`). `checkFormat` ignores those two errors so the Worker keeps its older messages (Req 8.3).

**Validates: Requirements 8.5**
