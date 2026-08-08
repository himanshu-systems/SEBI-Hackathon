# IPO Setu — backend (FastAPI + document generators + validation + AI)
# Build context is the REPO ROOT (see docker-compose.yml) because the backend reads
# the shared schema at <root>/schemas/issuer-data-model.schema.json.
FROM python:3.12-slim

WORKDIR /app

# Install Python dependencies first (better layer caching)
COPY ipo-setu/backend/requirements.txt ./ipo-setu/backend/requirements.txt
RUN pip install --no-cache-dir -r ipo-setu/backend/requirements.txt

# App code + the shared data-model schema (resolved relative to the repo root)
COPY schemas ./schemas
COPY ipo-setu/backend ./ipo-setu/backend

WORKDIR /app/ipo-setu/backend
EXPOSE 8000

# Shell form so $PORT (injected by Cloud Run / Railway) is expanded. Falls back to 8000 for local use.
CMD python -m uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000}
