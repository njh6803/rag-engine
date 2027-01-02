set -e -o pipefail
set -v
cd ~/rag-engine-0.1.0-rc.7
docker compose down -v --remove-orphans </dev/null
cd ~
sudo rm -rf ~/rag-engine-0.1.0-rc.7 ~/rag-engine-0.1.0-rc.8
# 받는 기계: 묶음을 풀고 3-1, 3-2, 3-3, 4 를 한 뒤 12 절을 밟는다
tar xzf ~/dl/rag-engine-0.1.0-rc.8.tar.gz
cd ~/rag-engine-0.1.0-rc.8
cp .env.example .env
chmod 600 .env
sed -i 's/^RAG_ALLOWED_HOSTS=.*/RAG_ALLOWED_HOSTS=rag.example.com/' .env
sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env
sed -i "s/^QDRANT_API_KEY=.*/QDRANT_API_KEY=$(openssl rand -hex 32)/" .env
openssl req -x509 -newkey rsa:2048 -nodes -days 30 \
  -keyout tls/privkey.pem -out tls/fullchain.pem \
  -subj "/CN=rag.example.com" \
  -addext "subjectAltName=DNS:rag.example.com,DNS:localhost,IP:127.0.0.1" 2>/dev/null
sudo chown root:101 tls/privkey.pem
sudo chmod 640 tls/privkey.pem
mkdir -p models/embedding
sudo chown -R 10001:10001 models
time docker compose up -d --wait --wait-timeout 1800 --quiet-pull </dev/null
# 12. 받고 담기
time docker compose --profile reranker pull --quiet </dev/null
docker tag nginx@sha256:583b7f2fce1cdb8da5ad5c39ebd3c33b98b87d493190e548bdee1fa8c619c311 rag-engine-offline/nginx:583b7f2fce1c
docker tag pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949dfcdf308eb0cd31c950c93c14895c77f33fbedfecf1fa511ab1d4bcd2 rag-engine-offline/pgvector:5895949dfcdf
docker tag ghcr.io/huggingface/text-embeddings-inference:cpu-1.9.4@sha256:2538ea1c9640d3763b15af668039d24172d063b42337b0c27796fc2be180c78d rag-engine-offline/tei:2538ea1c9640
docker tag qdrant/qdrant:v1.20.0-unprivileged@sha256:8c215051dc7bc15221b5f89c100a84a4b04d0dd8497fb73e6fa86fc948d1a41d rag-engine-offline/qdrant:8c215051dc7b
IMAGES="rag-engine-offline/nginx:583b7f2fce1c rag-engine-offline/pgvector:5895949dfcdf rag-engine-offline/tei:2538ea1c9640 rag-engine-offline/qdrant:8c215051dc7b $(docker compose -f compose.yaml config --images </dev/null | grep -v @sha256: | sort -u)"
echo $IMAGES
echo $IMAGES | wc -w
time docker save -o rag-engine-images.tar $IMAGES </dev/null
sha256sum rag-engine-images.tar > rag-engine-images.tar.sha256
for image in $IMAGES; do echo "$(docker image inspect --format '{{json .RootFS.Layers}}' "$image" </dev/null | sha256sum | cut -d' ' -f1) $image"; done > rag-engine-images.layers
cat rag-engine-images.layers
du -sh models
sudo du -sh models
time sudo tar cf rag-engine-models.tar --numeric-owner models
ls -l rag-engine-images.tar* rag-engine-images.layers rag-engine-models.tar
sudo ls -ln models models/embedding
# 옮길 것을 한 폴더에 모은다
mkdir -p ~/transfer/tls
mv rag-engine-images.tar rag-engine-images.tar.sha256 rag-engine-images.layers ~/transfer/
sudo mv rag-engine-models.tar ~/transfer/
cp .env ~/transfer/env
sudo cp -p tls/fullchain.pem tls/privkey.pem ~/transfer/tls/
cp ~/dl/rag-engine-0.1.0-rc.8.tar.gz ~/transfer/
sudo ls -ln ~/transfer ~/transfer/tls
df -h /
