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
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY docker/restore/entrypoint.sh /app/entrypoint.sh
COPY docker/restore/restore_db.py /app/restore_db.py

RUN pip install --no-cache-dir docker cryptography \
  && chmod +x /app/entrypoint.sh \
  && apt-get purge -y build-essential libffi-dev pkg-config \
  && apt-get autoremove -y

ENTRYPOINT ["/app/entrypoint.sh"]
