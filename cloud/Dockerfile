FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 git ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements-history.txt .
RUN pip install --no-cache-dir -r requirements-history.txt "google-cloud-storage>=3,<4" requests
COPY wn3pg/ wn3pg/
RUN mkdir -p data/wn3 && chown -R 65532:65532 data && python -m wn3pg.pilot --help
USER 65532:65532
CMD ["python","-m","wn3pg.pilot","--fetch"]
