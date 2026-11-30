# Local development image for the Blues Lifestyle Django project.
# Matches the server: Python 3.11. The live site runs on cPanel, not Docker.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Tools needed to build mysqlclient (the MariaDB driver)
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential default-libmysqlclient-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install packages first so Docker can cache this layer.
# mysqlclient is installed here, so your requirements.txt does not have to change.
COPY requirements.txt .
RUN pip install -r requirements.txt && pip install mysqlclient

COPY . .

# Run as a normal user, not root
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# Development server only. Do not use this command for a public site.
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
