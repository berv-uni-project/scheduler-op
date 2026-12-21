# Scheduler OP

Django web app that builds class timetables from an uploaded test-case file using three algorithms: Hill Climbing, Simulated Annealing, Genetic Algorithm.

## Layout
- `scheduler/`: Django project (settings, urls, wsgi).
- `scheduler_op/`: the app.
  - `views.py`, `forms.py`, `models.py` (`Document` upload), `migrations/`.
  - `bacafilez.py`: input file parser. `class_cons.py`: domain classes.
  - `hill_climbing.py`, `simulated_annealing.py`, `genetic_algorithm.py`: algorithms.
  - `contributor.py`: contributor info for the about page.
- `templates/`: HTML templates. `static/`: static assets.
- `docs/`: sample test cases (`Testcase*.txt`) and the original assignment PDFs.

## Commands
- Install: `pip install -r requirements.txt`
- Test: `python manage.py test` (CI sets `SECRET_KEY`; CI runs Python 3.13 and 3.14)
- Run: `python manage.py runserver`
- Production: `startup.sh` runs collectstatic, migrate, then gunicorn on `$PORT`.

## Configuration
- Environment variables: `SECRET_KEY`, `DATABASE_URL`, `DEBUG_MODE` (see README, `.env` for Docker).
- Deploys via Docker (`Dockerfile`, `docker-compose.yml`) and Heroku (`heroku.yml`, `app.json`).

## Conventions
- `.editorconfig`: 2-space indent, LF, UTF-8, final newline. Existing Python code follows it.
- `tests.py` is currently empty; add tests with Django's `TestCase`.
- Dependencies are pinned in `requirements.txt` and updated by Dependabot.
