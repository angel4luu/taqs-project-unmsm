FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/

# The virtualenv lives outside /app so that the Compose source mount does not hide it.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/opt/venv/bin:$PATH" \
    DJANGO_SETTINGS_MODULE=config.settings.production

WORKDIR /app

# docker-compose.yml passes an empty value to also install the dev group.
ARG UV_SYNC_ARGS="--no-dev"
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen ${UV_SYNC_ARGS} && rm -rf /tmp/uv-cache

COPY . .

# Dummy values: collectstatic needs importable settings but no real secret or database.
RUN DJANGO_SECRET_KEY=collectstatic-only \
    DATABASE_URL=postgres://build:build@localhost:5432/build \
    python manage.py collectstatic --noinput \
    && chmod +x bin/start-web.sh \
    && useradd --create-home --uid 1000 app

# `uv run` must use the environment as built, without modifying it.
ENV UV_NO_SYNC=1

USER app
EXPOSE 8000
CMD ["sh", "bin/start-web.sh"]
