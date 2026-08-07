FROM pgvector/pgvector:pg16

# pg_cron is in Ubuntu's universe repo (same PGDG-adjacent packaging used by
# the base postgres image), no extra apt source needed.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-16-cron \
    && rm -rf /var/lib/apt/lists/*