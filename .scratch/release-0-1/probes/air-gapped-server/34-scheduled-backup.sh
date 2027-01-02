set -e -o pipefail
cd ~/rag-engine-0.1.0-rc.8
db() { docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -P pager=off -c "$0"' "$1" </dev/null; }
# 예약의 다음 실행 시각이 지나고 30초를 더 기다린다.
sleep 100
echo "== 지금 (UTC) $(date -u +%FT%TZ)"
db "select name, schedule, retention, enabled, next_run_at, created_at from backup_schedules"
echo "== 백업 목록"
docker compose run --rm --no-deps -T server rag-engine backup list </dev/null 2>/dev/null
docker compose exec -T server ls -ln /backups </dev/null
