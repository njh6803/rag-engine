set -e -o pipefail
cd ~/rag-engine-0.1.0-rc.8
db() { docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -P pager=off -c "$0"' "$1" </dev/null; }
echo "== 지금 (UTC) $(date -u +%FT%TZ)"
echo "== 백업 예약"
db "\dt *backup*"
db "select * from backup_schedules"
echo "== 백업 목록"
docker compose run --rm --no-deps -T server rag-engine backup list </dev/null 2>/dev/null || true
echo "== 로그인 기록"
name=$(docker compose run --rm --no-deps -T server rag-engine diag create </dev/null 2>/dev/null)
docker compose cp server:/diag/$name ./ </dev/null 2>/dev/null
python3 - "$name" "${SSH_CLIENT%% *}" <<'EOF'
import json, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))["login_events"]
if isinstance(value, dict):
    print("  칸:", list(value))
    value = next((v for v in value.values() if isinstance(v, list)), [])
print("  건수:", len(value))
for event in value:
    shown = {k: v for k, v in event.items() if "address" not in k and "name" not in k}
    address = next((v for k, v in event.items() if "address" in k), None)
    print("  ", shown, "| 접속 주소:", "없음" if address is None else ("같다" if address == sys.argv[2] else "다르다"))
EOF
docker compose run --rm --no-deps -T server rag-engine diag delete $name </dev/null >/dev/null 2>&1
rm -f $name
