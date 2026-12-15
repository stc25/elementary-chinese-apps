FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production

WORKDIR /app
COPY requirements-prod.txt .
RUN pip install --no-cache-dir -r requirements-prod.txt

# Only what the running app reads: code, course content, HSK lists, dictionary data.
COPY wsgi.py ./
COPY app ./app
COPY content ./content
COPY HSK ./HSK
COPY data* ./data/

# instance/ holds the SQLite database and the dictionary cache: mount a volume here.
RUN useradd --system --uid 10001 --no-create-home app \
    && mkdir -p /app/instance && chown app /app/instance
USER app
VOLUME /app/instance

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/csrf-token', timeout=4)"

# --preload creates the app (and the tables) once, before the workers fork. Threads, because a
# feedback request waits on the LLM for up to OLLAMA_TIMEOUT seconds.
CMD ["gunicorn", "wsgi:app", "--bind", "0.0.0.0:8000", "--preload", \
     "--workers", "2", "--threads", "4", "--timeout", "180", \
     "--access-logfile", "-", "--forwarded-allow-ips", "*"]
