-- Runs once, automatically, on first container startup (empty data volume only).
-- If you ever wipe the volume and it doesn't re-run, apply manually:
--   docker exec -it evalops-postgres psql -U evalops -d evalops -f /docker-entrypoint-initdb.d/01-enable-extensions.sql

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_cron;