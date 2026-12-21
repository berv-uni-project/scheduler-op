# Bugfix Requirements Document

## Introduction

GitHub issue #4 ("Same Name for Room") reports that handling of rooms with the same name was accidentally removed. In `scheduler_op/class_cons.py`, `allroom.__init__` calls `room(id, ...)` with the Python builtin `id` instead of the running counter `self.id`. Every room therefore receives the same `id` value. The algorithms (`hill_climbing.py`, `simulated_annealing.py`, `genetic_algorithm.py`) detect conflicts by comparing `roomid`, so the room identity they use is wrong. Rooms with different names are treated as one room, and the code has no deliberate rule for rooms that are listed more than once under the same name.

## Bug Analysis

### Current Behavior (Defect)

1.1 WHEN a test case lists two or more rooms with different names THEN the system gives all of them the same `roomid`, so courses in different rooms are reported as conflicting.

1.2 WHEN a test case lists the same room name on more than one line (for example with different hours or days) THEN the system does not give those lines a deliberate shared identity, so the room's bookings are not checked against each other by room.

1.3 WHEN a conflict is detected between courses in different rooms THEN the system reports a conflict count greater than the real one, which pushes hill climbing, simulated annealing and the genetic algorithm toward worse schedules.

### Expected Behavior (Correct)

2.1 WHEN a test case lists rooms with different names THEN the system SHALL assign each distinct room name a distinct `roomid`.

2.2 WHEN a test case lists the same room name on more than one line THEN the system SHALL assign all of those lines the same `roomid`, so that they are treated as one physical room.

2.3 WHEN two courses are scheduled in different rooms THEN the system SHALL NOT count them as conflicting, and WHEN they are scheduled in the same room (same `roomid`) with overlapping day and time THEN the system SHALL count them as conflicting.

### Unchanged Behavior (Regression Prevention)

3.1 WHEN a test case lists each room name exactly once THEN the system SHALL CONTINUE TO parse room name, start hour, end hour and valid days as before.

3.2 WHEN a course has a fixed room constraint THEN the system SHALL CONTINUE TO restrict it to rooms whose name equals the constraint.

3.3 WHEN a course has no room constraint (`-`) THEN the system SHALL CONTINUE TO consider only rooms whose valid days and hours fit the course.

3.4 WHEN `allroom` is constructed more than once in one process THEN the system SHALL CONTINUE TO start from an empty room list.

3.5 WHEN a test case is uploaded and scheduled through any of the three algorithms THEN the system SHALL CONTINUE TO return a result for valid input files.
