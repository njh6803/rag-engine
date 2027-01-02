set -e -o pipefail
cd ~/rag-engine-0.1.0-rc.8
AUTH="Authorization: Bearer $(cat ~/secrets/admin-token)"
CA=tls/fullchain.pem
docs() {
  curl -sS --cacert $CA https://rag.example.com/api/v1/admin/documents -H "$AUTH" |
    python3 -c 'import json,sys; [print("  ", d["source"], d["key"], d["overall_status"]) for d in json.load(sys.stdin)["documents"]]'
}
echo "== 원본이 data 볼륨에 담기도록 수집 API 로 세 형식을 다시 올린다"
for f in ~/samples/*; do
  curl -sS --cacert $CA https://rag.example.com/api/v1/ingest/documents -H "$AUTH" \
    -F "file=@$f" -F "key=check/$(basename "$f")"
  echo
done
sleep 60
docs

echo "== 백업을 만든다"
name=$(docker compose run --rm --no-deps -T server rag-engine backup create </dev/null 2>/dev/null)
echo "$name" > ~/secrets/backup-name
echo "$name"
echo "-- 볼륨 안의 주인과 모드"
docker compose exec -T server ls -ln /backups </dev/null
echo "== 꺼내기 (안내 16절)"
docker compose cp server:/backups/$name ./ </dev/null
ls -ln $name
sha256sum $name > ~/secrets/backup.sha256
echo "== 서버 안의 것을 지운다"
docker compose run --rm --no-deps -T server rag-engine backup delete $name </dev/null
docker compose exec -T server ls -ln /backups </dev/null
echo "== 넣기 (안내 16절)"
docker compose run --rm --no-deps -T --entrypoint sh server -c "set -C; umask 077; cat > /backups/$name" < $name
docker compose exec -T server ls -ln /backups </dev/null
docker compose exec -T server sha256sum /backups/$name </dev/null
cat ~/secrets/backup.sha256
echo "== 백업 뒤에 문서 하나를 지운다(복원하면 돌아와야 한다)"
curl -sS --cacert $CA -G -X DELETE https://rag.example.com/api/v1/ingest/documents -H "$AUTH" \
  --data-urlencode "key=check/최저임금법.hwpx"
echo
sleep 15
docs
echo "== 복원 (안내 16절 '같은 서버에 복원하는 차례'). 터미널의 y 답을 가상 터미널로 흉내 낸다"
docker compose stop server worker admin </dev/null
(sleep 15; printf 'y\n'; sleep 60) | script -qec "docker compose run --rm --no-deps server rag-engine backup restore $name" /dev/null |
  grep -vE 'drop cascades|^\{|Container'
docker compose up -d --wait </dev/null
sleep 30
echo "== 복원 뒤 문서와 검색"
docs
bash ~/steps/wait-search.sh ~/rag-engine-0.1.0-rc.8 | grep -E 'attempts|질의|결과|오류|"key"' | sed -E 's/.*"source": "([^"]*)", "key": "([^"]*)".*/    \1 \2/'
