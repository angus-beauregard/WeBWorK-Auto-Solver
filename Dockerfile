FROM python:3.12-slim-bookworm
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app/webwork
COPY requirements.txt .
# Chromium headless shell only (no full Chrome, no Firefox/WebKit): the smallest browser Playwright ships.
RUN pip install -r requirements.txt \
    && playwright install --with-deps --only-shell chromium \
    && apt-get clean && rm -rf /var/lib/apt/lists/* /root/.cache /tmp/*
COPY webwork_bot ./webwork_bot
COPY config.yaml .
RUN chmod -R a+rX /app/webwork /opt/browsers \
    && mkdir -p /app/data /app/logs \
    && chown 1000:1000 /app/data /app/logs
USER 1000:1000
ENV HOME=/tmp BOT_DATA_DIR=/app/data BOT_LOGS_DIR=/app/logs WEBWORK_CREDS_FILE=/run/secrets/webwork_creds
HEALTHCHECK NONE
CMD ["python", "-m", "webwork_bot", "--daemon"]
