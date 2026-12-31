# Cross-Dataset AI NIDS: live replay dashboard + API
# The image runs without internet access

FROM python:3.13-slim

ARG APP_VERSION=dev
ARG GIT_SHA=local
ARG IMAGE_REF=local

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src:/app \
    NIDS_ARTIFACTS=/app/artifacts \
    ARROW_DEFAULT_MEMORY_POOL=system \
    APP_VERSION=${APP_VERSION} \
    GIT_SHA=${GIT_SHA} \
    IMAGE_REF=${IMAGE_REF} \
    PORT=7860

LABEL org.opencontainers.image.title="cross-dataset-ai-nids" \
      org.opencontainers.image.description="Live replay demo of an XGBoost NIDS with a two-signal drift gate" \
      org.opencontainers.image.source="https://github.com/connect4deepak/Cross-Dataset-NIDS" \
      org.opencontainers.image.version=${APP_VERSION} \
      org.opencontainers.image.revision=${GIT_SHA}

WORKDIR /app

# a normal user: the service never runs as root
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser

COPY requirements.txt .
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir -r requirements.txt \
 && python -m pip uninstall -y pip \
 && rm -rf /usr/local/lib/python3.13/ensurepip

COPY config.yaml .
COPY src/ src/
COPY app/ app/
COPY artifacts/ artifacts/

USER 10001
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '7860') + '/health', timeout=4)" || exit 1

# Render sets $PORT; locally it is 7860
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1 --no-server-header"]
