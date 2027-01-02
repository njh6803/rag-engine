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
bash ~/steps/wait-search.sh ~/rag-engine-0.1.0-rc.8 | head -1

echo "== 확인 표 7: MCP 검색(읽기 토큰)"
python3 ~/steps/search.py ~/rag-engine-0.1.0-rc.8 ~/secrets/reader-token
