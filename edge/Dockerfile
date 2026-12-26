# CAFFÉA 24/7 Edge Smart Vision Node (Non-Root, Zero Disk Frame Retention)
# Official Project Author: Amine ADDAOU

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OPENCV_FFMPEG_CAPTURE_OPTIONS="rtsp_transport;tcp"

RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libgl1 \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    "httpx>=0.28.0" \
    "numpy>=2.0.0" \
    "opencv-python-headless>=4.10.0" \
    "onnxruntime>=1.20.0"

RUN useradd --create-home --uid 10001 caffea \
    && mkdir -p /app /var/lib/caffea-edge /models /etc/caffea-edge \
    && chown -R caffea:caffea /app /var/lib/caffea-edge /models /etc/caffea-edge

WORKDIR /app
COPY edge/ /app/edge/
RUN chown -R caffea:caffea /app

USER caffea

HEALTHCHECK --interval=60s --timeout=10s --start-period=20s --retries=3 \
    CMD python -c "import sqlite3, pathlib; p = pathlib.Path('/var/lib/caffea-edge'); assert p.exists()"

ENTRYPOINT ["python", "-m", "edge.runner"]
CMD ["--config", "/etc/caffea-edge/config.json"]
