FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 \
  PYTHONDONTWRITEBYTECODE=1 \
  PORT=8000 \
  JOB_DIR=/data/jobs
WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY scheduler_api ./scheduler_api
COPY web ./web
COPY startup.sh ./startup.sh
RUN chmod +x startup.sh \
  && useradd --create-home --uid 1000 app \
  && mkdir -p "$JOB_DIR" \
  && chown -R app:app "$JOB_DIR"
USER app
EXPOSE 8000
ENTRYPOINT [ "./startup.sh" ]
