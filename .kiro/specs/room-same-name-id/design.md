# Room Same Name Id Bugfix Design

## Overview

`allroom.__init__` in `scheduler_op/class_cons.py` builds each `room` with `room(id, ...)`. Here `id` is the Python builtin, not `self.id`, so every room gets the same `roomid`. The algorithms compare `roomid` to detect conflicts, so courses in different rooms collide. The fix gives each distinct room name one integer id, shared by every line that repeats that name.

## Glossary

- **Bug_Condition (C)**: A parsed room list in which room identity (`room.id`) does not match room name identity (`room.room_id`).
- **Property (P)**: For any two parsed rooms, `a.id == b.id` if and only if `a.room_id == b.room_id`.
- **Preservation**: Parsing of name, hours and days, room constraints, room filtering, and algorithm output shape stay the same.
- **allroom**: Class in `scheduler_op/class_cons.py` that parses the `Ruangan` section.
- **roomid**: The `CSPvar` field compared by `conflictcheck` and `conflictcheckpersks`.

## Bug Details

### Bug Condition

The bug appears on every parsed file with at least two room lines, because `room(id, ...)` stores the builtin `id` function in each `room.id`. All rooms therefore share one `roomid`. Lines that repeat a name have no deliberate shared identity either.

```
FUNCTION isBugCondition(rooms)
  INPUT: rooms, the list produced by allroom for a test-case file
  RETURN EXISTS a, b IN rooms WHERE
         (a.id == b.id) != (a.room_id == b.room_id)
END FUNCTION
```

### Examples

- `docs/Testcase.txt` has rooms `7602`, `7603`, `7610`, `Labdas2`. All four have the same `id` today. Expected: four distinct ids.
- A file listing `7602` twice (different days). Expected: both lines share one id.
- IF2110 in 7602 and IF2170 in 7610 at the same time are reported as conflicting today. Expected: no conflict.

## Expected Behavior

### Preservation Requirements

- Room name, start, end and valid days are parsed as before (3.1).
- Fixed room constraints still match by room name (3.2).
- Unconstrained courses still consider only rooms that fit (3.3).
- Repeated `allroom` construction still starts from an empty list (3.4).
- All three algorithms still return results for valid files (3.5).

## Hypothesized Root Cause

1. `room(id, r_id, ...)` passes the builtin `id`. The intended value was `self.id`. This is confirmed by reading the code.
2. Even with `self.id`, ids would be unique per line, not per name. Same-name lines would then be treated as different rooms and could be double-booked. The id must come from the name.

## Fix Implementation

In `allroom.__init__` (`scheduler_op/class_cons.py`):

- Clear `roomlist` and reset the id counter at the start.
- Keep a local dict `name_to_id`. For each parsed room line, take the existing id for the name, or assign the next integer for a new name.
- Construct `room(name_to_id[name], r_id, start, end, vday)`.
- Leave `maxID()` as is. Its only caller (`views.py`) tests `> 0`, so counting room lines remains correct.

No change to `room`, `course`, `CSPvar`, the three algorithms, or views. Name comparison is exact and case-sensitive, as `room_cons` matching is today.

## Testing Strategy

`scheduler_op/tests.py` is empty. Add Django `TestCase` tests with 2-space indent per `.editorconfig`, and property tests with `hypothesis` (add a pinned entry to `requirements.txt`). Each property runs at least 100 examples. Property tests write generated room lists to a temporary file in the test-case format and parse them with `allroom`.

### Exploration Test

Parse `docs/Testcase.txt` and assert the four rooms have four distinct ids. It fails on unfixed code.

### Fix Checking

Property 1 and Property 2 below.

### Preservation Checking

Example tests on `docs/Testcase.txt`: parsed fields (3.1), fixed room actions from `getallaction` (3.2), `getvalidroom` results (3.3), double construction (3.4), and each algorithm returning a result (3.5). Observe results on unfixed code first and keep them passing after the fix.

## Correctness Properties

### Property 1: Room id equality matches name equality

*For any* list of room lines, and any two parsed rooms `a` and `b`, `a.id == b.id` if and only if `a.room_id == b.room_id`.

**Validates: Requirements 2.1, 2.2**

### Property 2: Conflict detection matches the reference model

*For any* two `CSPvar` assignments built from parsed rooms, `conflictcheck` is true if and only if they have equal `roomid`, equal `day`, and overlapping `[start, end]` intervals. Assignments in rooms with different ids never conflict.

**Validates: Requirements 2.3, 1.3**
