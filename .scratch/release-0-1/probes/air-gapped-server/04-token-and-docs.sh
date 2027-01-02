set -e -o pipefail
cd ~/rag-engine-0.1.0-rc.3
mkdir -p ~/secrets && chmod 700 ~/secrets
umask 077
# 5. 첫 인증 토큰. 화면에 내지 않고 파일에 받는다.
docker compose exec -T server rag-engine bootstrap-token </dev/null > ~/secrets/admin-token.out
wc -l -c < ~/secrets/admin-token.out
grep -oE '[A-Za-z0-9_-]{30,}' ~/secrets/admin-token.out | tail -1 > ~/secrets/admin-token
test -s ~/secrets/admin-token
umask 022
set -v
# 6. 서버 폴더의 문서
mkdir -p sources/samples
cp ~/samples/* sources/samples/
chmod -R a+rX sources
AUTH="Authorization: Bearer $(cat ~/secrets/admin-token)"
curl -sS -k https://rag.example.com/api/v1/admin/sources -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"name":"samples","kind":"pull","connector":"server_path","config":{"folder":"samples"}}'
echo
curl -sS -k -X POST https://rag.example.com/api/v1/admin/sources/samples/check -H "$AUTH"
echo
curl -sS -k -X POST https://rag.example.com/api/v1/admin/sources/samples/sync -H "$AUTH"
echo
sleep 60
curl -sS -k https://rag.example.com/api/v1/admin/sources/samples/sync-records -H "$AUTH"
echo
curl -sS -k "https://rag.example.com/api/v1/admin/documents?source=samples" -H "$AUTH"
echo
curl -sS -k https://rag.example.com/mcp -H "$AUTH" -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
echo
