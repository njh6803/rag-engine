#!/usr/bin/env bash
# 설치 안내 19절 "키를 비밀 파일로 넣기"의 두 사실을 잰다.
# 1. 컨테이너(uid 와 gid 10001)가 0600 root:root 파일 비밀을 읽는가, 0640 root:10001 은 읽는가.
# 2. 파일만 바꾼 뒤 `docker compose up -d` 와 `docker compose restart` 가운데 무엇이 새 값을 주는가.
# 사용: bash run.sh (root 로 친다. chown 을 한다. pgvector 이미지가 있어야 한다)
set -u
dir=$(mktemp -d)
cd "$dir" || exit 1

cat > compose.yaml <<'YAML'
services:
  probe:
    image: pgvector/pgvector:0.8.7-pg18-trixie
    user: "10001:10001"
    entrypoint: ["sh", "-c", "cat /run/secrets/RAG_JUDGE_API_KEY; exec sleep 600"]
    secrets:
      - source: judge_api_key
        target: RAG_JUDGE_API_KEY
secrets:
  judge_api_key:
    file: ./judge_api_key
YAML

compose() { docker compose -p judge-key-probe "$@"; }
inside() { compose exec -T probe cat /run/secrets/RAG_JUDGE_API_KEY 2>&1; }

printf 'old-key\n' > judge_api_key
chown root:root judge_api_key
chmod 600 judge_api_key
compose up -d > /dev/null 2>&1
sleep 2
echo "0600 root:root: $(inside)"
compose down -t 1 > /dev/null 2>&1

chown root:10001 judge_api_key
chmod 640 judge_api_key
compose up -d > /dev/null 2>&1
sleep 2
echo "0640 root:10001: $(inside)"

before=$(compose ps -q probe)
# 편집기가 새 파일로 갈아 끼우는 길(inode 가 바뀐다)을 밟는다.
printf 'new-key\n' > judge_api_key.tmp
chown root:10001 judge_api_key.tmp
chmod 640 judge_api_key.tmp
mv judge_api_key.tmp judge_api_key
compose up -d > /dev/null 2>&1
if [ "$before" = "$(compose ps -q probe)" ]; then echo "up -d: 같은 컨테이너"; else echo "up -d: 새 컨테이너"; fi
echo "up -d 뒤: $(inside)"
compose restart -t 1 probe > /dev/null 2>&1
sleep 2
echo "restart 뒤: $(inside)"

compose down -t 1 > /dev/null 2>&1
docker compose version
docker version --format 'Docker Engine {{.Server.Version}}'
rm -rf "$dir"
