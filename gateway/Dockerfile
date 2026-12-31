FROM python:3.12-slim

WORKDIR /app

# The Orchestrator's way into the marketing agent is deliberately tiny: it installs only what it
# needs and copies in only its own package, so the image holds no database, Zoho, Google or model
# code. Build it from this folder: `docker build -t marketing-gateway gateway`.
RUN pip install --no-cache-dir "mcp>=1.9,<2" "pyjwt[crypto]>=2.8" "httpx>=0.28" "uvicorn>=0.32"

COPY marketing_gateway/ marketing_gateway/
ENV PYTHONPATH=/app

# Runs as a non-root user, so a dependency flaw (or a bug in our own code) does not get root inside
# the container for free. This one is reachable from the internet through Cloudflare.
RUN useradd --create-home --shell /usr/sbin/nologin appuser
USER appuser

EXPOSE 8090
CMD ["uvicorn", "marketing_gateway.app:create_app_from_env", "--factory", "--host", "0.0.0.0", "--port", "8090"]
