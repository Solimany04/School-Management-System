# Dev-oriented image: installs dev tools and runs Django's auto-reloading dev server.
FROM python:3.13-slim

# No .pyc files; unbuffered logs so `docker compose logs` is live.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Run as a normal user, not root.
RUN useradd --create-home --uid 1000 app
WORKDIR /app

# Copy requirements first so Docker caches the install layer until they change.
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

# The code itself is bind-mounted by docker-compose for live reload; this copy
# makes the image usable on its own too.
COPY --chown=app:app . .
USER app

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
