# syntax=docker/dockerfile:1
FROM python:3.11-slim

LABEL maintainer="NGKarthikeya"
LABEL description="Scam Honeypot OpenEnv — AI agent training environment"

# Set working directory
WORKDIR /app

# Install Python dependencies first (layer caching — faster rebuilds)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy all source files
COPY . .

# HF Spaces standard port
EXPOSE 7860

# Health check using Python's built-in urllib (no curl needed in slim image)
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
  CMD python -c \
    "import urllib.request; urllib.request.urlopen('http://localhost:7860/health', timeout=5)" \
  || exit 1

# Environment defaults (can be overridden at runtime)
ENV LOG_LEVEL=INFO
ENV PYTHONUNBUFFERED=1
ENV PORT=7860

# Start the OpenEnv HTTP API (NOT main.py — that is the legacy API)
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-7860} --workers 1"]
