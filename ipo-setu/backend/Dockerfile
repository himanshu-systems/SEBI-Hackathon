# IPO Setu backend: the API, the documents, the checks, the search and the answers.
# Build from the REPOSITORY ROOT, because the shared data model lives in schemas/:
#   docker build -f ipo-setu/backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

# Scans and photographs, in English and ten Indian languages
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-hin tesseract-ocr-guj tesseract-ocr-mar \
      tesseract-ocr-ben tesseract-ocr-tam tesseract-ocr-tel tesseract-ocr-kan tesseract-ocr-mal tesseract-ocr-pan tesseract-ocr-ori \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app/ipo-setu/backend
COPY ipo-setu/backend/requirements.txt ipo-setu/backend/constraints.txt ./
RUN pip install -r requirements.txt -c constraints.txt

# The model for searching by meaning (118 MB, a pinned revision, refused unless its checksum matches).
# Without internet the build goes on: the server fetches it later, and searches by words until then.
COPY ipo-setu/backend/ipo_setu/__init__.py ipo-setu/backend/ipo_setu/machine.py ./ipo_setu/
COPY ipo-setu/backend/ipo_setu/knowledge/__init__.py ipo-setu/backend/ipo_setu/knowledge/embedder.py ./ipo_setu/knowledge/
RUN python -m ipo_setu.knowledge.embedder || echo "The model was not fetched. The server will try again."

COPY schemas /app/schemas
COPY ipo-setu/backend ./

# Uploaded files are not trusted, so nothing here runs as root. What must outlive the container (uploads,
# reviews, approvals) is in data/library: mount a volume there, or anywhere with LIBRARY_DIR.
RUN useradd --system --home-dir /app ipo && mkdir -p data/library && chown -R ipo data/library data/models
USER ipo

EXPOSE 8000
# One process on purpose: reading files, uploads and approvals are coordinated inside it.
# $PORT is set by Railway, Cloud Run and others.
CMD ["sh", "-c", "exec python -m uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000}"]
