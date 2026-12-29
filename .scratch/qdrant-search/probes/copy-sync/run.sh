#!/bin/bash
# 시험용 PostgreSQL과 Qdrant를 띄우거나 지운다. 쓰기: run.sh up | down
set -eu
case "$1" in
  up)
    docker rm -fv sync-pg sync-qd >/dev/null 2>&1 || true
    docker volume rm sync-qd-data >/dev/null 2>&1 || true
    docker run -d --name sync-pg -e POSTGRES_USER=probe -e POSTGRES_PASSWORD=probe -e POSTGRES_DB=probe \
      -p 127.0.0.1:55433:5432 --tmpfs /var/lib/postgresql \
      pgvector/pgvector:0.8.7-pg18-trixie postgres -c max_connections=200 >/dev/null
    docker run -d --name sync-qd -p 127.0.0.1:16334:6333 -v sync-qd-data:/qdrant/storage \
      -e QDRANT__SERVICE__API_KEY=probe-key -e QDRANT__TELEMETRY_DISABLED=true \
      -e QDRANT__STORAGE__SNAPSHOTS_PATH=/qdrant/storage/snapshots -e QDRANT__STORAGE__TEMP_PATH=/tmp \
      --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges \
      qdrant/qdrant:v1.20.0-unprivileged >/dev/null
    for _ in $(seq 60); do
      if docker exec sync-pg pg_isready -U probe -d probe -h 127.0.0.1 >/dev/null 2>&1 \
        && curl -fsS --noproxy '*' http://127.0.0.1:16334/readyz >/dev/null 2>&1; then echo ready; exit 0; fi
      sleep 1
    done
    echo "준비되지 않음" >&2; exit 1 ;;
  down)
    docker rm -fv sync-pg sync-qd >/dev/null 2>&1 || true
    docker volume rm sync-qd-data >/dev/null 2>&1 || true ;;
esac
