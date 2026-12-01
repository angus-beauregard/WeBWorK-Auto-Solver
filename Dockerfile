FROM mcr.microsoft.com/playwright/python:v1.65.0-noble
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY webwork_bot ./webwork_bot
COPY config.yaml .
RUN useradd -m bot && mkdir -p /app/data /app/logs && chown -R bot /app
USER bot
ENV BOT_DATA_DIR=/app/data BOT_LOGS_DIR=/app/logs WEBWORK_CREDS_FILE=/run/secrets/webwork_creds
CMD ["python", "-m", "webwork_bot", "--daemon"]
