FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py pyproject.toml ./
COPY kb ./kb

# One ingest pass, then exit 0. Set DOCS_DIR/STATE_PATH/REPORTS_DIR (or mount the repo at /app)
# to keep the scraped docs, delta state and run report outside the container.
# ENTRYPOINT (not CMD) so flags pass through: docker run --rm -e GEMINI_API_KEY=... paper-index --dry-run
ENTRYPOINT ["python", "main.py"]
