FROM python:3.12-slim-bookworm
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app/webwork
COPY requirements.txt .
# Chromium headless shell only, with just its runtime libraries. `playwright --with-deps`
# would also pull Xvfb, Mesa/LLVM and large font sets that a headless shell never uses.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libatomic1 libasound2 libatk-bridge2.0-0 libatk1.0-0 libatspi2.0-0 libcairo2 libcups2 \
        libdbus-1-3 libdrm2 libgbm1 libglib2.0-0 libnspr4 libnss3 libpango-1.0-0 libx11-6 libxcb1 \
        libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 libxrandr2 fonts-liberation \
    && pip install -r requirements.txt \
    && playwright install --only-shell chromium \
    && apt-get clean && rm -rf /var/lib/apt/lists/* /root/.cache /tmp/*
COPY webwork_bot ./webwork_bot
COPY config.yaml .
COPY fixtures ./fixtures
RUN mkdir -p /app/data /app/logs \
    && chown 1000:1000 /app/data /app/logs
USER 1000:1000
ENV HOME=/tmp BOT_DATA_DIR=/app/data BOT_LOGS_DIR=/app/logs WEBWORK_CREDS_FILE=/run/secrets/webwork_creds
HEALTHCHECK NONE
CMD ["python", "-m", "webwork_bot", "--daemon"]
