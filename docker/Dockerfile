FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY data ./data

RUN apt-get update && apt-get install -y cron

COPY docker/crontab /etc/cron.d/iarv-cron
RUN chmod 0644 /etc/cron.d/iarv-cron
RUN crontab /etc/cron.d/iarv-cron

RUN touch /var/log/cron.log

CMD cron && tail -f /var/log/cron.log
