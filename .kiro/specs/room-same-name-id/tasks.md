# Implementation Plan

## Overview

Fix issue #4: give each distinct room name one id in `allroom.__init__`, so conflict detection compares real rooms. Tasks run in order: exploration test, preservation tests, fix, property tests, checkpoint.

## Tasks

- [x] 1. Write exploration test that fails on unfixed code
  - Add a Django `TestCase` in `scheduler_op/tests.py` that parses `docs/Testcase.txt` and asserts the four rooms have four distinct ids
  - Run it on unfixed code and confirm it fails
  - _Requirements: 1.1, 2.1_

- [x] 2. Write preservation tests that pass on unfixed code
  - [x] 2.1 Add example tests for parsed fields, fixed room constraint actions, `getvalidroom`, and repeated `allroom` construction
    - _Requirements: 3.1, 3.2, 3.3, 3.4_
  - [x] 2.2 Add smoke tests that run each of the three algorithms on `docs/Testcase.txt` and assert a result
    - _Requirements: 3.5_

- [x] 3. Implement the fix in `allroom.__init__`
  - [x] 3.1 Reset `roomlist` and the id counter, map each room name to one id, and pass that id to `room(...)` instead of the builtin `id`
    - _Requirements: 2.1, 2.2_
  - [x] 3.2 Re-run the exploration test and confirm it passes
    - _Requirements: 2.1_

- [x] 4. Add property tests
  - [x] 4.1 Add pinned `hypothesis` to `requirements.txt`
    - _Requirements: 2.1_
  - [x] 4.2 Write property test for Property 1: room id equality matches name equality
    - **Property 1: Room id equality matches name equality**
    - **Validates: Requirements 2.1, 2.2**
  - [x] 4.3 Write property test for Property 2: conflict detection matches the reference model
    - **Property 2: Conflict detection matches the reference model**
    - **Validates: Requirements 2.3, 1.3**

- [x] 5. Checkpoint
  - Run `python manage.py test` with `SECRET_KEY` set and confirm all tests pass; ask the user if questions arise
  - _Requirements: 3.5_

## Notes

- Tests use 2-space indent per `.editorconfig`.
- Property tests run at least 100 examples each.
