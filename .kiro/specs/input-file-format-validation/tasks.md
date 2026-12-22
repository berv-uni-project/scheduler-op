# Implementation Plan: Input File Format Validation

## Overview

Add `scheduler_api/file_validator.py`, call it from `JobRunner._execute`, carry the result through two new optional Job fields, render it in the Frontend, and cover it with pytest examples, Hypothesis property tests and Node tests. Python code follows `.editorconfig` (2-space indent, LF, final newline). Python tests go in `tests/` and run with `pytest`. Frontend tests go in `web/tests` and use the existing Node test runner.

## Tasks

- [x] 1. Build the validator module
  - [x] 1.1 Create `scheduler_api/file_validator.py` with the `ValidationError` dataclass, `MAX_ERRORS_REPORTED` and the field rule helpers
    - Anchored `re.fullmatch` rules for ID, Time_Value (`HH.MM` with literal `.`), Day_List (1-5, no repeats) and Credits (positive integer)
    - Helper to compare two Time_Values as `(hh, mm)` tuples
    - Truncate echoed field values to 40 characters in messages
    - _Requirements: 3.2, 3.3, 3.5, 4.2, 4.4, 4.6, 4.7, 5.1, 5.2, 5.3, 5.4, 5.5_
  - [x] 1.2 Implement `validate_text(text)` with the section state machine and per-line checks
    - Use `splitlines()`, skip blank lines, case-insensitive headers, empty-file error
    - Room line (4 fields) and course line (6 fields) checks, start earlier than end, count errors naming expected and actual
    - Collect declared room IDs, then check course room constraints (`-` or declared)
    - Report missing rooms, missing `Jadwal`, duplicate `Jadwal` and missing courses; accept repeated room and course IDs and credits above the time window
    - Return errors sorted by line number
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 3.1, 3.4, 3.6, 3.7, 4.1, 4.3, 4.5, 4.8, 4.9, 4.10, 5.6, 5.7, 5.8, 6.1, 6.2, 6.3_
  - [x] 1.3 Implement `validate_file(path)` and `summarize(errors)`
    - `validate_file` uses `Path.read_bytes()`, decodes UTF-8 and returns a single line-1 encoding error on `UnicodeDecodeError`; `OSError` propagates
    - `summarize` returns the first 50 errors in order and the total count
    - _Requirements: 6.6, 6.7, 7.1, 7.2_

- [x] 2. Carry validation details through the API
  - [x] 2.1 Add `ValidationIssue` and the optional `validation_errors` and `validation_error_total` fields to `JobView` in `scheduler_api/schemas.py`
    - Default both to `None` so old `job.json` files and existing clients keep working
    - _Requirements: 6.5, 6.7, 6.8, 8.4_
  - [x] 2.2 Extend `JobStore.transition` in `scheduler_api/store.py` with the two keyword arguments, stored only when the new status is `failed`
    - Leave `ALLOWED` and the other methods unchanged
    - _Requirements: 6.8, 6.9_
  - [x] 2.3 Call the validator from `JobRunner._execute` in `scheduler_api/runner.py`
    - Run `validate_file` with `asyncio.to_thread` after the input exists and before `_run_worker`
    - On errors, fail the Job with "The file format is invalid", the first 50 issues and the total, without spawning the Worker
    - Let `OSError` and other exceptions reach `_run` so they become the generic failure
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 6.4, 6.5, 6.6, 6.7, 7.3, 7.4_
  - [x] 2.4 Reduce `Bacafile.checkFormat` in `scheduler_api/core/bacafilez.py` to `return not validate_file(filename)`
    - Leave the other `Bacafile` methods unchanged
    - _Requirements: 8.2, 8.5_

- [x] 3. Checkpoint: run `pytest` and confirm the existing suite still passes; ask the user if questions arise

- [x] 4. Frontend display
  - [x] 4.1 Create `web/validation.js` with `buildValidationErrors(doc, errors, total)`
    - A list of `Line N: reason` items and a "K more errors not shown" note when `total > errors.length`, all through `textContent`
    - _Requirements: 6.10, 6.11, 6.12_
  - [x] 4.2 Update the `failed` branch in `web/views/job.js` to show the list when `job.validation_errors` is non-empty, and add styles in `web/styles.css`
    - _Requirements: 6.10, 6.11_

- [x] 5. Example and integration tests
  - [x] 5.1 Add validator examples in `tests/test_file_validator_examples.py`
    - The four `docs/Testcase*.txt` files report no errors, including the Testcase2 credits and repeated-ID cases
    - Empty and blank-only file, room line after `Jadwal`, expected and actual counts in messages, invalid UTF-8, file bytes unchanged
    - _Requirements: 2.8, 2.9, 3.6, 4.8, 5.6, 5.7, 7.1, 7.2, 8.1_
  - [x] 5.2 Add runner and API examples in `tests/test_runner_validation_examples.py`
    - A bad upload fails without spawning the Worker; a bad Source URL body (via `httpx.MockTransport`) fails the same way; a valid file reaches the Worker
    - The failed Job carries the error message, `validation_errors` and `validation_error_total`; succeeded and other failed Jobs carry `null`
    - A missing input file and a patched raising validator give the generic failure with no stack trace
    - A slow validation does not block `GET /api/health`
    - `/openapi.json` still lists every earlier `JobView` field
    - The existing worker and runner tests still pass unchanged
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 6.4, 6.5, 6.7, 6.8, 7.3, 7.4, 8.3, 8.4_
  - [x] 5.3 Add Node tests in `web/tests` for `buildValidationErrors` and the job view
    - List renders line numbers and reasons; the "more" note appears only when the total exceeds the list; markup in a message becomes text
    - _Requirements: 6.10, 6.11, 6.12_

- [x] 6. Property-based tests in `tests/test_file_validator_property.py` (Hypothesis, at least 100 examples each)
  - [x] 6.1 Write property test for harmless variations (Property 1)
    - **Property 1: Harmless variations are accepted**
    - **Validates: Requirements 2.5, 2.6, 2.7, 5.7, 5.8**
  - [x] 6.2 Write property test for structural damage (Property 2)
    - **Property 2: Structural damage is rejected**
    - **Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.9**
  - [x] 6.3 Write property test for Time_Value validity (Property 3)
    - **Property 3: Time_Value validity**
    - **Validates: Requirements 3.3, 4.4, 5.1, 5.4, 5.5**
  - [x] 6.4 Write property test for start before end (Property 4)
    - **Property 4: Start must precede end**
    - **Validates: Requirements 3.4, 4.5**
  - [x] 6.5 Write property test for Day_List validity (Property 5)
    - **Property 5: Day_List validity**
    - **Validates: Requirements 3.5, 4.7, 5.2, 5.3**
  - [x] 6.6 Write property test for field-count enforcement (Property 6)
    - **Property 6: Field-count enforcement**
    - **Validates: Requirements 3.1, 3.6, 4.1, 4.8**
  - [x] 6.7 Write property test for ID validity (Property 7)
    - **Property 7: ID validity**
    - **Validates: Requirements 3.2, 4.2**
  - [x] 6.8 Write property test for credits validity (Property 8)
    - **Property 8: Credits validity**
    - **Validates: Requirements 4.6, 5.6**
  - [x] 6.9 Write property test for room constraint resolution (Property 9)
    - **Property 9: Room constraint resolution**
    - **Validates: Requirements 4.3, 4.10**
  - [x] 6.10 Write property test for collected, ordered and well-formed errors (Property 10)
    - **Property 10: Errors are collected, ordered and well-formed**
    - **Validates: Requirements 3.7, 4.9, 6.1, 6.2, 6.3**
  - [x] 6.11 Write property test that the validator never raises on arbitrary bytes (Property 11)
    - **Property 11: Validator never raises on arbitrary bytes**
    - **Validates: Requirements 7.1**
  - [x] 6.12 Write round-trip property test against the Parser (Property 12)
    - **Property 12: Round trip with the Parser**
    - **Validates: Requirements 8.2**
  - [x] 6.13 Write property test for the report summary (Property 13)
    - **Property 13: Report summary keeps the first 50 and the total**
    - **Validates: Requirements 6.5, 6.6, 6.7**
  - [x] 6.14 Write property test for the Job record round trip (Property 14)
    - **Property 14: Job record round trip**
    - **Validates: Requirements 6.9**
  - [x] 6.15 Write property test that `checkFormat` agrees with the validator (Property 15)
    - **Property 15: `checkFormat` agrees with the validator**
    - **Validates: Requirements 8.5**

- [x] 7. Final checkpoint: run `pytest` and the Node tests on the full suite; ask the user if questions arise

## Task Dependency Graph

```json
{
"waves": [
  { "id": 0, "tasks": ["1.1"] },
  { "id": 1, "tasks": ["1.2"] },
  { "id": 2, "tasks": ["1.3", "2.1"] },
  { "id": 3, "tasks": ["2.2", "2.4", "4.1"] },
  { "id": 4, "tasks": ["2.3", "4.2"] },
  { "id": 5, "tasks": ["3"] },
  { "id": 6, "tasks": ["5.1", "5.2", "5.3", "6.1", "6.2", "6.3", "6.4", "6.5", "6.6", "6.7", "6.8", "6.9", "6.10", "6.11", "6.12", "6.13", "6.14", "6.15"] },
  { "id": 7, "tasks": ["7"] }
]
}
```
