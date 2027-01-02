set -e -o pipefail
set -v
# 앞 설치를 비운다(확인용 서버의 시험 자료다). 볼륨까지 지운다.
cd ~/rag-engine-0.1.0-rc.3
docker compose down -v --remove-orphans </dev/null
cd ~
sudo rm -rf ~/rag-engine-0.1.0-rc.3 ~/rag-engine-0.1.0-rc.8
docker volume ls </dev/null
tar xzf ~/dl/rag-engine-0.1.0-rc.7.tar.gz
cd ~/rag-engine-0.1.0-rc.7
# 3-1
cp .env.example .env
chmod 600 .env
sed -i 's/^RAG_ALLOWED_HOSTS=.*/RAG_ALLOWED_HOSTS=rag.example.com/' .env
sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env
sed -i "s/^QDRANT_API_KEY=.*/QDRANT_API_KEY=$(openssl rand -hex 32)/" .env
grep -c -E '^(RAG_ALLOWED_HOSTS|POSTGRES_PASSWORD|QDRANT_API_KEY)=.+' .env
# 3-2
openssl req -x509 -newkey rsa:2048 -nodes -days 30 \
  -keyout tls/privkey.pem -out tls/fullchain.pem \
  -subj "/CN=rag.example.com" \
  -addext "subjectAltName=DNS:rag.example.com,DNS:localhost,IP:127.0.0.1" 2>/dev/null
sudo chown root:101 tls/privkey.pem
sudo chmod 640 tls/privkey.pem
# 3-3
mkdir -p models/embedding
sudo chown -R 10001:10001 models
# 4
time docker compose up -d --wait --wait-timeout 1800 --quiet-pull </dev/null
docker compose ps --format '{{.Service}} {{.Image}} {{.Status}}' </dev/null
curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://rag.example.com/health
# 5. 토큰과 첫 계정. 비밀 값은 파일에만 둔다.
set +v
umask 077
docker compose exec -T server rag-engine bootstrap-token </dev/null > ~/secrets/admin-token.out
grep -oE '[A-Za-z0-9_-]{30,}' ~/secrets/admin-token.out | tail -1 > ~/secrets/admin-token
test -s ~/secrets/admin-token
printf 'Rag!%sA1' "$(openssl rand -hex 8)" > ~/secrets/admin-pw
{ cat ~/secrets/admin-pw; echo; cat ~/secrets/admin-pw; echo; } | docker compose exec -T server rag-engine create-system-admin airgap-admin
echo "create-system-admin exit=$?"
umask 022
set -v
# 6. 수집 API 로 문서를 올려 넣는다.
AUTH="Authorization: Bearer $(cat ~/secrets/admin-token)"
for f in ~/samples/*; do
  curl -sS --cacert tls/fullchain.pem https://rag.example.com/api/v1/ingest/documents -H "$AUTH" \
    -F "file=@$f" -F "key=check/$(basename "$f")"
  echo
done
sleep 45
curl -sS --cacert tls/fullchain.pem https://rag.example.com/api/v1/admin/documents -H "$AUTH" \
  | python3 -c 'import json,sys; [print(d["key"], d["source"], d["overall_status"]) for d in json.load(sys.stdin)["documents"]]'
