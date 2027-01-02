set -o pipefail
cd ~/rag-engine-0.1.0-rc.8
grep -c '^RAG_MAX_UPLOAD_MB=' .env
python3 ~/steps/early413.py . ~/secrets/admin-token
echo "probe exit=$?"
echo "== too-large 라는 이름의 문서 수"
curl -sS --cacert tls/fullchain.pem https://rag.example.com/api/v1/admin/documents -H "Authorization: Bearer $(cat ~/secrets/admin-token)" | grep -c too-large
echo "== 디스크"
sudo du -sh /var/lib/containerd /var/lib/docker
docker system df </dev/null
du -h rag-engine-images.tar rag-engine-models.tar
