set -e -o pipefail
set -v
cd ~/rag-engine-0.1.0-rc.7
# 안내대로 터미널에서 치고 y 를 답하는 것을 가상 터미널(script)로 흉내 낸다.
(sleep 15; printf 'y\n'; sleep 60) | script -qec "docker compose run --rm --no-deps server rag-engine backup restore $(cat ~/secrets/backup-name)" /dev/null
time docker compose up -d --wait --wait-timeout 1800 --remove-orphans </dev/null
docker compose exec proxy nginx -s reload -c /etc/rag-engine/proxy/nginx.conf </dev/null
sleep 5
curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://rag.example.com/health
