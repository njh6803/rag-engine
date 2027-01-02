set -o pipefail
cd ~/rag-engine-0.1.0-rc.8
checks() {  # 묶음에서 점검 결과만 뽑는다(계정 이름과 접속 주소는 내지 않는다)
  python3 - "$1" <<'EOF'
import json, sys
bundle = json.load(open(sys.argv[1], encoding="utf-8"))
print("  칸:", ", ".join(bundle))
for check in bundle.get("checks", []):
    print("  ", {k: v for k, v in check.items()})
EOF
}
echo "== 만들기 (안내 17절)"
name=$(docker compose run --rm --no-deps -T server rag-engine diag create </dev/null 2>~/diag-create.err); echo "exit=$? $name"
grep -v '^{' ~/diag-create.err | grep -v Container
echo "== 목록"
docker compose run --rm --no-deps -T server rag-engine diag list </dev/null 2>/dev/null
echo "== 꺼내기 1: 컨테이너가 있을 때"
docker compose cp server:/diag/$name ./ </dev/null
ls -ln $name
checks $name
echo "-- 묶음에 비밀 값이 있는지(0 이어야 한다)"
for value in "$(cat ~/secrets/admin-token)" "$(cat ~/secrets/reader-token)" "$(cat ~/secrets/admin-pw)" "$(grep ^POSTGRES_PASSWORD= .env | cut -d= -f2)" "$(grep ^QDRANT_API_KEY= .env | cut -d= -f2)"; do grep -cF -- "$value" $name; done | tr '\n' ' '; echo
echo "== 꺼내기 2: down 으로 컨테이너를 지운 뒤"
docker compose down </dev/null 2>/dev/null
rm -f $name
docker compose cp server:/diag/$name ./ </dev/null
echo "cp without container exit=$?"
docker compose up --no-start --no-deps server </dev/null 2>/dev/null
docker compose cp server:/diag/$name ./ </dev/null
echo "cp after no-start exit=$?"
ls -ln $name
docker compose up -d --wait --wait-timeout 1800 --pull never </dev/null 2>/dev/null
echo "up exit=$?"
echo "== 지우기"
docker compose run --rm --no-deps -T server rag-engine diag delete $name </dev/null 2>/dev/null
echo "delete exit=$?"
docker compose run --rm --no-deps -T server rag-engine diag list </dev/null 2>/dev/null

echo "== 모델 폴더를 비워 임베딩 서버를 띄운다"
docker compose stop embedding </dev/null 2>/dev/null
sudo mv models/embedding models/embedding.keep
sudo mkdir models/embedding
sudo chown 10001:10001 models/embedding
docker compose up -d --no-deps --force-recreate --pull never embedding </dev/null 2>/dev/null
sleep 120
docker compose ps -a --format '{{.Service}} {{.Status}}' </dev/null
echo "-- logs --tail 200 embedding (마지막 6줄)"
docker compose logs --tail 200 embedding </dev/null | tail -6 | cut -c1-260
echo "-- logs --tail 200 (전체 서비스) 줄 수"
docker compose logs --tail 200 </dev/null | wc -l
name=$(docker compose run --rm --no-deps -T server rag-engine diag create </dev/null 2>~/diag-create.err); echo "exit=$? $name"
grep -v '^{' ~/diag-create.err | grep -v Container
docker compose cp server:/diag/$name ./ </dev/null 2>/dev/null
checks $name
echo "== 모델 폴더를 되돌린다"
docker compose stop embedding </dev/null 2>/dev/null
sudo rm -rf models/embedding
sudo mv models/embedding.keep models/embedding
docker compose up -d --wait --wait-timeout 1800 --pull never </dev/null 2>/dev/null
echo "up exit=$?"
docker compose ps --format '{{.Service}} {{.Status}}' </dev/null
