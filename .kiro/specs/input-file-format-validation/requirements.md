# Requirements Document

## Introduction

Scheduler OP builds class timetables from a Test Case File. The Django app has been replaced by a FastAPI service (`scheduler_api`) and a no-build JavaScript frontend (`web/`). A client creates a Job from an uploaded file or a Source URL, and a Job Runner processes it in a separate Worker process.

Format checking is still the legacy `Bacafile.checkFormat` in `scheduler_api/core/bacafilez.py`. It checks only the `Ruangan` and `Jadwal` headers and loosely matches each data line with a regex whose `.` matches any character. Content such as a non-numeric credit value, an hour above 23 or a day outside 1-5 can pass that check and crash the parser (`strtojam`, `int(...)`) or an algorithm. The Job then fails with "The scheduler failed unexpectedly" and the user cannot tell which line is wrong. When the check does fail, the Job reports only "The file format is invalid", with no line or reason.

This feature, tracked in GitHub issue #5 ("Check File Format First Before Processing"), adds full validation of the Test Case File before any scheduling runs. It covers the file structure and a specific rule for each line type. When validation fails, the Job ends `failed` and the Job response lists the wrong lines and the reasons, and the Frontend shows them.

Assumptions (adjust during review):
- Validation runs in the Job Runner after the input is available (uploaded bytes or fetched Source URL content) and before the Worker process is spawned. It therefore applies to both input paths.
- The `POST /api/jobs` checks stay as they are. The upload extension and size checks still answer 422 and 413 immediately. Format errors are never returned by `POST /api/jobs`, because a Source URL file does not exist at that time.
- The Job response gains two optional fields, so existing clients keep working.
- The file format in `docs/Testcase*.txt` is unchanged.
- Working hours are 07.00-18.00 and days are 1-5, matching the existing timetable view (`FIRST_HOUR` 7, `LAST_HOUR` 17, days 1-5).

## Glossary

- **API**: The FastAPI service in the `scheduler_api` package.
- **Job**: A unit of work created by `POST /api/jobs` that has a Job Status.
- **Job Status**: One of `pending`, `running`, `succeeded` or `failed`.
- **Job Runner**: The component that obtains a Job's input, runs the Worker and records the outcome.
- **Worker**: The child process that parses the Test Case File and runs a scheduling algorithm.
- **Frontend**: The JavaScript single-page application in `web/`.
- **Test_Case_File**: The `.txt` file that holds the rooms and courses, uploaded or fetched from a Source URL.
- **File_Validator**: The component that checks a Test_Case_File against the format rules.
- **Parser**: The `Bacafile`, `allroom` and `allcourse` code in `scheduler_api/core` that reads a Test_Case_File into room and course objects.
- **Room_Header**: The line `Ruangan` (case-insensitive) that opens the room section.
- **Schedule_Header**: The line `Jadwal` (case-insensitive) that opens the course section.
- **Room_Line**: A line of the form `ROOM_ID;START;END;DAYS`.
- **Course_Line**: A line of the form `COURSE_ID;ROOM_CONSTRAINT;START;END;CREDITS;DAYS`.
- **Time_Value**: A time written as `HH.MM`, where HH is 00-23 and MM is 00-59.
- **Day_List**: A comma-separated list of day numbers from 1 to 5 without duplicates.
- **Room_Constraint**: Either `-` (any room) or the ID of a room declared in the room section.
- **Credits**: The integer number of class hours (SKS) of a course.
- **Validation_Error**: A record holding a one-based line number and a human-readable reason for one rule violation.
- **Validation_Report**: The ordered list of all Validation_Errors found in one Test_Case_File.
- **Job_View**: The JSON object returned by `GET /api/jobs/{job_id}`.

## Requirements

### Requirement 1: Validate before processing

**User Story:** As a user, I want my file checked before scheduling starts, so that bad input never reaches the algorithms.

#### Acceptance Criteria

1. WHEN a Job Runner has the input of a Job, THE File_Validator SHALL validate the Test_Case_File before the Job Runner spawns the Worker.
2. WHERE a Job was created from a Source URL, THE Job Runner SHALL validate the fetched content in the same way as an uploaded file.
3. IF the File_Validator reports at least one Validation_Error, THEN THE Job Runner SHALL end the Job with Job Status `failed` without spawning the Worker.
4. WHEN the File_Validator reports no Validation_Error, THE Job Runner SHALL continue to the Worker and the selected algorithm.
5. WHILE the File_Validator validates a Test_Case_File, THE API SHALL keep answering other requests.

### Requirement 2: Overall file structure

**User Story:** As a user, I want the section layout of my file verified, so that I know the file has the required parts in order.

#### Acceptance Criteria

1. THE File_Validator SHALL require the first non-empty line of the Test_Case_File to be the Room_Header.
2. THE File_Validator SHALL require the Schedule_Header to appear exactly once, after the Room_Header.
3. THE File_Validator SHALL require at least one Room_Line between the Room_Header and the Schedule_Header.
4. THE File_Validator SHALL require at least one Course_Line after the Schedule_Header.
5. THE File_Validator SHALL accept blank lines between sections and at the end of the Test_Case_File.
6. THE File_Validator SHALL accept `\n` and `\r\n` line endings.
7. THE File_Validator SHALL match the Room_Header and Schedule_Header without regard to letter case.
8. IF the Test_Case_File is empty or contains only blank lines, THEN THE File_Validator SHALL report a Validation_Error stating that the file is empty.
9. IF a Room_Line appears after the Schedule_Header, THEN THE File_Validator SHALL report a Validation_Error for that line.

### Requirement 3: Room line format

**User Story:** As a user, I want each room line checked field by field, so that I can find the exact field I got wrong.

#### Acceptance Criteria

1. THE File_Validator SHALL require each Room_Line to have exactly four fields separated by `;`.
2. THE File_Validator SHALL require the room ID field to be non-empty and to contain no whitespace.
3. THE File_Validator SHALL require the start and end fields to be Time_Values.
4. THE File_Validator SHALL require the start time to be earlier than the end time.
5. THE File_Validator SHALL require the day field to be a Day_List.
6. IF a Room_Line has a field count other than four, THEN THE File_Validator SHALL report a Validation_Error naming the expected and the actual field count.
7. IF a Room_Line violates a field rule, THEN THE File_Validator SHALL report a Validation_Error naming the field and the line number.

### Requirement 4: Course line format

**User Story:** As a user, I want each course line checked field by field, so that invalid courses are caught before they crash the parser.

#### Acceptance Criteria

1. THE File_Validator SHALL require each Course_Line to have exactly six fields separated by `;`.
2. THE File_Validator SHALL require the course ID field to be non-empty and to contain no whitespace.
3. THE File_Validator SHALL require the room constraint field to be a Room_Constraint.
4. THE File_Validator SHALL require the start and end fields to be Time_Values.
5. THE File_Validator SHALL require the start time to be earlier than the end time.
6. THE File_Validator SHALL require the Credits field to be a positive integer.
7. THE File_Validator SHALL require the day field to be a Day_List.
8. IF a Course_Line has a field count other than six, THEN THE File_Validator SHALL report a Validation_Error naming the expected and the actual field count.
9. IF a Course_Line violates a field rule, THEN THE File_Validator SHALL report a Validation_Error naming the field and the line number.
10. IF a Room_Constraint names a room that is not declared in the room section, THEN THE File_Validator SHALL report a Validation_Error for that line.

### Requirement 5: Value ranges and consistency

**User Story:** As a user, I want impossible values rejected, so that the timetable reflects realistic input.

#### Acceptance Criteria

1. THE File_Validator SHALL reject a Time_Value whose hour is above 23 or whose minute is above 59.
2. THE File_Validator SHALL reject a Day_List that contains a value outside 1 to 5.
3. THE File_Validator SHALL reject a Day_List that contains the same day more than once.
4. THE File_Validator SHALL reject a Time_Value that uses a separator other than `.`.
5. THE File_Validator SHALL treat the `.` in a Time_Value as a literal character, not as a wildcard.
6. THE File_Validator SHALL accept a Course_Line whose Credits exceed the hours between its start and end times, because `docs/Testcase2.txt` contains such courses and the algorithms report them as unscheduled.
7. THE File_Validator SHALL accept repeated course IDs on different Course_Lines.
8. WHERE the same room ID appears on more than one Room_Line, THE File_Validator SHALL accept the repeated ID, because the Parser maps equal names to one room ID.

### Requirement 6: Error reporting

**User Story:** As a user, I want to see everything that is wrong in one go, so that I can fix my file in a single pass.

#### Acceptance Criteria

1. THE File_Validator SHALL collect all Validation_Errors in the Test_Case_File into one Validation_Report instead of stopping at the first error.
2. THE File_Validator SHALL order the Validation_Report by line number.
3. THE File_Validator SHALL include the one-based line number and a reason in every Validation_Error.
4. IF the File_Validator reports at least one Validation_Error, THEN THE Job SHALL end with the error message "The file format is invalid".
5. IF the File_Validator reports at least one Validation_Error, THEN THE Job_View SHALL contain a `validation_errors` list with the line number and reason of each reported Validation_Error, in Validation_Report order.
6. IF the Validation_Report contains more than 50 Validation_Errors, THEN THE Job_View SHALL list the first 50 in `validation_errors`.
7. IF the File_Validator reports at least one Validation_Error, THEN THE Job_View SHALL contain a `validation_error_total` field holding the total number of Validation_Errors.
8. WHEN a Job ends with Job Status `succeeded`, or ends `failed` for a reason other than format validation, THE Job_View SHALL contain `null` for `validation_errors` and for `validation_error_total`.
9. THE Job Runner SHALL persist `validation_errors` and `validation_error_total` with the Job, so that they survive a server restart.
10. WHEN the Frontend shows a Job with Job Status `failed` and a non-empty `validation_errors` list, THE Frontend SHALL display each line number with its reason.
11. IF `validation_error_total` is greater than the number of listed errors, THEN THE Frontend SHALL state how many further errors are not shown.
12. THE Frontend SHALL insert validation messages into the page as text and not as HTML.

### Requirement 7: Robustness of the validator

**User Story:** As a maintainer, I want the validator to handle hostile or odd files safely, so that the check itself never crashes a Job.

#### Acceptance Criteria

1. IF the Test_Case_File is not valid UTF-8, THEN THE File_Validator SHALL report a Validation_Error stating the encoding problem instead of raising an exception.
2. THE File_Validator SHALL NOT modify the Test_Case_File.
3. IF the Test_Case_File cannot be read, THEN THE Job Runner SHALL end the Job with Job Status `failed` and the error message "The scheduler failed unexpectedly".
4. IF the File_Validator raises an unexpected exception, THEN THE Job Runner SHALL end the Job with Job Status `failed`, the error message "The scheduler failed unexpectedly" and no stack trace in the Job_View.

### Requirement 8: Backward compatibility

**User Story:** As an existing user, I want my valid files to keep working, so that the new check does not break my data.

#### Acceptance Criteria

1. WHEN the Test_Case_File is any of `docs/Testcase.txt`, `docs/Testcase1.txt`, `docs/Testcase2.txt` or `docs/Testcase3.txt`, THE File_Validator SHALL report no Validation_Error.
2. WHEN the File_Validator reports no Validation_Error, THE Parser SHALL produce the same rooms and courses as before this feature.
3. THE Job Runner SHALL keep the existing error messages for a file with no rooms and for a file with no courses.
4. THE API SHALL keep the existing fields of the Job_View and the existing routes unchanged.
5. THE Parser SHALL keep `Bacafile.checkFormat` returning a boolean, with the same result as the File_Validator reporting no Validation_Error, except that it ignores the "no room lines" and "no course lines" errors, so the Worker keeps its older messages (Req 8.3).
