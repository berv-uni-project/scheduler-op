# Scheduler OP

[![Codacy Badge](https://api.codacy.com/project/badge/Grade/384d23564c1d46e9b6d55999e0c91608)](https://app.codacy.com/app/berviantoleo/scheduler-op?utm_source=github.com&utm_medium=referral&utm_content=berv-uni-project/scheduler-op&utm_campaign=Badge_Grade_Settings)
[![FOSSA Status](https://app.fossa.io/api/projects/git%2Bgithub.com%2Fberv-uni-project%2Fscheduler-op.svg?type=shield)](https://app.fossa.io/projects/git%2Bgithub.com%2Fberv-uni-project%2Fscheduler-op?ref=badge_shield)

Scheduler OP builds class timetables from a test case file with three algorithms:

1. Hill Climbing
2. Simulated Annealing
3. Genetic Algorithm

It is a FastAPI JSON API plus a static JavaScript frontend. Scheduling runs as a background job and the page polls for the result without reloading.

## Build Status

| Docker | CI |
|:------:|:--:|
| ![Docker](https://github.com/berv-uni-project/scheduler-op/workflows/Docker/badge.svg) | ![CI](https://github.com/berv-uni-project/scheduler-op/workflows/CI/badge.svg) |

## Program Demo

Link : https://scheduler-op.herokuapp.com/

If you have an issue, please open one. :)

## Usage

1. Open the app and paste the `http` or `https` URL of a test case file (see `docs/Testcase*.txt` for the format). The file must be at most 1 MiB and the download must finish within 10 seconds. URLs that resolve to private or loopback addresses are refused.
2. If you have no URL, upload a `.txt` file instead (max 1 MiB).
3. Choose an algorithm and submit. The page shows the job status and then the timetable, the conflict count and any invalid courses.
4. The address bar holds a shareable link (`#/jobs/<id>`). Jobs and files are deleted after the retention period.

## Development

Requires Python 3.13 or newer and Node.js (for the frontend tests).

```bash
pip install -r requirements.txt
uvicorn scheduler_api.main:app --reload   # http://localhost:8000
pytest                                    # API tests
cd web && npm install && npm test         # frontend tests
```

## Configuration

All settings are environment variables. Invalid values fall back to the default.

| Variable | Default | Description |
|---|---|---|
| `PORT` | `8000` | Listening port. |
| `JOB_DIR` | `<system temp dir>/scheduler-op-jobs` | Directory for job files (no database). |
| `RETENTION_HOURS` | `24` | Hours before a job and its file are deleted. |
| `MAX_CONCURRENT_JOBS` | `2` | Jobs running at the same time. |
| `MAX_UNFINISHED_JOBS` | `20` | Pending plus running jobs allowed before new jobs get HTTP 429. |
| `CORS_ORIGINS` | empty | Comma-separated allowed origins. Empty means same-origin only. |

Run a single Uvicorn worker, because the job limits are enforced in-process.

## API

Access is anonymous. The generated schema is at `/openapi.json` and the interactive docs at `/docs`.

| Method and path | Description |
|---|---|
| `GET /api/health` | Returns 200 `{"status":"ok"}` when ready. |
| `POST /api/jobs` | Form fields: `url` or `file` (exactly one), and `algorithm` (`hill_climbing` (default), `simulated_annealing`, `genetic_algorithm`). Returns 202 `{"id": "<uuid>"}`. Errors: 413 (upload too large), 422 (invalid input), 429 (too many unfinished jobs). |
| `GET /api/jobs/{job_id}` | Returns `id`, `status` (`pending`, `running`, `succeeded`, `failed`), `algorithm`, `created_at`, and `result` or `error`. 404 if unknown or expired. |

```bash
curl -F url=https://example.com/Testcase.txt -F algorithm=genetic_algorithm http://localhost:8000/api/jobs
curl http://localhost:8000/api/jobs/<id>
```

## Deploy

### Docker

```bash
docker compose up -d --build
```

Set any variable from the table above in your shell or in a `.env` file next to `docker-compose.yml`. Job files are kept in the `jobs` volume mounted at `/data/jobs`.

To run the image directly:

```bash
docker build -t scheduler-op .
docker run -p 8000:8000 -e PORT=8000 scheduler-op
```

Heroku builds the same image through `heroku.yml` and reads `PORT`.

## Dependency

Python packages are pinned in [requirements.txt](./requirements.txt). The main ones are FastAPI, Uvicorn, httpx and python-multipart. Frontend test tooling is in `web/package.json`.

## Developer

1. Amir - 13514017 - [Profile](https://github.com/greenword000)

2. Jeremia Jason Lasiman - 13514021 - [Profile](https://github.com/JeremiaJ)

3. Bervianto Leo Pratama - 13514047 - [Profile](https://github.com/berviantoleo)

4. Richard Welianto - 13514051 - [Profile](https://github.com/RichardWellianto)

5. M. Az-zahid Adhitya Silparensi - 13514095 - [Profile](https://github.com/Azzahid)

## LICENSE

MIT

```markdown
MIT License

Copyright (c) 2017 Bervianto Leo Pratama

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```


[![FOSSA Status](https://app.fossa.io/api/projects/git%2Bgithub.com%2Fberv-uni-project%2Fscheduler-op.svg?type=large)](https://app.fossa.io/projects/git%2Bgithub.com%2Fberv-uni-project%2Fscheduler-op?ref=badge_large)
