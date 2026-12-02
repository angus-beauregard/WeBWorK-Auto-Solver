ARG WEBWORK_BASE_IMAGE=mcr.microsoft.com/playwright/python:v1.65.2-noble
FROM ${WEBWORK_BASE_IMAGE}
ARG WEBWORK_PLAYWRIGHT_VERSION=1.65.2
USER root
WORKDIR /app/webwork
COPY requirements.txt .
RUN sed "s/^playwright==.*/playwright==${WEBWORK_PLAYWRIGHT_VERSION}/" requirements.txt > /tmp/webwork-requirements.txt \
    && pip install --no-cache-dir -r /tmp/webwork-requirements.txt \
    && rm /tmp/webwork-requirements.txt
COPY webwork_bot ./webwork_bot
COPY config.yaml .
RUN chmod -R a+rX /app/webwork \
    && mkdir -p /app/data /app/logs \
    && chown 1000:1000 /app/data /app/logs
USER 1000:1000
ENV HOME=/tmp BOT_DATA_DIR=/app/data BOT_LOGS_DIR=/app/logs WEBWORK_CREDS_FILE=/run/secrets/webwork_creds
ENTRYPOINT []
HEALTHCHECK NONE
CMD ["python", "-m", "webwork_bot", "--daemon"]
