# The app image: web app, RQ worker and read-only API service.
#
# Three stages: "base" holds what the app needs to run, "build" adds the compiler,
# Poetry and the Tailwind binary, and the final image is "base" plus the result.
# How to move the pin to a newer release: docker/README.md, "Base images".
FROM python:3.14.11-alpine3.25@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193 AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Changing this value (CI passes the run id) invalidates the cached package layer so
# every build picks up the latest security updates of this Alpine release.
ARG APT_CACHE_BUST=0

# - xmlsec, libxml2, libxslt: SAML sign-in.
# - pango, harfbuzz-subset, fontconfig: WeasyPrint (PDF export).
# - font-*: the fonts of the standard PDFs, see docker/fontconfig-local.conf.
# - postgresql18-client: same major version as the database server.
RUN echo "packages of build ${APT_CACHE_BUST}" \
    && apk upgrade --no-cache \
    && apk add --no-cache \
        ca-certificates curl postgresql18-client \
        libxml2 libxslt xmlsec \
        pango harfbuzz-subset fontconfig \
        font-wqy-zenhei font-liberation font-ipa font-freefont font-noto-emoji

COPY docker/fontconfig-local.conf /etc/fonts/local.conf
RUN fc-cache -f


FROM base AS build

# lxml is compiled here so that it uses the same libxml2 as xmlsec.
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    POETRY_INSTALLER_NO_BINARY=lxml \
    VIRTUAL_ENV=/opt/venv

RUN apk add --no-cache build-base pkgconf libxml2-dev libxslt-dev xmlsec-dev

COPY docker/build-requirements.txt /tmp/build-requirements.txt
RUN python -m venv /opt/poetry \
    && /opt/poetry/bin/pip install --require-hashes --only-binary :all: -r /tmp/build-requirements.txt \
    && python -m venv --without-pip /opt/venv

WORKDIR /app

COPY pyproject.toml poetry.lock /app/
# The cache mount keeps downloaded packages between builds, outside the image. Its id
# names the base image: wheels that Poetry compiles itself only work on the libc they
# were built with, so a Debian and an Alpine build must never share this cache.
RUN --mount=type=cache,id=pypoetry-python3.14-alpine3.25,target=/root/.cache/pypoetry \
    /opt/poetry/bin/poetry install --only main --no-interaction --no-ansi --no-root

COPY . /app

# Make the stylesheets during the build so the image has the latest styles: app.css for
# the pages and app.pdf.css, the same styles in a form WeasyPrint can lay out.
RUN /opt/venv/bin/python scaffold/tailwind_cli.py -i scaffold/static/css/tailwind.css -o scaffold/static/css/app.css \
    && /opt/venv/bin/python -m scaffold.core.pdf.css scaffold/static/css/app.css scaffold/static/css/app.pdf.css \
    && rm -rf /app/.tailwind

# Strip CRLF if present on the host.
RUN sed 's/\r$//' docker/entrypoint.sh > /entrypoint.sh && chmod 0755 /entrypoint.sh


FROM base

# The final image installs nothing, so it does not need pip.
RUN rm -rf /usr/local/lib/python3.14/site-packages/pip* /usr/local/lib/python3.14/ensurepip /usr/local/bin/pip* \
    && addgroup -g 10001 app \
    && adduser -D -u 10001 -G app -h /home/app app

COPY --from=build /opt/venv /opt/venv
COPY --from=build /entrypoint.sh /entrypoint.sh
COPY --from=build /app /app

# The code belongs to root. The app only writes to these places. The first four are
# usually mounted from the host (docker/README.md, "Folders and the app user"); /logging
# is where env.production.example puts the audit log.
RUN mkdir -p /app/instance /backups /restore /maintenance /logging /app/exports /app/scaffold/exports \
    && touch /app/scaffold/static/maintenance.html \
    && chown -R app:app /app/instance /backups /restore /maintenance /logging /app/exports /app/scaffold/exports /app/scaffold/static/maintenance.html

WORKDIR /app

ENV PATH=/opt/venv/bin:$PATH \
    VIRTUAL_ENV=/opt/venv \
    HOME=/home/app \
    FLASK_APP=scaffold:create_app \
    FLASK_ENV=production

USER app

EXPOSE 8000

CMD ["/entrypoint.sh"]
