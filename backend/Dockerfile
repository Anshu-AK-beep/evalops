# Shared image for all three backend processes (api, worker, beat) --
# they differ only in the command Compose passes, not the image itself.
FROM python:3.12-slim

WORKDIR /app

# build-essential: sentence-transformers/torch and a couple of other deps
# don't always have prebuilt wheels for every platform; safer to have a
# compiler available than have the build silently fail on some architectures.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# kombu 5.7 needs redis-py >= 6.1, but celery[redis] 5.4.0 requires redis < 6.
# Keep the kombu release that Celery 5.4.0 shipped with.
RUN pip install --no-cache-dir "kombu==5.3.7"

COPY . .

COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]