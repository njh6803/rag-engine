set -e -o pipefail
set -v
cd ~/rag-engine-0.1.0-rc.3
# 14-1. 새 묶음을 옆에 풀어 견주기
tar xzf ~/dl/rag-engine-0.1.0-rc.8.tar.gz -C ..
diff compose.yaml ../rag-engine-0.1.0-rc.8/compose.yaml | head -80 || true
diff .env.example ../rag-engine-0.1.0-rc.8/.env.example || true
# 백업 명령이 없던 릴리스: 서비스를 모두 멈추고 볼륨 둘을 뜬다
docker compose stop </dev/null
docker compose config --images </dev/null
DBIMAGE=$(docker compose config --images </dev/null | grep pgvector)
HOSTDIR="$HOME/volbak/$1"
mkdir -p "$HOSTDIR"
time docker run --rm -v rag-engine_postgres:/from:ro -v "$HOSTDIR":/to --entrypoint sh "$DBIMAGE" -c 'set -C; umask 077; tar czf - -C /from . > /to/postgres.tar.gz' </dev/null
time docker run --rm -v rag-engine_data:/from:ro -v "$HOSTDIR":/to --entrypoint sh "$DBIMAGE" -c 'set -C; umask 077; tar czf - -C /from . > /to/data.tar.gz' </dev/null
ls -ln "$HOSTDIR"
docker run --rm -v "$HOSTDIR":/from:ro --entrypoint sh "$DBIMAGE" -c 'tar tzf /from/postgres.tar.gz > /dev/null' </dev/null
docker run --rm -v "$HOSTDIR":/from:ro --entrypoint sh "$DBIMAGE" -c 'tar tzf /from/data.tar.gz > /dev/null' </dev/null
# 14-4. 파일과 번호 바꾸기
cp compose.yaml compose.yaml.old
rm -rf proxy.old
cp -r proxy proxy.old
cp ../rag-engine-0.1.0-rc.8/compose.yaml compose.yaml
find proxy -mindepth 1 -delete
cp -r ../rag-engine-0.1.0-rc.8/proxy/. proxy/
diff -r proxy.old proxy || true
sed -i 's/^RAG_ENGINE_VERSION=.*/RAG_ENGINE_VERSION=0.1.0-rc.8/' .env
grep -q '^QDRANT_API_KEY=' .env || echo "QDRANT_API_KEY=$(openssl rand -hex 32)" >> .env
# 14-5. 띄우기
time docker compose up -d --wait --wait-timeout 1800 --quiet-pull </dev/null
docker compose logs migrate </dev/null | tail -30
docker compose exec proxy nginx -t -c /etc/rag-engine/proxy/nginx.conf </dev/null
docker compose exec proxy nginx -s reload -c /etc/rag-engine/proxy/nginx.conf </dev/null
docker compose ps </dev/null
sleep 5
curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://rag.example.com/health
