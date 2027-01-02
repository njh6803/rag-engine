set -e -o pipefail
set -v
# 싣는 기계 (설치 안내 12절), Engine 28.3.3 / Compose 2.20.2. Docker 29 에서 담은 파일을 싣는다.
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
sudo tar xf rag-engine-models.tar --numeric-owner
sha256sum -c rag-engine-images.tar.sha256
df -h /
time docker load -i rag-engine-images.tar </dev/null
for image in $(cut -d' ' -f2 rag-engine-images.layers); do echo "$(docker image inspect --format '{{json .RootFS.Layers}}' "$image" </dev/null | sha256sum | cut -d' ' -f1) $image"; done | diff - rag-engine-images.layers && echo 같다
df -h /
sudo du -sxh /var/lib/containerd /var/lib/docker
docker system df </dev/null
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
time docker compose up -d --wait --wait-timeout 1800 --pull never </dev/null
echo "up exit=$?"
sleep 30
docker compose ps --format '{{.Service}} {{.Image}} {{.Status}}' </dev/null
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' </dev/null
curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://rag.example.com/health
