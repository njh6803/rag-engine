set -e -o pipefail
set -v
# DNS 가 없어 서버 이름을 서버의 hosts 파일에 적는다.
grep -q 'rag.example.com' /etc/hosts || echo '127.0.0.1 rag.example.com' | sudo tee -a /etc/hosts
cd ~/rag-engine-0.1.0-rc.3
# 3-1
cp .env.example .env
chmod 600 .env
sed -i 's/^RAG_ALLOWED_HOSTS=.*/RAG_ALLOWED_HOSTS=rag.example.com/' .env
sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env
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
docker compose ps </dev/null
curl -sS -o /dev/null -w '%{http_code}\n' -k https://rag.example.com/health
cat models/embedding/models--BAAI--bge-m3/refs/main
echo
