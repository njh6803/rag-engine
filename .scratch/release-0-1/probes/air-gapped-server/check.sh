# 서버에서 돈다. 로그인, 문서 목록, 검색을 한 번에 본다.
# 쓰는 법: bash check.sh <설치 폴더>
set -e -o pipefail
cd "$1"
echo "== 컨테이너"
docker compose ps --format '{{.Service}} {{.Image}} {{.Status}}' </dev/null | sed -E 's/@sha256:[0-9a-f]+//'
echo "== 시험 계정 로그인(localhost). 204 가 성공"
printf '{"name":"airgap-admin","password":"%s"}' "$(cat ~/secrets/admin-pw)" |
  curl -sS -o /dev/null -w '%{http_code}\n' --cacert tls/fullchain.pem https://localhost:8443/api/v1/auth/login \
    -H 'Content-Type: application/json' --data-binary @-
echo "== 문서"
curl -sS --cacert tls/fullchain.pem https://rag.example.com/api/v1/admin/documents \
  -H "Authorization: Bearer $(cat ~/secrets/admin-token)" |
  python3 -c 'import json,sys; [print(d["key"], d["overall_status"]) for d in json.load(sys.stdin)["documents"]]'
echo "== 검색"
bash ~/steps/wait-search.sh "$1" | grep -E 'attempts|시도|질의|결과|오류|"key"' | sed -E 's/.*"key": "([^"]*)".*/    \1/'
