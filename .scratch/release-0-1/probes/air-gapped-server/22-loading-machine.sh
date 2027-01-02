set -e -o pipefail
set -v
# 싣는 기계에서 (설치 안내 12절). 인터넷이 끊긴 상태다.
cd ~
tar xzf ~/transfer/rag-engine-0.1.0-rc.8.tar.gz
cd ~/rag-engine-0.1.0-rc.8
cp ~/transfer/env .env
chmod 600 .env
sudo cp -p ~/transfer/tls/fullchain.pem ~/transfer/tls/privkey.pem tls/
cp ~/transfer/rag-engine-images.tar ~/transfer/rag-engine-images.tar.sha256 ~/transfer/rag-engine-images.layers .
sudo cp -p ~/transfer/rag-engine-models.tar .
sudo chown root:101 tls/privkey.pem
sudo chmod 640 tls/privkey.pem
time sudo tar xf rag-engine-models.tar --numeric-owner
sudo ls -ln models models/embedding
time sha256sum -c rag-engine-images.tar.sha256
time docker load -i rag-engine-images.tar </dev/null
for image in $(cut -d' ' -f2 rag-engine-images.layers); do echo "$(docker image inspect --format '{{json .RootFS.Layers}}' "$image" </dev/null | sha256sum | cut -d' ' -f1) $image"; done | diff - rag-engine-images.layers && echo 같다
docker image ls </dev/null
df -h /
cat > compose.override.yaml <<'EOF'
services:
  proxy:
    image: rag-engine-offline/nginx:583b7f2fce1c
  postgres:
    image: rag-engine-offline/pgvector:5895949dfcdf
  qdrant:
    image: rag-engine-offline/qdrant:8c215051dc7b
  embedding:
    image: rag-engine-offline/tei:2538ea1c9640
  reranker:
    image: rag-engine-offline/tei:2538ea1c9640
EOF
# 확인 표 4: QDRANT_API_KEY 를 비우면 컨테이너를 만들기 전에 이름을 말하며 끝나야 한다.
cp -p .env .env.keep
sed -i 's/^QDRANT_API_KEY=.*/QDRANT_API_KEY=/' .env
set +e
docker compose up -d --wait --wait-timeout 1800 --pull never </dev/null
echo "up-without-key exit=$?"
set -e
docker ps -a </dev/null
docker volume ls </dev/null
cp -p .env.keep .env
rm .env.keep
# 띄운다
time docker compose up -d --wait --wait-timeout 1800 --pull never </dev/null
echo "up exit=$?"
docker compose ps --format '{{.Service}} {{.Image}} {{.Status}}' </dev/null
curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://rag.example.com/health
sleep 30
docker compose ps --format '{{.Service}} {{.Status}}' </dev/null
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' </dev/null
df -h /
