#!/bin/sh
set -e

python <<'PYEOF'
import os
import time
import psycopg

url = os.environ["DATABASE_URL"]
scheme, rest = url.split("://", 1)
plain_scheme = scheme.split("+")[0]  # psycopg needs a plain "postgresql://" DSN, not "postgresql+psycopg://"
plain_url = f"{plain_scheme}://{rest}"

print("Waiting for database...")
for attempt in range(30):
    try:
        conn = psycopg.connect(plain_url)
        conn.close()
        print("Database is ready.")
        break
    except Exception as e:
        print(f"  not ready yet ({e}), retrying...")
        time.sleep(1)
else:
    raise SystemExit("Database never became ready after 30s")
PYEOF

echo "Running migrations..."
alembic upgrade head

echo "Starting: $@"
exec "$@"