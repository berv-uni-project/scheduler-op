#!/bin/sh
# Single worker: the Job Runner's concurrency cap is per process.
exec uvicorn scheduler_api.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
