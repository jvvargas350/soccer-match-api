ARG PYTHON_VERSION=3.13
FROM python:${PYTHON_VERSION}-slim

WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check

COPY --chown=65534:65534 app app
COPY --chown=65534:65534 tests tests
COPY --chown=65534:65534 pytest.ini alembic.ini .env.example ./
COPY --chown=65534:65534 migrations migrations
USER 65534:65534
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["sh", "-ec", "python tests/verify_network_isolation.py && python -m pytest -p no:cacheprovider -v"]
