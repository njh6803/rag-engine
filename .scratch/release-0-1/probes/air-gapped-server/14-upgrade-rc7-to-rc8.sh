set -e -o pipefail
set -v
cd ~/rag-engine-0.1.0-rc.7
# 14-1. 새 묶음을 옆에 풀어 견주기
tar xzf ~/dl/rag-engine-0.1.0-rc.8.tar.gz -C ..
diff compose.yaml ../rag-engine-0.1.0-rc.8/compose.yaml || true
diff .env.example ../rag-engine-0.1.0-rc.8/.env.example || true
# 14-2. 멈추기
docker compose stop server worker admin </dev/null
# 14-3. 백업하기
docker compose run --rm --no-deps server rag-engine backup create </dev/null | tee ~/secrets/backup-name.out
grep -oE '[^ ]+\.(tar|dump|backup|zip)[^ ]*' ~/secrets/backup-name.out | tail -1 > ~/secrets/backup-name || tail -1 ~/secrets/backup-name.out > ~/secrets/backup-name
cat ~/secrets/backup-name
# 14-4. 파일과 번호 바꾸기
cp compose.yaml compose.yaml.old
rm -rf proxy.old
cp -r proxy proxy.old
cp ../rag-engine-0.1.0-rc.8/compose.yaml compose.yaml
find proxy -mindepth 1 -delete
cp -r ../rag-engine-0.1.0-rc.8/proxy/. proxy/
diff -r proxy.old proxy || true
sed -i 's/^RAG_ENGINE_VERSION=.*/RAG_ENGINE_VERSION=0.1.0-rc.8/' .env
# 14-5. 띄우기
time docker compose up -d --wait --wait-timeout 1800 --quiet-pull </dev/null
docker compose logs migrate </dev/null | tail -5
docker compose exec proxy nginx -t -c /etc/rag-engine/proxy/nginx.conf </dev/null
docker compose exec proxy nginx -s reload -c /etc/rag-engine/proxy/nginx.conf </dev/null
sleep 5
curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://rag.example.com/health
