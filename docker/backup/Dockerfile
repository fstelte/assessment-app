
FROM python:3.14-slim-trixie

ENV PYTHONUNBUFFERED=1

# Use HTTPS for the Debian sources: some networks block port 80 for containers.
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|' /etc/apt/sources.list.d/debian.sources

# Changing this value (CI passes the run id) invalidates the cached apt layer so
# every build picks up the latest Debian security updates.
ARG APT_CACHE_BUST=0

RUN apt-get update \
  && apt-get upgrade -y --no-install-recommends \
  && apt-get install -y --no-install-recommends ca-certificates curl gnupg lsb-release wget build-essential libffi-dev pkg-config \
  && wget --quiet -O - https://www.postgresql.org/media/keys/ACCC4CF8.asc | gpg --dearmor -o /usr/share/keyrings/postgresql.gpg \
  && echo "deb [signed-by=/usr/share/keyrings/postgresql.gpg] https://apt.postgresql.org/pub/repos/apt $(lsb_release -cs)-pgdg main" > /etc/apt/sources.list.d/pgdg.list \
  && apt-get update \
  && apt-get install -y --no-install-recommends postgresql-client-18 \
  && apt-get purge -y libncursesw6 \
  && apt-get autoremove -y \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy files from the repository root (build context is set to .. in compose)
COPY docker/backup-db.sh /app/backup-db.sh
COPY docker/backup/entrypoint.sh /app/entrypoint.sh
COPY docker/s3_upload.py /app/s3_upload.py
COPY docker/serve-status.py /app/serve-status.py
COPY docker/healthcheck.sh /app/healthcheck.sh
COPY docker/encrypt_backup.py /app/encrypt_backup.py

RUN pip install --no-cache-dir boto3 cryptography || true
RUN apt-get purge -y build-essential libffi-dev pkg-config \
  && apt-get autoremove -y \
  && rm -rf /var/lib/apt/lists/*
RUN chmod +x /app/backup-db.sh /app/entrypoint.sh /app/healthcheck.sh

EXPOSE 9090

# Healthcheck uses the status file to decide if backup container is healthy
HEALTHCHECK --interval=60s --timeout=5s --start-period=10s --retries=3 CMD ["/app/healthcheck.sh"]

ENTRYPOINT ["/app/entrypoint.sh"]
