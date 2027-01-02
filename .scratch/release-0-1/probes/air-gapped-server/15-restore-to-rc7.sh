set -e -o pipefail
set -v
cd ~/rag-engine-0.1.0-rc.7
docker compose stop server worker admin </dev/null
cp compose.yaml.old compose.yaml
find proxy -mindepth 1 -delete
cp -r proxy.old/. proxy/
sed -i 's/^RAG_ENGINE_VERSION=.*/RAG_ENGINE_VERSION=0.1.0-rc.7/' .env
echo y | docker compose run --rm --no-deps -T server rag-engine backup restore "$(cat ~/secrets/backup-name)"
time docker compose up -d --wait --wait-timeout 1800 --remove-orphans </dev/null
docker compose exec proxy nginx -s reload -c /etc/rag-engine/proxy/nginx.conf </dev/null
sleep 5
curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://rag.example.com/health
