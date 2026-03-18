FROM python:3.12-slim

WORKDIR /app

RUN apt-get update -qq && apt-get install -y -qq cron && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY replicate.py .

# Cron job с интервалом из переменной окружения (по умолчанию 1 минута)
ARG REPLICATION_INTERVAL_MINUTES=1
RUN echo "*/${REPLICATION_INTERVAL_MINUTES} * * * * cd /app && python replicate.py >> /var/log/replicator.log 2>&1" \
    > /etc/cron.d/replicator \
    && chmod 0644 /etc/cron.d/replicator \
    && crontab /etc/cron.d/replicator

RUN touch /var/log/replicator.log

CMD python replicate.py && cron && tail -f /var/log/replicator.log