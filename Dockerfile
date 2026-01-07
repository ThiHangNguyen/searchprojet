FROM python:3.10-slim

# Installer cron
RUN apt-get update && apt-get install -y cron && rm -rf /var/lib/apt/lists/*

# Dossier de travail
WORKDIR /app

# Dépendances Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code et données
COPY src ./src
COPY data ./data

# Cron
COPY docker/crontab /etc/cron.d/iarv_cron
RUN chmod 0644 /etc/cron.d/iarv_cron && crontab /etc/cron.d/iarv_cron

# Log cron
RUN touch /var/log/cron.log

# Lancer cron en foreground
CMD ["cron", "-f"]
