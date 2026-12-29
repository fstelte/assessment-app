# How to move the pin to a newer release: docker/README.md, "Base images".
FROM python:3.14.11-alpine3.25@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193

ENV PYTHONUNBUFFERED=1

# Changing this value (CI passes the run id) invalidates the cached package layer so
# every build picks up the latest security updates of this Alpine release.
ARG APT_CACHE_BUST=0

# postgresql18-client: same major version as the database server.
RUN echo "packages of build ${APT_CACHE_BUST}" \
  && apk upgrade --no-cache \
  && apk add --no-cache ca-certificates curl postgresql18-client

WORKDIR /app

# Exact versions with hashes, prebuilt wheels only. pip is not needed afterwards.
COPY docker/backup/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore --require-hashes --only-binary :all: -r /tmp/requirements.txt \
  && rm -rf /tmp/requirements.txt /usr/local/lib/python3.14/site-packages/pip* /usr/local/lib/python3.14/ensurepip /usr/local/bin/pip*

# Copy files from the repository root (build context is set to .. in compose)
COPY docker/backup-db.sh docker/backup/entrypoint.sh docker/s3_upload.py docker/serve-status.py docker/healthcheck.sh docker/encrypt_backup.py /app/
RUN chmod +x /app/backup-db.sh /app/entrypoint.sh /app/healthcheck.sh

EXPOSE 9090

# Healthcheck uses the status file to decide if backup container is healthy
HEALTHCHECK --interval=60s --timeout=5s --start-period=10s --retries=3 CMD ["/app/healthcheck.sh"]

ENTRYPOINT ["/app/entrypoint.sh"]
