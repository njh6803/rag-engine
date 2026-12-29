#!/bin/bash
# Qdrant 컨테이너를 운영에 쓸 조건으로 띄워 하나씩 확인한다. 쓰기: container_check.sh
#   root 아님, 읽기 전용 루트, 권한 모두 뺌, 비밀 키, 사용 정보 전송 끔, 내장 화면 끔.
# 끝나면 띄운 컨테이너와 볼륨을 지운다.
set -u
NAME=qdrant-container-check
KEY=probe-key
LOG=$(mktemp)
AT=http://127.0.0.1:16399
IMAGE=${1:-qdrant/qdrant:v1.20.0-unprivileged}

ask() { curl -sS --noproxy '*' -m 10 "$@"; }
code() { ask -o /dev/null -w '%{http_code}' "$@"; }

docker rm -fv $NAME >/dev/null 2>&1; docker volume rm $NAME >/dev/null 2>&1
docker run -d --name $NAME -p 127.0.0.1:16399:6333 -v $NAME:/qdrant/storage \
  -e QDRANT__SERVICE__API_KEY=$KEY -e QDRANT__TELEMETRY_DISABLED=true \
  -e QDRANT__SERVICE__ENABLE_STATIC_CONTENT=false \
  -e QDRANT__STORAGE__SNAPSHOTS_PATH=/qdrant/storage/snapshots -e QDRANT__STORAGE__TEMP_PATH=/tmp \
  --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges $IMAGE >/dev/null
for _ in $(seq 40); do [ "$(code $AT/readyz 2>/dev/null)" = 200 ] && break; sleep 0.5; done

echo "이미지: $(docker image inspect $IMAGE --format '{{index .RepoDigests 0}} 크기 {{.Size}} 사용자 {{.Config.User}}')"
echo "컨테이너 안의 사용자 번호: $(docker exec $NAME bash -c 'id -u')"
echo "루트에 쓰기: $(docker exec $NAME bash -c 'touch /probe 2>&1 && echo 됨')"
echo "키 없이 목록 보기: $(code $AT/collections), 키를 붙이면: $(code -H "api-key: $KEY" $AT/collections)"
echo "키 없이 만들기: $(code -X PUT $AT/collections/x -H 'content-type: application/json' -d '{"vectors":{"size":4,"distance":"Cosine"}}')"
echo "키 없이 지우기: $(code -X DELETE $AT/collections/x)"
echo "내장 화면: $(code $AT/dashboard), 건강 확인: $(code $AT/healthz) $(code $AT/readyz)"
docker exec $NAME bash -c 'exec 3<>/dev/tcp/127.0.0.1/6333; printf "GET /readyz HTTP/1.0\r\n\r\n" >&3; read -r line <&3; [[ $line == *" 200 "* ]]'
echo "컨테이너 안에서 bash로 하는 건강 검사의 종료 코드: $?"

# 질문이 로그에 남는지 본다. 표시가 되는 값(낱말 번호 777000111, 값 이름 marker-group)을 넣고 로그에서 찾는다.
ask -H "api-key: $KEY" -H 'content-type: application/json' -X PUT $AT/collections/chunks_probe \
  -d '{"vectors":{"dense":{"size":4,"distance":"Cosine"}},"sparse_vectors":{"words":{"modifier":"idf"}}}' >/dev/null
ask -H "api-key: $KEY" -H 'content-type: application/json' -X PUT "$AT/collections/chunks_probe/points?wait=true" \
  -d '{"points":[{"id":1,"vector":{"dense":[1,0,0,0],"words":{"indices":[777000111],"values":[1.0]}},"payload":{"group":"marker-group"}}]}' >/dev/null
for _ in 1 2 3; do
  ask -H "api-key: $KEY" -H 'content-type: application/json' -X POST $AT/collections/chunks_probe/points/query \
    -d '{"query":{"indices":[777000111],"values":[1.0]},"using":"words","limit":5,"filter":{"must":[{"key":"group","match":{"value":"marker-group"}}]}}' >/dev/null
done
echo "틀린 질문의 응답: $(code -H "api-key: $KEY" -H 'content-type: application/json' -X POST $AT/collections/chunks_probe/points/query -d '{"query":{"indices":[777000111],"values":[1.0,2.0]},"using":"words","limit":5}')"
docker logs $NAME >"$LOG" 2>&1
echo "로그 $(wc -l <"$LOG")줄, 낱말 번호가 든 줄 $(grep -c 777000111 "$LOG"), 값 이름이 든 줄 $(grep -c marker-group "$LOG"), 키가 든 줄 $(grep -c "$KEY" "$LOG")"
echo "질문을 보낸 요청의 로그 한 줄:"; grep -m1 'points/query' "$LOG"
echo "사용 정보 전송을 말하는 줄:"; grep -i -m2 'telemetry' "$LOG"
for path in profiler/slow_requests telemetry metrics; do
  body=$(ask -H "api-key: $KEY" "$AT/$path");
  echo "/$path: 응답 $(code -H "api-key: $KEY" "$AT/$path"), 키 없이 $(code "$AT/$path"), 낱말 번호가 든 줄 $(printf '%s\n' "$body" | grep -c 777000111)"
done
rm -f "$LOG"
docker rm -fv $NAME >/dev/null 2>&1; docker volume rm $NAME >/dev/null 2>&1
