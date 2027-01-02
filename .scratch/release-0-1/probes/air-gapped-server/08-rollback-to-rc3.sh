set -e -o pipefail
set -v
cd ~/rag-engine-0.1.0-rc.3
DBIMAGE=$(docker compose config --images </dev/null | grep pgvector)
HOSTDIR="$HOME/volbak/$1"
docker compose stop </dev/null
cp compose.yaml.old compose.yaml
find proxy -mindepth 1 -delete
cp -r proxy.old/. proxy/
sed -i 's/^RAG_ENGINE_VERSION=.*/RAG_ENGINE_VERSION=0.1.0-rc.3/' .env
docker run --rm -v "$HOSTDIR":/from:ro --entrypoint sh "$DBIMAGE" -c 'tar tzf /from/postgres.tar.gz > /dev/null' </dev/null
docker run --rm -v "$HOSTDIR":/from:ro --entrypoint sh "$DBIMAGE" -c 'tar tzf /from/data.tar.gz > /dev/null' </dev/null
docker run --rm -v rag-engine_postgres:/to --entrypoint sh "$DBIMAGE" -c 'find /to -mindepth 1 -delete' </dev/null
docker run --rm -v rag-engine_postgres:/to -v "$HOSTDIR":/from:ro --entrypoint tar "$DBIMAGE" xzf /from/postgres.tar.gz -C /to </dev/null
docker run --rm -v rag-engine_data:/to --entrypoint sh "$DBIMAGE" -c 'find /to -mindepth 1 -delete' </dev/null
docker run --rm -v rag-engine_data:/to -v "$HOSTDIR":/from:ro --entrypoint tar "$DBIMAGE" xzf /from/data.tar.gz -C /to </dev/null
time docker compose up -d --wait --wait-timeout 1800 --remove-orphans </dev/null
docker compose ps </dev/null
curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://rag.example.com/health
