# Requirements Document

## Introduction

This feature replaces the server-rendered Django application with a FastAPI JSON API and a lightweight reactive frontend (GitHub issue #10). Users no longer wait for a file upload before scheduling. They provide a URL to a Test Case File, or, when they have no URL, upload the file without a full page reload. The Scheduling Algorithms run as Background Jobs, and the frontend polls for status and renders the result without navigating between pages.

Login is out of scope and deferred. The system keeps the current anonymous access model. The existing algorithms (Hill Climbing, Simulated Annealing, Genetic Algorithm), the Test Case File parser, and the domain classes are reused unchanged in behavior.

## Glossary

- **API**: The FastAPI HTTP service that exposes JSON endpoints under the `/api` prefix.
- **Frontend**: The static HTML, CSS, and JavaScript client served by the API that calls the API without full page reloads.
- **Test Case File**: A `.txt` file in the format documented in `docs/Testcase*.txt`, describing rooms and courses.
- **Source URL**: An `http` or `https` URL from which the API downloads a Test Case File.
- **Upload**: A Test Case File sent directly to the API as multipart form data.
- **Input Fetcher**: The API component that obtains a Test Case File from a Source URL or an Upload.
- **Scheduling Algorithm**: One of `hill_climbing`, `simulated_annealing`, or `genetic_algorithm`.
- **Job**: A Background Job record that represents one scheduling run for one Test Case File and one Scheduling Algorithm.
- **Job Runner**: The API component that executes Jobs outside the request/response cycle.
- **Job Status**: One of `pending`, `running`, `succeeded`, or `failed`.
- **Schedule Result**: The timetable, the total conflict count, the room list, and the list of invalid courses produced by a succeeded Job.
- **Transient Storage**: Temporary file storage with a bounded retention time, with no database.
- **Retention Period**: The time after which Transient Storage deletes a Test Case File and its Job. The default is 24 hours.
- **Legacy App**: The existing Django project in `scheduler/` and `scheduler_op/`.

## Requirements

### Requirement 1: Create a Job from a Source URL

**User Story:** As a user, I want to give the system a URL of my Test Case File, so that I do not have to upload the file and wait.

#### Acceptance Criteria

1. WHEN a client sends `POST /api/jobs` with a Source URL and a Scheduling Algorithm, THE API SHALL create a Job with Job Status `pending` and respond with HTTP 202 and the Job identifier.
2. WHEN a client sends `POST /api/jobs` with a Source URL, THE API SHALL return the response without waiting for the download or the scheduling run to complete.
3. IF a Source URL uses a scheme other than `http` or `https`, THEN THE API SHALL reject the request with HTTP 422 and an error message that names the Source URL as invalid.
4. IF a Source URL resolves to a loopback, private, link-local, or otherwise non-public IP address, THEN THE Input Fetcher SHALL refuse to connect and THE Job SHALL end with Job Status `failed` and an error message stating the URL is not allowed.
5. IF a redirect from a Source URL leads to a non-public IP address or a non-`http`/`https` scheme, THEN THE Input Fetcher SHALL stop following redirects and THE Job SHALL end with Job Status `failed`.
6. IF the download from a Source URL exceeds 10 seconds or the response body exceeds 1 MiB, THEN THE Input Fetcher SHALL abort the download and THE Job SHALL end with Job Status `failed` and an error message naming the exceeded limit.
7. IF the Source URL responds with a non-2xx HTTP status, THEN THE Job SHALL end with Job Status `failed` and an error message that includes the HTTP status code.

### Requirement 2: Create a Job from an Upload

**User Story:** As a user without a URL, I want to upload my Test Case File without the page reloading, so that I can still use the tool.

#### Acceptance Criteria

1. WHEN a client sends `POST /api/jobs` as multipart form data with a Test Case File and a Scheduling Algorithm, THE API SHALL create a Job with Job Status `pending` and respond with HTTP 202 and the Job identifier.
2. IF a request contains both a Source URL and an Upload, THEN THE API SHALL reject the request with HTTP 422 and an error message stating that only one input source is allowed.
3. IF a request contains neither a Source URL nor an Upload, THEN THE API SHALL reject the request with HTTP 422 and an error message stating that an input source is required.
4. IF an Upload does not have the `.txt` extension, THEN THE API SHALL reject the request with HTTP 422 and an error message naming the allowed extension.
5. IF an Upload exceeds 1 MiB, THEN THE API SHALL reject the request with HTTP 413.
6. THE API SHALL store each Upload in Transient Storage under a server-generated name, ignoring the client-supplied filename for path construction.

### Requirement 3: Scheduling algorithm selection

**User Story:** As a user, I want to pick the scheduling algorithm, so that I can compare results.

#### Acceptance Criteria

1. THE API SHALL accept `hill_climbing`, `simulated_annealing`, and `genetic_algorithm` as the values of the algorithm field.
2. WHERE the algorithm field is omitted, THE API SHALL use `hill_climbing`.
3. IF the algorithm field has any other value, THEN THE API SHALL reject the request with HTTP 422 and an error message listing the allowed values.
4. WHEN a Job runs, THE Job Runner SHALL execute exactly the Scheduling Algorithm named in the Job, using the Test Case File content of that Job.

### Requirement 4: Background execution and status

**User Story:** As a user, I want the scheduling to run in the background and show its progress, so that the interface stays responsive.

#### Acceptance Criteria

1. WHEN a Job is created, THE Job Runner SHALL start the Job without blocking other API requests.
2. WHEN a client sends `GET /api/jobs/{job_id}`, THE API SHALL respond with the Job identifier, the Job Status, the Scheduling Algorithm, and the creation time.
3. WHILE a Job has Job Status `succeeded`, THE API SHALL include the Schedule Result in the response to `GET /api/jobs/{job_id}`.
4. WHILE a Job has Job Status `failed`, THE API SHALL include a human-readable error message in the response to `GET /api/jobs/{job_id}`.
5. THE Job Runner SHALL move each Job through Job Status values only in the order `pending`, `running`, then `succeeded` or `failed`.
6. IF a Scheduling Algorithm raises an unexpected exception, THEN THE Job Runner SHALL set the Job Status to `failed` and record a generic error message without exposing a stack trace to the client.
7. IF a Job runs longer than 120 seconds, THEN THE Job Runner SHALL stop waiting for the Job and set its Job Status to `failed` with an error message stating the time limit was exceeded.
8. IF a client requests a Job identifier that does not exist or has passed its Retention Period, THEN THE API SHALL respond with HTTP 404.
9. IF a Job identifier in a request path is not a valid UUID, THEN THE API SHALL respond with HTTP 422.

### Requirement 5: Test Case File validation

**User Story:** As a user, I want clear feedback when my file is malformed, so that I can fix it.

#### Acceptance Criteria

1. WHEN a Job obtains a Test Case File, THE Job Runner SHALL validate the file format with the existing parser before running the Scheduling Algorithm.
2. IF the Test Case File fails format validation, THEN THE Job SHALL end with Job Status `failed` and an error message stating the file format is invalid.
3. IF the Test Case File contains no rooms or no courses, THEN THE Job SHALL end with Job Status `failed` and an error message stating which of the two is missing.
4. THE Job Runner SHALL parse each Job's Test Case File into state local to that Job so that concurrent Jobs do not share parser state, including the invalid-course list.

### Requirement 6: Schedule Result content

**User Story:** As a user, I want a structured timetable, so that the Frontend can render it.

#### Acceptance Criteria

1. WHEN a Job succeeds, THE Schedule Result SHALL contain the assigned course entries, each with course identifier, room, day (1 to 5), and start and end hour.
2. WHEN a Job succeeds, THE Schedule Result SHALL contain the total conflict count computed for the final timetable.
3. WHEN a Job succeeds, THE Schedule Result SHALL contain the list of rooms from the Test Case File.
4. WHEN a Job succeeds, THE Schedule Result SHALL contain the list of invalid courses detected while parsing.
5. THE API SHALL serialize the Schedule Result as JSON with a documented schema published at `/openapi.json`.

### Requirement 7: Reactive Frontend

**User Story:** As a user, I want a UI that updates in place, so that I never wait on full page loads.

#### Acceptance Criteria

1. THE Frontend SHALL provide Home, Upload, Result, and About views reachable without a full page reload after the initial load.
2. THE Frontend SHALL present a Source URL field as the primary input and an Upload control as the alternative.
3. WHEN a user submits the form, THE Frontend SHALL send the request without reloading the page and show the Job Status.
4. WHILE a Job has Job Status `pending` or `running`, THE Frontend SHALL poll `GET /api/jobs/{job_id}` at an interval of 1 to 3 seconds.
5. WHEN a Job reaches Job Status `succeeded`, THE Frontend SHALL stop polling and render the timetable, the conflict count, and the invalid courses.
6. WHEN a Job reaches Job Status `failed`, THE Frontend SHALL stop polling and display the error message from the API.
7. IF the API cannot be reached, THEN THE Frontend SHALL display a connection error and allow the user to retry.
8. WHEN a Job is created, THE Frontend SHALL update the browser URL to a shareable link containing the Job identifier, and WHEN that link is opened, THE Frontend SHALL load and display that Job.
9. THE Frontend SHALL escape all API-provided text before inserting it into the page.
10. THE Frontend SHALL display the About view with the contributor information currently shown by the Legacy App.

### Requirement 8: Transient storage and retention

**User Story:** As an operator, I want uploaded data removed automatically, so that no database or manual cleanup is needed and anonymous data is not kept.

#### Acceptance Criteria

1. THE API SHALL keep Test Case Files and Jobs in Transient Storage without a database.
2. WHEN a Job passes the Retention Period, THE API SHALL delete the Job and its Test Case File.
3. WHEN the API starts, THE API SHALL delete any Transient Storage entries that are older than the Retention Period.
4. WHERE the environment variable `RETENTION_HOURS` is set to a positive integer, THE API SHALL use that value as the Retention Period.

### Requirement 9: Anonymous access and deferred login

**User Story:** As a user, I want to use the tool without an account, so that nothing blocks me.

#### Acceptance Criteria

1. THE API SHALL accept all requests without authentication.
2. THE API SHALL NOT expose login, registration, or session endpoints in this release.
3. THE API SHALL return a Job only to a client that provides its Job identifier, and THE API SHALL NOT provide an endpoint that lists Jobs.

### Requirement 10: Abuse protection

**User Story:** As an operator, I want limits on anonymous usage, so that the service is not overloaded.

#### Acceptance Criteria

1. THE Job Runner SHALL limit the number of Jobs running at the same time to a configured maximum, defaulting to 2.
2. IF the number of unfinished Jobs reaches a configured limit, defaulting to 20, THEN THE API SHALL reject new Job creation requests with HTTP 429.
3. IF an HTTP origin is not in the configured CORS allow-list, THEN THE API SHALL omit CORS headers from the response.

### Requirement 11: Configuration and deployment

**User Story:** As an operator, I want the new service to deploy through the existing pipelines, so that release remains simple.

#### Acceptance Criteria

1. THE API SHALL read its settings from environment variables, including `PORT`, `RETENTION_HOURS`, `MAX_CONCURRENT_JOBS`, and `CORS_ORIGINS`.
2. THE Docker image SHALL start the API with an ASGI server listening on `$PORT`.
3. WHEN the repository CI runs, THE CI SHALL execute the new test suite on Python 3.13 and 3.14.
4. THE API SHALL serve the Frontend static files from the same origin as the API.
5. THE API SHALL expose `GET /api/health` that returns HTTP 200 when the service is ready.

### Requirement 12: Legacy app removal

**User Story:** As a maintainer, I want the Django code removed once the new service works, so that only one stack remains.

#### Acceptance Criteria

1. WHEN the new API passes its test suite against the sample files `docs/Testcase.txt` through `docs/Testcase3.txt`, THE repository SHALL remove the Legacy App, Django settings, Django migrations, and Django dependencies from `requirements.txt`.
2. THE repository SHALL retain the algorithm modules, the parser module, and the domain class module, relocated into the new package with unchanged behavior.
3. THE repository SHALL update the README, Dockerfile, `docker-compose.yml`, `heroku.yml`, `app.json`, and `startup.sh` to run the new service.
