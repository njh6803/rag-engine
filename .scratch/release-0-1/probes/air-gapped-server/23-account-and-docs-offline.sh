set -e -o pipefail
cd ~/rag-engine-0.1.0-rc.8
umask 077
# 5. 첫 인증 토큰, 읽기 토큰, 첫 계정. 화면에 내지 않고 파일에 받는다.
docker compose exec -T server rag-engine bootstrap-token </dev/null > ~/secrets/admin-token.out
grep -oE '[A-Za-z0-9_-]{30,}' ~/secrets/admin-token.out | tail -1 > ~/secrets/admin-token
test -s ~/secrets/admin-token
docker compose exec -T server rag-engine create-reader-token check-reader </dev/null > ~/secrets/reader-token
test -s ~/secrets/reader-token
printf 'Rag!%sA1' "$(openssl rand -hex 8)" > ~/secrets/admin-pw
{ cat ~/secrets/admin-pw; echo; cat ~/secrets/admin-pw; echo; } | docker compose exec -T server rag-engine create-system-admin airgap-admin
echo "create-system-admin exit=$?"
umask 022

AUTH="Authorization: Bearer $(cat ~/secrets/admin-token)"
CA=tls/fullchain.pem
docs() {
  curl -sS --cacert $CA https://rag.example.com/api/v1/admin/documents -H "$AUTH" |
    python3 -c 'import json,sys; ds=json.load(sys.stdin)["documents"]; print("문서", len(ds), "건"); [print("  ", d["source"], d["key"], d["overall_status"]) for d in ds]'
}
wait_indexed() {
  for i in $(seq 1 60); do
    sleep 5
    if ! docs | grep -qE 'pending|processing|indexing|collecting|queued'; then break; fi
  done
  docs
}

echo "== 확인 표 5: 수집 API 로 세 형식을 올린다"
for f in ~/samples/*; do
  curl -sS --cacert $CA https://rag.example.com/api/v1/ingest/documents -H "$AUTH" \
    -F "file=@$f" -F "key=check/$(basename "$f")"
  echo
done
wait_indexed
sleep 15
bash ~/steps/wait-search.sh ~/rag-engine-0.1.0-rc.8

echo "== 올린 문서를 지운다(서버 폴더 원천의 결과와 섞이지 않게)"
for f in ~/samples/*; do
  curl -sS --cacert $CA -G -X DELETE https://rag.example.com/api/v1/ingest/documents -H "$AUTH" \
    --data-urlencode "key=check/$(basename "$f")"
  echo
done
sleep 20
docs

echo "== 확인 표 6: 서버 폴더 원천을 만들고 한 번 동기화한다 (안내 6절)"
mkdir -p sources/samples
cp ~/samples/* sources/samples/
chmod -R a+rX sources
curl -sS --cacert $CA https://rag.example.com/api/v1/admin/sources -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"name":"samples","kind":"pull","connector":"server_path","config":{"folder":"samples"}}'
echo
curl -sS --cacert $CA -X POST https://rag.example.com/api/v1/admin/sources/samples/check -H "$AUTH"
echo
curl -sS --cacert $CA -X POST https://rag.example.com/api/v1/admin/sources/samples/sync -H "$AUTH"
echo
sleep 10
wait_indexed
curl -sS --cacert $CA https://rag.example.com/api/v1/admin/sources/samples/sync-records -H "$AUTH"
echo
sleep 15
echo "== 확인 표 7: MCP 검색(읽기 토큰)"
python3 ~/steps/search.py ~/rag-engine-0.1.0-rc.8 ~/secrets/reader-token

echo "== 확인 표 8: 폴더에서 DOCX 를 지우고 동기화한다"
rm sources/samples/도서대출규정-견본.docx
curl -sS --cacert $CA -X POST https://rag.example.com/api/v1/admin/sources/samples/sync -H "$AUTH"
echo
sleep 30
curl -sS --cacert $CA https://rag.example.com/api/v1/admin/sources/samples/sync-records -H "$AUTH"
echo
docs
sleep 15
python3 ~/steps/search.py ~/rag-engine-0.1.0-rc.8 ~/secrets/reader-token
