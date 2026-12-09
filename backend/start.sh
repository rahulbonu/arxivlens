#!/usr/bin/env sh
# Container entrypoint.
#
# Binds to the port the platform assigns -- a fixed 8000 is ignored by most
# hosts and the service is marked unhealthy.
#
# With SEED_ON_BOOT=1, builds the index when it is missing. That is how this
# runs on a host with an ephemeral filesystem: the ten seeded papers are
# always present, at the cost of roughly a minute of start-up. Uploaded PDFs
# still do not survive a restart without a volume mounted at /app/chroma_db.
set -eu

PORT="${PORT:-8000}"

if [ "${SEED_ON_BOOT:-0}" = "1" ]; then
  if python -c "
import sys
from services.vector_store import parents
sys.exit(0 if parents().count() > 0 else 1)
" 2>/dev/null; then
    echo "[start] index already present, skipping seed"
  else
    echo "[start] empty index, seeding from arXiv (this takes a minute)…"
    python seed_papers.py || echo "[start] seeding failed; starting anyway"
  fi
fi

# `python -m uvicorn` rather than the `uvicorn` script: it does not depend on
# the console-script shebang, which breaks whenever a virtualenv is moved.
echo "[start] uvicorn on 0.0.0.0:${PORT}"
exec python -m uvicorn main:app --host 0.0.0.0 --port "${PORT}" --workers 1
