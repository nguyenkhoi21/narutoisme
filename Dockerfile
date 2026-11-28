FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    GAME_TCP_PORT=9118 \
    USE_LOCAL_PG=1 \
    RUNTIME_DIR=/app/runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 \
        python3-aiohttp \
        redis-server \
        memcached \
        stunnel4 \
        postgresql \
        postgresql-client \
        curl \
        tar \
        ca-certificates \
        libstdc++6 \
        procps \
        psmisc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

# Create non-root/runtime workspace cleanly
RUN mkdir -p /app/runtime /app/web /var/run/stunnel4

EXPOSE 8080
CMD ["python3", "/app/start.py"]
