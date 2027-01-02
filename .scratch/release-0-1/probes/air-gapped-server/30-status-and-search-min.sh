set -e -o pipefail
cd ~/rag-engine-0.1.0-rc.8
docker compose ps </dev/null | cut -c1-200
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' </dev/null
curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://rag.example.com/health
echo "== 문서"
curl -sS --cacert tls/fullchain.pem https://rag.example.com/api/v1/admin/documents -H "Authorization: Bearer $(cat ~/secrets/admin-token)" |
  python3 -c 'import json,sys; [print("  ", d["source"], d["key"], d["overall_status"]) for d in json.load(sys.stdin)["documents"]]'
echo "== 확인 표 7: MCP 검색(읽기 토큰)"
python3 ~/steps/search.py ~/rag-engine-0.1.0-rc.8 ~/secrets/reader-token
