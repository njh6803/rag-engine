"""backup-upgrade 명세의 프로브. 배포 파일 묶음으로 띄운 단독 스택에서 백업 볼륨의 권한, 백업 파일을
꺼내고 넣는 길, 마이그레이션이 실패한 상태의 관리 명령, 제품의 실제 표로 뜨고 되돌리기, 볼륨 통째
복사를 실제로 돌려 본다.

    uv run python .scratch/backup-upgrade/probes/standalone-bundle/run.py [--out <출력 파일>]
    [--work <작업 폴더>] [--keep] [--keep-images]

하는 일(출력의 머리글 차례)
0. 환경을 찍고, 저장소의 지금 커밋에서 서버 이미지를 짓고(`deploy/images/docker-bake.hcl` 의
   `server` 대상), 그 위에 파생 이미지 둘을 짓는다(같은 폴더 `Dockerfile`). 하나는 `pg_dump`,
   `pg_restore`, `psql` 을 옮기고 `/backups` 를 사용자 번호 10001 의 것으로 만든 이미지이고, 하나는
   `/backups` 를 만들지 않은 대조다. 배포 파일 묶음을 `tools/release.py bundle` 로 지어 풀고 `.env`
   를 쓴다.
1. 새 볼륨의 권한. 이름 있는 새 볼륨 `backups` 가 `/backups` 에 처음 붙었을 때의 소유와 모드, 쓰기.
2. 꺼내기. `docker compose cp server:/backups/<파일> <호스트 폴더>` 를 서버가 도는 동안과 멈춘 동안.
3. 넣기. `docker compose cp`, tar 흐름을 받는 `docker cp -`, 서버 컨테이너가 없을 때, 표준 입력으로
   받아 쓰는 `docker compose run`.
4. `migrate` 가 실패하는 상태에서 `docker compose run --no-deps` 로 도는 명령.
5. 제품의 실제 표로 뜨고 되돌리기. `rag-engine migrate` 가 만든 스키마에 행을 넣고 `pg_dump -Fc` 로
   뜬 뒤 같은 서버와 빈 새 서버에 되돌린다. 깨진 덤프와 다른 접속이 있을 때도 본다.
6. 볼륨 통째 복사. 서비스를 멈추고 `postgres` 와 `data` 볼륨을 tar 로 떠서 비운 뒤 풀어 넣는다.
7. 치우기.

스택은 묶음의 `compose.yaml` 에 같은 폴더의 `compose.backups.yaml` 을 얹어 띄운다. 띄우는 서비스는
`postgres`, `migrate`, `server` 셋이다(`docker compose up -d --wait server`). 프록시, 임베딩 서버,
관리자 페이지, 작업자는 띄우지 않고 호스트 포트를 열지 않는다. 컨테이너 안에서 `pg_dump`,
`pg_restore`, `psql` 을 부르는 일은 같은 폴더의 `in_container.py` 가 한다. 이 파일이 그 글을 통째로
`python -c` 의 인자로 넘긴다(출력에는 `<in_container.py>` 로 찍는다).

결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 판정은 README 가 한다. 스택을 띄우는 일처럼 뒤의
측정이 기대는 준비가 실패하면 멈추고 종료 코드가 1 이다.

출력에서 `<프로브>` 는 이 폴더, `<저장소>` 는 저장소 루트, `<작업>` 은 작업 폴더, `<묶음>` 은 푼
묶음 폴더다. 명령과 그 출력은 `$ `, `  out| `, `  err| `, `  종료 코드 N` 으로 찍는다. 표준 출력과
표준 오류를 따로 받으므로 둘 사이의 차례는 남지 않는다. 데이터베이스 비밀번호, 계정 비밀번호, 토큰은
실행마다 새로 지은 버릴 값이고 출력에서 `***` 로 가린다.

필요한 것: Docker Engine 과 Docker Compose, 이 저장소의 `uv` 환경, 태그 `v0.1.0-rc.3`(6 이 그
릴리스의 `compose.yaml` 을 읽는다). 바깥 네트워크는 바탕 이미지와 Dockerfile 문법 이미지를 받을 때와
서버 이미지를 처음 지을 때 쓴다.

만드는 것: Docker 프로젝트 `rag-bk-probe-<무작위 8자>` 와 그 뒤에 꼬리를 붙인 프로젝트, 이미지
`rag-bk-probe/rag-engine-server:*`. 끝나면 `--keep` 이 아닌 한 그 프로젝트들만 `down -v
--remove-orphans` 로 내리고, `--keep-images` 가 아닌 한 이미지를 지운다. 작업 폴더(`--work`, 주지
않으면 시스템 임시 폴더 아래)는 `--keep` 이 아닌 한 지운다.
"""

import argparse
import difflib
import hashlib
import io
import os
import platform
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Final
from urllib.parse import urlsplit

HERE: Final = Path(__file__).resolve().parent
ROOT: Final = HERE.parents[3]
DOCKERFILE: Final = HERE / "Dockerfile"
OVERLAY: Final = HERE / "compose.backups.yaml"
HELPER: Final = HERE / "in_container.py"
NAMESPACE: Final = "rag-bk-probe"
VERSION: Final = "0.0.1-rc.1"
BASE_IMAGE: Final = f"{NAMESPACE}/rag-engine-server:{VERSION}"
WITH_DIR: Final = f"{BASE_IMAGE}-tools-dir"
NO_DIR: Final = f"{BASE_IMAGE}-tools-nodir"
PROJECT_PREFIX: Final = "rag-bk-probe-"
PG_BIN: Final = "/usr/lib/postgresql/18/bin"
LIB_DIR: Final = "/usr/lib/x86_64-linux-gnu"
BINARIES: Final = ("pg_dump", "pg_restore", "psql")
# 운영과 같은 조건. 사용자는 deploy/images/Dockerfile 의 USER, 나머지는 compose.yaml 의 read_only 와
# tmpfs 다.
PROD: Final = ("--user", "10001:10001", "--read-only", "--tmpfs", "/tmp")
DUMP: Final = "/backups/rag-probe.dump"
CUT_DUMP: Final = "/backups/rag-probe.cut.dump"
GARBAGE: Final = "/backups/not-a-dump.txt"
CUT_BYTES: Final = 40
OLD_TAG: Final = "v0.1.0-rc.3"
COMPOSE_IN_REPO: Final = "deploy/standalone/compose.yaml"
HOST_NAMES: Final = "localhost,rag.example.test"
HOLD_SECONDS: Final = 60
KILL_AFTER: Final = "COPY public.alembic_version "
MAX_LINES: Final = 60
MAX_WIDTH: Final = 300
RUN: Final = ("run", "--rm", "--no-deps", "-T")

# 이미지 안에서 경로마다 한 줄을 찍는다. 칸은 경로, 그 경로 자체의 종류, 링크를 따라간 진짜 파일,
# 바이트 수, sha256, 그 파일을 가진 패키지와 패키지의 판이다. 없는 경로는 둘째 칸이 - 다.
DESCRIBE_SH: Final = (
    'for p in "$@"; do'
    ' if [ ! -e "$p" ]; then echo "$p|-"; continue; fi;'
    ' r=$(readlink -f "$p");'
    ' pkg=$(dpkg -S "$r" 2>/dev/null | cut -d: -f1);'
    " ver=$(dpkg-query -W -f '${Version}' \"$pkg\" 2>/dev/null);"
    ' sum=$(sha256sum "$r" | cut -d" " -f1);'
    ' echo "$p|$(stat -c %F "$p")|$r|$(stat -c %s "$r")|$sum|$pkg|$ver";'
    " done"
)

# 서버 이미지의 컨테이너 안에서 /backups 의 소유와 모드, 쓰기, 루트 파일 시스템에 쓰기를 본다.
PERMISSION_SH: Final = (
    "echo uid=$(id -u) gid=$(id -g);"
    " echo backups=$(stat -c '%u:%g %a %F' /backups);"
    " if touch /backups/probe-write 2>/tmp/probe-err; then echo write=ok;"
    " else echo write=fail $(cat /tmp/probe-err); fi;"
    " if touch /usr/local/bin/probe-root 2>/dev/null; then echo root_write=ok;"
    " else echo root_write=fail; fi;"
    " ls -ln /backups"
)

# 볼륨 하나의 모양을 네 줄로 찍는다. 볼륨은 /from 에 읽기 전용으로 붙인다.
VOLUME_SH: Final = (
    "cd /from;"
    " echo root=$(stat -c '%u:%g %a' .);"
    " echo entries=$(find . | wc -l);"
    " echo meta_sha256=$(find . -printf '%u:%g %m %y %P\\n' | LC_ALL=C sort | sha256sum"
    " | cut -d' ' -f1);"
    " echo content_sha256=$(find . -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum"
    " | sha256sum | cut -d' ' -f1)"
)
EMPTY_SH: Final = "find /to -mindepth 1 -delete; echo left=$(find /to -mindepth 1 | wc -l)"

# 서버 컨테이너 안에서 서버에 요청 하나를 보낸다. 토큰은 표준 입력 한 줄로 받는다.
HTTP_PY: Final = (
    "import sys, urllib.request, urllib.error\n"
    "token = sys.stdin.readline().strip()\n"
    "headers = {'Authorization': 'Bearer ' + token, 'Host': 'localhost'}\n"
    "request = urllib.request.Request(sys.argv[1], headers=headers)\n"
    "try:\n"
    "    print('status', urllib.request.urlopen(request, timeout=20).status)\n"
    "except urllib.error.HTTPError as error:\n"
    "    print('status', error.code)\n"
)
ADMIN_URL: Final = "http://127.0.0.1:8000/api/v1/admin/groups"

GROUP_ID: Final = "019b0000-0000-7000-8000-000000000101"
SOURCE_ID: Final = "019b0000-0000-7000-8000-000000000201"
DOC_PREFIX: Final = "019b0000-0000-7000-8000-00000000030"
ID_PREFIX: Final = "019b0000-0000-7000-8000-000000000"
INDEX_VERSION_SQL: Final = (
    "(SELECT id FROM index_versions WHERE status = 'current' ORDER BY created_at LIMIT 1)"
)
VECTOR_SQL: Final = (
    "(SELECT array_agg(sin(d.generation * 1.7 + o * 2.3 + k * 0.9 + d.generation * k * 0.31)::real"
    " ORDER BY k) FROM generate_series(1, (SELECT embedding_dimensions FROM knowledge_bases"
    " WHERE is_default)) AS k)::vector"
)

# `rag-engine migrate` 가 만든 스키마에 행을 넣는다. 칸은 src/rag_engine/adapters/postgres/tables.py
# 를 읽어 적었다. @G@ 는 그룹, @S@ 는 가져오는 원천, @D@ 는 문서 id 의 앞부분, @I@ 는 그 밖의 id 의
# 앞부분, @V@ 는 지금 색인 판을 찾는 질의, @E@ 는 조각의 벡터를 짓는 식이다. 벡터의 값은 sin 으로
# 지어 행마다 다르다.
SEED_SQL: Final = """\
SET client_encoding = 'UTF8';
BEGIN;
INSERT INTO groups (id, name, description)
VALUES ('@G@', 'probe-group', '프로브가 만든 그룹');
INSERT INTO knowledge_base_groups (knowledge_base_id, group_id)
SELECT id, '@G@'::uuid FROM knowledge_bases WHERE is_default;
INSERT INTO sources (id, name, kind, connector, config, group_id, schedule, next_run_at, paused,
                     exclude_patterns, created_at)
VALUES ('@S@', 'probe-pull', 'pull', 'server_path', '{"folder": "규정"}', '@G@', '0 3 * * *',
        '2026-12-08 03:00:00+09', false, ARRAY['*.tmp', '~$*'], '2026-12-01 09:00:00+09');
INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes, content_hash,
                       blob_path, metadata, updated_at, effective_date, access_groups, status,
                       error_code, generation, deleted_at, created_at, modified_at, change_marker,
                       skip_reason)
SELECT ('@D@' || g)::uuid,
       CASE WHEN g <= 3 THEN (SELECT id FROM sources WHERE kind = 'push' ORDER BY name LIMIT 1)
            ELSE '@S@'::uuid END,
       '규정/문서-' || g || '.pdf',
       '@G@'::uuid,
       '연차휴가 규정 ' || g,
       'application/pdf',
       1000 + g,
       md5('content-' || g),
       CASE WHEN g <= 3 THEN 'blobs/' || md5('content-' || g) END,
       jsonb_build_object('부서', '인사', 'n', g),
       timestamptz '2026-12-01 09:00:00+09' + g * interval '1 hour',
       CASE WHEN g = 2 THEN date '2026-01-01' END,
       CASE WHEN g = 3 THEN ARRAY['hr', '전사'] ELSE '{}'::text[] END,
       CASE WHEN g = 5 THEN 'skipped' ELSE 'parsed' END,
       NULL,
       g,
       CASE WHEN g = 4 THEN timestamptz '2026-12-02 10:00:00+09' END,
       timestamptz '2026-12-01 08:00:00+09',
       timestamptz '2026-12-01 09:00:00+09',
       CASE WHEN g > 3 THEN 'mtime:' || g END,
       CASE WHEN g = 5 THEN 'no_text' END
  FROM generate_series(1, 5) AS g;
INSERT INTO document_contents (document_id, parser_name, parser_interface_version,
                               parser_library_version, blocks, parsed_content_hash, text_hash,
                               parsed_at)
SELECT d.id, 'pdf', '1', '0.11.10',
       jsonb_build_array(jsonb_build_object('type', 'paragraph', 'text', d.title || ' 본문')),
       md5(d.title), md5(d.title || 't'), timestamptz '2026-12-01 09:30:00+09'
  FROM documents d WHERE d.id::text LIKE '@D@%' AND d.status = 'parsed';
INSERT INTO document_index_states (document_id, index_version_id, status, chunk_count,
                                   built_content_hash, error_code, updated_at)
SELECT d.id, @V@,
       CASE WHEN d.generation = 4 THEN 'failed' ELSE 'indexed' END,
       CASE WHEN d.generation = 4 THEN 0 ELSE 4 END,
       CASE WHEN d.generation = 4 THEN NULL ELSE d.content_hash END,
       CASE WHEN d.generation = 4 THEN 'embedding_unavailable' END,
       timestamptz '2026-12-01 09:40:00+09'
  FROM documents d WHERE d.id::text LIKE '@D@%' AND d.status = 'parsed';
INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count, location,
                    embedding, keywords, source_content_hash, group_id, updated_at,
                    effective_date, access_groups)
SELECT md5('chunk-' || d.generation || '-' || o)::uuid, d.id, @V@, o,
       d.title || ' 조각 ' || o || ': 연차휴가는 입사 일 년 뒤부터 발생한다',
       20 + o, jsonb_build_object('page', o + 1), @E@,
       to_tsvector('simple', d.title || ' 연차휴가 조각 ' || o),
       d.content_hash, d.group_id, d.updated_at, d.effective_date, d.access_groups
  FROM documents d CROSS JOIN generate_series(0, 3) AS o
 WHERE d.id::text LIKE '@D@%' AND d.generation <= 3;
INSERT INTO archived_chunks (id, document_id, index_version_id, ordinal, text, token_count,
                             location, embedding, keywords, source_content_hash, group_id,
                             updated_at, effective_date, access_groups, archived_at)
SELECT md5('archived-' || o)::uuid, d.id, @V@, o,
       d.title || ' 보관 조각 ' || o, 10 + o, jsonb_build_object('page', o + 1), @E@,
       to_tsvector('simple', d.title || ' 보관 ' || o),
       d.content_hash, d.group_id, d.updated_at, d.effective_date, d.access_groups,
       timestamptz '2026-12-02 10:00:00+09'
  FROM documents d CROSS JOIN generate_series(0, 1) AS o
 WHERE d.id = '@D@4';
INSERT INTO jobs (id, kind, document_id, source_id, options, status, attempts, run_after,
                  leased_until, worker_id, raised_generation, last_error_code, request_id,
                  created_at, started_at, finished_at)
VALUES
 ('@I@401', 'index_document', '@D@1', NULL, '{}', 'succeeded', 1, '2026-12-01 09:00:00+09',
  NULL, NULL, 1, NULL, '@I@501', '2026-12-01 09:00:00+09', '2026-12-01 09:00:01+09',
  '2026-12-01 09:00:05+09'),
 ('@I@402', 'index_document', '@D@2', NULL, '{"reason": "reindex"}', 'queued', 0,
  '2026-12-01 09:10:00+09', NULL, NULL, NULL, NULL, '@I@502', '2026-12-01 09:10:00+09', NULL,
  NULL),
 ('@I@403', 'index_document', '@D@4', NULL, '{}', 'failed', 3, '2026-12-01 09:20:00+09', NULL,
  NULL, 4, 'embedding_unavailable', '@I@503', '2026-12-01 09:20:00+09',
  '2026-12-01 09:20:01+09', '2026-12-01 09:25:00+09'),
 ('@I@404', 'sync_source', NULL, '@S@', '{}', 'running', 1, '2026-12-07 03:00:00+09',
  '2026-12-07 03:10:00+09', 'worker-probe', NULL, NULL, '@I@504', '2026-12-07 03:00:00+09',
  '2026-12-07 03:00:01+09', NULL),
 ('@I@405', 'cleanup', NULL, NULL, '{}', 'succeeded', 1, '2026-12-06 04:00:00+09', NULL, NULL,
  NULL, NULL, '@I@505', '2026-12-06 04:00:00+09', '2026-12-06 04:00:01+09',
  '2026-12-06 04:00:02+09');
INSERT INTO sync_records (id, source_id, job_id, trigger, options, created_at, started_at,
                          finished_at, status, failure_code, listed, added, updated, deleted,
                          unchanged, skipped, not_accepted, failed, cancel_requested_at, processed)
VALUES
 ('@I@601', '@S@', NULL, 'schedule', '{}', '2026-12-06 03:00:00+09', '2026-12-06 03:00:01+09',
  '2026-12-06 03:00:09+09', 'succeeded', NULL, 2, 2, 0, 0, 0, '{"no_text": 1}', '{}', '{}',
  NULL, 2),
 ('@I@602', '@S@', '@I@404', 'manual', '{"full": true}', '2026-12-07 03:00:00+09',
  '2026-12-07 03:00:01+09', NULL, 'running', NULL, NULL, 0, 0, 0, 0, '{}', '{}', '{}', NULL, 1);
INSERT INTO tokens (id, name, token_hash, role, knowledge_base_ids, expires_at, revoked_at,
                    created_at)
SELECT '@I@701'::uuid, 'probe-reader', md5('probe-reader-token'), 'reader', ARRAY[id],
       timestamptz '2027-12-01 00:00:00+09', NULL, timestamptz '2026-12-01 09:00:00+09'
  FROM knowledge_bases WHERE is_default;
INSERT INTO operator_accounts (name, tier, password_hash, disabled_at, failed_attempts,
                               locked_until, created_at)
VALUES ('probe-op-1', 'admin', '$argon2id$probe-not-a-real-hash', NULL, 2, NULL,
        '2026-12-01 09:00:00+09'),
       ('probe-op-2', 'admin', NULL, NULL, 0, NULL, '2026-12-01 09:05:00+09');
INSERT INTO login_sessions (id, account_name, logged_in_at, last_refreshed_at, revoked_at)
VALUES ('@I@801', 'probe-op-1', '2026-12-07 09:00:00+09', '2026-12-07 09:20:00+09', NULL);
INSERT INTO refresh_tokens (token_hash, session_id, created_at, used_at)
VALUES (md5('probe-refresh'), '@I@801', '2026-12-07 09:20:00+09', NULL);
INSERT INTO password_links (token_hash, account_name, created_at, expires_at, used_at, revoked_at)
VALUES (md5('probe-link'), 'probe-op-2', '2026-12-01 09:05:00+09', '2026-12-02 09:05:00+09',
        NULL, NULL);
INSERT INTO login_events (occurred_at, kind, target_account, actor_account, remote_address)
VALUES ('2026-12-01 09:00:00+09', 'account_created', 'probe-op-1', 'probe-admin', NULL),
       ('2026-12-07 09:00:00+09', 'login_succeeded', 'probe-op-1', NULL, '10.0.0.5');
INSERT INTO search_timings (searched_at, total_ms, embedding_ms, sql_ms, rerank_ms)
VALUES ('2026-12-07 09:01:00+09', 120.5, 80.25, 30.125, NULL),
       ('2026-12-07 09:02:00+09', 95.0, 60.0, 20.0, 10.5),
       ('2026-12-07 09:03:00+09', 210.75, 150.5, 40.25, NULL);
COMMIT;
"""

# 덤프를 뜬 뒤에 바꾸는 것. 표 하나와 행 몇 줄을 더하고, 계정 하나를 지우고, 문서 하나의 제목을
# 바꾼다. 복원하면 모두 덤프 때의 상태로 돌아가야 한다.
AFTER_DUMP_SQL: Final = """\
SET client_encoding = 'UTF8';
BEGIN;
CREATE TABLE probe_after_dump (id integer PRIMARY KEY, note text NOT NULL);
INSERT INTO probe_after_dump VALUES (1, '덤프 뒤에 만든 표'), (2, '복원하면 없어져야 한다');
INSERT INTO search_timings (searched_at, total_ms, embedding_ms, sql_ms, rerank_ms)
VALUES ('2026-12-07 10:00:00+09', 1, 1, 1, NULL), ('2026-12-07 10:00:01+09', 2, 2, 2, NULL);
INSERT INTO login_events (occurred_at, kind, target_account, actor_account, remote_address)
VALUES ('2026-12-07 10:00:00+09', 'account_disabled', 'probe-op-2', 'probe-admin', NULL);
DELETE FROM password_links WHERE account_name = 'probe-op-2';
DELETE FROM operator_accounts WHERE name = 'probe-op-2';
UPDATE documents SET title = title || ' (덤프 뒤에 바꿈)' WHERE id = '@D@1';
COMMIT;
"""

# DROP SCHEMA public CASCADE 가 확장 vector 를 지우는지 트랜잭션 안에서 보고 되돌린다. 이어서 역할
# rag 의 권한, 데이터베이스의 주인, 확장의 설치 조건을 찍는다.
EXTENSION_SQL: Final = """\
BEGIN;
SELECT 'before_drop vector_extensions=' || count(*) FROM pg_extension WHERE extname = 'vector';
DROP SCHEMA public CASCADE;
SELECT 'after_drop vector_extensions=' || count(*) FROM pg_extension WHERE extname = 'vector';
ROLLBACK;
SELECT 'after_rollback vector_extensions=' || count(*) FROM pg_extension WHERE extname = 'vector';
SELECT 'role=' || rolname || ' rolsuper=' || rolsuper::text || ' rolcreatedb=' || rolcreatedb::text
  FROM pg_roles WHERE rolname = current_user;
SELECT 'database=' || datname || ' owner=' || datdba::regrole::text
  FROM pg_database WHERE datname = current_database();
SELECT 'extension=vector version=' || version || ' trusted=' || trusted::text
       || ' superuser=' || superuser::text
  FROM pg_available_extension_versions WHERE name = 'vector' AND installed;
"""

# 복원 명령이 볼 "이 데이터베이스의 다른 접속". 한 문장이다(psql -c 는 마지막 문장의 결과만 찍는다).
CONNECTIONS_SQL: Final = (
    "SELECT 'other_connections=' || count(*) || ' application_names=['"
    " || coalesce(string_agg(DISTINCT coalesce(nullif(application_name, ''), '(empty)'), ','), '')"
    " || '] states=[' || coalesce(string_agg(DISTINCT coalesce(state, '-'), ','), '') || ']'"
    " FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()"
)
ACTIVITY_SQL: Final = (
    "SELECT coalesce(nullif(application_name, ''), '(empty)') || '|' || coalesce(state, '-')"
    " || '|' || coalesce(wait_event_type, '-') || '|' || coalesce(wait_event, '-') || '|'"
    " || left(regexp_replace(query, '\\s+', ' ', 'g'), 60)"
    " FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()"
    " ORDER BY backend_start"
)
WAITING_LOCKS_SQL: Final = (
    "SELECT locktype || '|' || mode || '|granted=' || granted::text || '|'"
    " || coalesce(relation::regclass::text, '-') FROM pg_locks WHERE NOT granted"
)

TABLES_LABEL: Final = "표"
ROWS_LABEL: Final = "표마다 행 수와 내용의 md5(표|행 수|md5)"
SCHEMA_LABEL: Final = "pg_dump --schema-only 의 글(\\restrict 줄을 뺀 것)"
ROW_SQL: Final = (
    "SELECT '{table}' AS t, count(*)::text AS n,"
    " coalesce(md5(string_agg(x::text, E'\\n' ORDER BY x::text COLLATE \"C\")), '-') AS h"
    ' FROM public."{table}" AS x'
)
# 복원한 뒤의 상태를 처음 상태와 견주는 항목. 값은 psql -At 의 출력 그대로다.
SNAPSHOT_SQL: Final = (
    (
        "확장(이름|판|스키마)",
        "SELECT extname, extversion, extnamespace::regnamespace FROM pg_extension ORDER BY extname",
    ),
    (TABLES_LABEL, "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"),
    (
        "시퀀스(이름|last_value)",
        "SELECT sequencename, coalesce(last_value::text, '(아직 쓰지 않았다)') FROM pg_sequences"
        " WHERE schemaname = 'public' ORDER BY 1",
    ),
    (
        "색인(이름|indisvalid|정의)",
        "SELECT c.relname, i.indisvalid, pg_get_indexdef(i.indexrelid) FROM pg_index i"
        " JOIN pg_class c ON c.oid = i.indexrelid"
        " JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' ORDER BY 1",
    ),
    (
        "public 스키마(주인|권한|설명)",
        "SELECT nspowner::regrole, coalesce(nspacl::text, '(없음)'),"
        " coalesce(obj_description(oid, 'pg_namespace'), '(없음)')"
        " FROM pg_namespace WHERE nspname = 'public'",
    ),
)
DN_LABEL: Final = "\\dn+ public 의 출력"


# ------------------------------ 찍기 ------------------------------
@dataclass
class Output:
    file: IO[str] | None = None
    secrets: list[str] = field(default_factory=list)
    paths: list[tuple[str, str]] = field(default_factory=list)
    aliases: dict[str, str] = field(default_factory=dict)


OUTPUT: Final = Output()


def say(text: str = "") -> None:
    for secret in OUTPUT.secrets:
        text = text.replace(secret, "***")
    for path, name in OUTPUT.paths:
        text = text.replace(path, name)
    print(text, flush=True)
    if OUTPUT.file is not None:
        OUTPUT.file.write(text + "\n")
        OUTPUT.file.flush()


def head(text: str) -> None:
    say()
    say(f"== {text}")


def sub(text: str) -> None:
    say(f"-- {text}")


def name_path(path: Path, name: str) -> None:
    """출력에서 이 경로를 이름으로 바꿔 찍게 한다. 긴 경로가 먼저 바뀌게 차례를 맞춘다."""
    OUTPUT.paths.append((str(path), name))
    OUTPUT.paths.append((path.as_posix(), name))
    OUTPUT.paths.sort(key=lambda pair: len(pair[0]), reverse=True)


@dataclass(frozen=True)
class Ran:
    code: int
    out: str
    err: str
    seconds: float


@dataclass(frozen=True)
class FileInfo:
    path: str
    kind: str
    real: str
    size: int
    sha256: str
    package: str
    version: str


def decode(data: bytes) -> str:
    return data.decode("utf-8", "replace").replace("\r\n", "\n")


def render(argv: list[str]) -> str:
    return " ".join(OUTPUT.aliases.get(arg) or shlex.quote(arg) for arg in argv)


def call(
    argv: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdin: bytes | None = None,
    timeout: float = 600,
) -> Ran:
    """명령을 돌린다. 찍지 않는다. 표준 입력을 주지 않으면 빈 입력이다."""
    started = time.monotonic()
    done = subprocess.run(
        argv,
        cwd=cwd,
        env=env,
        input=stdin,
        stdin=subprocess.DEVNULL if stdin is None else None,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    seconds = time.monotonic() - started
    return Ran(done.returncode, decode(done.stdout), decode(done.stderr), seconds)


def say_block(mark: str, text: str) -> None:
    lines = text.splitlines()
    shown = lines
    if len(lines) > MAX_LINES:
        shown = [*lines[: MAX_LINES - 15], f"... ({len(lines) - MAX_LINES}줄 줄임)", *lines[-15:]]
    for line in shown:
        say(f"  {mark}| {line[:MAX_WIDTH]}")


def say_ran(ran: Ran, *, quiet: bool = False, hide_out: bool = False) -> None:
    if hide_out:
        say(f"  out| ({len(ran.out.splitlines())}줄. 찍지 않는다)")
    elif not quiet or ran.code != 0:
        say_block("out", ran.out)
    if not quiet or ran.code != 0:
        say_block("err", ran.err)
    say(f"  종료 코드 {ran.code} ({ran.seconds:.1f}초)")


def show(
    argv: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdin: bytes | None = None,
    note: str | None = None,
    quiet: bool = False,
    hide_out: bool = False,
    timeout: float = 600,
) -> Ran:
    """명령과 그 출력을 찍는다. `quiet` 이면 성공한 명령의 출력은 찍지 않는다. `note` 는 표준
    입력을 글자 그대로 찍지 않을 때 대신 찍는 설명이다."""
    say("$ " + render(argv))
    if note is not None:
        say(f"  stdin| ({note})")
    elif stdin is not None:
        say_block("stdin", decode(stdin))
    ran = call(argv, cwd=cwd, env=env, stdin=stdin, timeout=timeout)
    say_ran(ran, quiet=quiet, hide_out=hide_out)
    return ran


def must(ran: Ran, what: str) -> Ran:
    if ran.code != 0:
        raise SystemExit(f"{what} 이(가) 실패해 프로브를 멈춘다(종료 코드 {ran.code})")
    return ran


def dockerfile_arg(name: str) -> str:
    text = DOCKERFILE.read_text(encoding="utf-8")
    match = re.search(rf"^ARG {name}=(\S+)$", text, re.MULTILINE)
    if match is None:
        raise SystemExit(f"Dockerfile 에 ARG {name} 이 없다")
    return match.group(1)


def dockerfile_copied_libs() -> list[str]:
    """`tools` 단계가 옮기는 라이브러리의 이름. 마지막 줄(받는 폴더)은 역슬래시가 없어 들지
    않는다."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    return sorted(re.findall(rf"^\s+{re.escape(LIB_DIR)}/(\S+) \\$", text, re.MULTILINE))


def describe(
    image: str, paths: list[str], *, flags: tuple[str, ...] = ()
) -> dict[str, FileInfo | None]:
    ran = must(
        call(
            ["docker", "run", "--rm", *flags, "--entrypoint", "sh", image]
            + ["-c", DESCRIBE_SH, "sh", *paths]
        ),
        f"{image} 안의 파일 읽기",
    )
    found: dict[str, FileInfo | None] = {}
    for line in ran.out.splitlines():
        cells = line.split("|")
        if len(cells) == 7:
            found[cells[0]] = FileInfo(
                cells[0], cells[1], cells[2], int(cells[3]), cells[4], cells[5], cells[6]
            )
        else:
            found[cells[0]] = None
    return found


def image_size(image: str) -> int:
    ran = must(
        call(["docker", "image", "inspect", "--format", "{{.Size}}", image]), "이미지 크기 읽기"
    )
    return int(ran.out.strip())


def mib(size: int) -> str:
    return f"{size / 1024 / 1024:.2f}MiB"


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cell(line: str, name: str) -> str:
    """`in_container.py` 의 `sha` 가 찍은 줄에서 `이름=값` 칸의 값을 낸다."""
    for part in line.split("|"):
        if part.startswith(name + "="):
            return part.removeprefix(name + "=")
    return ""


def sha_line(ran: Ran, path: str) -> str:
    for line in ran.out.splitlines():
        if line.startswith(path + "|"):
            return line
    return ""


def value_of(ran: Ran, name: str) -> str:
    """`이름=값` 꼴의 줄에서 값을 낸다."""
    for line in ran.out.splitlines():
        if line.startswith(name + "="):
            return line.removeprefix(name + "=")
    return ""


def clean_environment() -> dict[str, str]:
    """compose 가 자기 `.env` 가 아니라 이 셸에서 값을 받지 않게 한다."""
    prefixes = ("RAG_", "POSTGRES_", "COMPOSE_", "PG")
    return {name: value for name, value in os.environ.items() if not name.startswith(prefixes)}


def fill_env(example: str, values: dict[str, str]) -> str:
    """`.env.example` 에서 이름이 같은 줄(주석 아닌 줄)의 값을 채운다."""
    lines: list[str] = []
    seen: set[str] = set()
    for line in example.splitlines():
        name, separator, _ = line.partition("=")
        if separator and name in values:
            lines.append(f"{name}={values[name]}")
            seen.add(name)
        else:
            lines.append(line)
    if seen != set(values):
        raise SystemExit(f".env.example 에 없는 칸: {sorted(set(values) - seen)}")
    return "\n".join(lines) + "\n"


def volume_lines(text: str) -> list[str]:
    """compose 파일에서 이름 있는 볼륨을 붙이는 줄(`서비스|볼륨:자리`)과 볼륨 선언을 낸다."""
    found: list[str] = []
    service = ""
    top = ""
    for line in text.splitlines():
        if re.match(r"^\w[\w-]*:", line):
            top = line.split(":", 1)[0]
        if top == "services" and (named := re.match(r"^  ([\w-]+):\s*$", line)):
            service = named.group(1)
        if top == "services" and (mount := re.match(r"^\s+- (\w[\w-]*:/\S+)\s*$", line)):
            found.append(f"{service}|{mount.group(1)}")
        if top == "volumes" and (declared := re.match(r"^  ([\w-]+):", line)):
            found.append(f"(볼륨 선언)|{declared.group(1)}")
    return found


def tar_of(name: str, data: bytes, *, owner: int, mode: int) -> bytes:
    """파일 하나를 든 tar 흐름. 머리의 소유와 모드를 준 값으로 적는다."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        info.uid = owner
        info.gid = owner
        info.mode = mode
        info.mtime = int(time.time())
        archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


@dataclass
class Background:
    process: subprocess.Popen[bytes]
    started: float


# ------------------------------ 프로브 ------------------------------
@dataclass
class Probe:
    work: Path
    main: str
    password: str
    code: str
    env: dict[str, str]
    bundle: Path = Path()
    token: str = ""
    images: dict[str, str] = field(default_factory=dict)
    summary: dict[str, str] = field(default_factory=dict)
    schema_texts: dict[str, str] = field(default_factory=dict)

    # ---------- 명령 ----------
    def project(self, suffix: str, image: str = WITH_DIR) -> str:
        name = f"{self.main}-{suffix}"
        self.images[name] = image
        return name

    def compose_argv(self, project: str, *args: str) -> list[str]:
        files = ["-f", "compose.yaml", "-f", str(OVERLAY)]
        return ["docker", "compose", "-p", project, *files, *args]

    def compose_env(self, project: str) -> dict[str, str]:
        return {**self.env, "RAG_BK_PROBE_IMAGE": self.images[project]}

    def compose(
        self,
        project: str,
        *args: str,
        stdin: bytes | None = None,
        note: str | None = None,
        quiet: bool = False,
        hide_out: bool = False,
        timeout: float = 600,
    ) -> Ran:
        return show(
            self.compose_argv(project, *args),
            cwd=self.bundle,
            env=self.compose_env(project),
            stdin=stdin,
            note=note,
            quiet=quiet,
            hide_out=hide_out,
            timeout=timeout,
        )

    def silent(self, project: str, *args: str, stdin: bytes | None = None) -> Ran:
        return call(
            self.compose_argv(project, *args),
            cwd=self.bundle,
            env=self.compose_env(project),
            stdin=stdin,
        )

    def helper_args(self, *args: str, running: bool) -> list[str]:
        """`in_container.py` 를 부르는 인자. 서버가 돌면 그 컨테이너에서, 멈췄으면 한 번 쓰고 버리는
        컨테이너에서 돈다."""
        if running:
            return ["exec", "-T", "server", "python", "-c", self.code, *args]
        return [*RUN, "--entrypoint", "python", "server", "-c", self.code, *args]

    def helper(self, project: str, *args: str, running: bool) -> Ran:
        return self.compose(project, *self.helper_args(*args, running=running))

    def pg_args(self, *, table: bool = False) -> list[str]:
        args = ["exec", "-T", "postgres", "psql", "-X", "-q", "-v", "ON_ERROR_STOP=1"]
        return [*args, "-U", "rag", "-d", "rag", *(() if table else ("-At",))]

    def pg(self, project: str, sql: str, *, note: str | None = None) -> Ran:
        """postgres 컨테이너 안의 psql 로 친다(유닉스 소켓, 역할 rag)."""
        return self.compose(project, *self.pg_args(), stdin=sql.encode(), note=note)

    def value(self, project: str, sql: str, *, table: bool = False) -> str:
        ran = self.silent(project, *self.pg_args(table=table), stdin=sql.encode())
        return ran.out.strip("\n") if ran.code == 0 else "오류: " + ran.err.strip()

    def up(self, project: str, service: str = "server") -> Ran:
        return self.compose(
            project, "up", "-d", "--wait", "--wait-timeout", "300", service, quiet=True
        )

    def ps(self, project: str) -> Ran:
        template = "{{.Service}}|{{.State}}|exit={{.ExitCode}}|health={{.Health}}"
        return self.compose(project, "ps", "-a", "--format", template)

    def down(self, project: str) -> Ran:
        return self.compose(project, "down", "-v", "--remove-orphans", quiet=True)

    def container(self, project: str, service: str) -> str:
        found = self.silent(project, "ps", "-aq", service).out.split()
        return found[0] if found else ""

    def volumes(self, project: str) -> list[str]:
        ran = show(
            ["docker", "volume", "ls", "--filter", f"name={project}_", "--format", "{{.Name}}"]
        )
        return sorted(ran.out.split())

    def start(self, project: str, *args: str) -> Background:
        """명령을 뒤에서 돌린다."""
        argv = self.compose_argv(project, *args)
        say("$ " + render(argv) + "   (뒤에서 돈다)")
        process = subprocess.Popen(
            argv,
            cwd=self.bundle,
            env=self.compose_env(project),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return Background(process, time.monotonic())

    def finish(self, background: Background, what: str, timeout: float = 300) -> Ran:
        out, err = background.process.communicate(timeout=timeout)
        seconds = time.monotonic() - background.started
        ran = Ran(background.process.returncode, decode(out), decode(err), seconds)
        say(f"뒤에서 돌던 명령({what})이 끝났다")
        say_ran(ran)
        return ran

    # ---------- 상태 견주기 ----------
    def snapshot(self, project: str, *, running: bool) -> dict[str, str]:
        taken = {label: self.value(project, sql) for label, sql in SNAPSHOT_SQL}
        tables = [name for name in taken[TABLES_LABEL].split() if not name.startswith("오류")]
        rows = "SELECT '(표가 없다)'"
        if tables:
            rows = " UNION ALL ".join(ROW_SQL.format(table=name) for name in tables) + " ORDER BY 1"
        taken[ROWS_LABEL] = self.value(project, rows)
        taken[DN_LABEL] = self.value(project, "\\dn+ public\n", table=True)
        schema = self.silent(project, *self.helper_args("schema", running=running))
        text = schema.out if schema.code == 0 else "오류: " + schema.err
        digest = hashlib.sha256(text.encode()).hexdigest()
        self.schema_texts[digest] = text
        taken[SCHEMA_LABEL] = f"sha256 {digest} / {len(text.splitlines())}줄"
        return taken

    def say_difference(self, label: str, old: str, new: str) -> None:
        if label == SCHEMA_LABEL:
            old = self.schema_texts.get(old.split()[1], old)
            new = self.schema_texts.get(new.split()[1], new)
        diff = difflib.unified_diff(
            old.splitlines(), new.splitlines(), "앞", "뒤", n=0, lineterm=""
        )
        lines = [line[:MAX_WIDTH] for line in diff]
        for line in lines[:40]:
            say("    | " + line)
        if len(lines) > 40:
            say(f"    | ... ({len(lines) - 40}줄 줄임)")

    def say_snapshot(
        self,
        title: str,
        taken: dict[str, str],
        base: dict[str, str] | None = None,
        name: str = "S0",
    ) -> list[str]:
        """상태를 찍는다. `base` 를 주면 항목마다 같은지 찍고, 다른 항목은 바뀐 줄을 찍는다. 다른
        항목의 이름을 낸다."""
        sub(title)
        changed: list[str] = []
        for label, value in taken.items():
            if base is None:
                say(f"  {label}")
                for line in value.splitlines() or ["(빈 결과)"]:
                    say("    | " + line[:MAX_WIDTH])
                continue
            same = base.get(label) == value
            say(f"  {label}: {name} 과 {'같다' if same else '다르다'}")
            if not same:
                changed.append(label)
                self.say_difference(label, base.get(label, ""), value)
        if base is not None:
            say(f"  {name} 과 다른 항목 {len(changed)}개: {', '.join(changed) or '없음'}")
        return changed

    # ---------- 0 ----------
    def stage_environment(self) -> None:
        head("0. 환경")
        say(f"잰 때: {datetime.now(UTC).astimezone().strftime('%Y-%m-%d %H:%M %z')}")
        say(f"호스트: {platform.platform()}")
        template = "client {{.Client.Version}} / engine {{.Server.Version}}"
        show(["docker", "version", "--format", template + " {{.Server.Os}}/{{.Server.Arch}}"])
        show(["docker", "compose", "version"])
        template = "{{.OperatingSystem}} / kernel {{.KernelVersion}} / storage {{.Driver}}"
        show(["docker", "info", "--format", template])
        say(f"이 실행의 Docker 프로젝트 이름: {self.main} (곁 프로젝트는 뒤에 꼬리를 붙인다)")

    def stage_images(self) -> None:
        head("0-1. 이미지를 짓는다")
        revision = must(
            show(["git", "-C", str(ROOT), "rev-parse", "HEAD"]), "커밋 읽기"
        ).out.strip()
        paths = ["deploy", "src", "pyproject.toml", "uv.lock", "README.md"]
        dirty = call(["git", "-C", str(ROOT), "status", "--porcelain", "--", *paths])
        say(
            f"이미지에 드는 경로({', '.join(paths)})에서 커밋과 다른 파일"
            f" {len(dirty.out.splitlines())}개"
        )
        bake_env = {
            **os.environ,
            "NAMESPACE": NAMESPACE,
            "TAG": VERSION,
            "VERSION": VERSION,
            "REVISION": revision,
        }
        sub(f"서버 이미지 {BASE_IMAGE} (NAMESPACE, TAG, VERSION, REVISION 은 환경 변수로 준다)")
        bake = ["docker", "buildx", "bake", "-f", "deploy/images/docker-bake.hcl", "--load"]
        must(
            show([*bake, "server"], cwd=ROOT, env=bake_env, quiet=True, timeout=1800),
            "서버 이미지 짓기",
        )
        postgres_image = dockerfile_arg("POSTGRES_IMAGE")
        if call(["docker", "image", "inspect", postgres_image]).code != 0:
            must(show(["docker", "pull", postgres_image], quiet=True, timeout=1800), "이미지 받기")
        libs = self.closure(postgres_image)
        sub("파생 이미지 둘")
        for target, image in (("with-dir", WITH_DIR), ("no-dir", NO_DIR)):
            build = ["docker", "build", "--target", target, "-t", image]
            build += ["--build-arg", f"SERVER_IMAGE={BASE_IMAGE}", "-f", str(DOCKERFILE), str(HERE)]
            must(show(build, quiet=True, timeout=1800), f"{target} 짓기")
        self.moved(postgres_image, libs)

    def closure(self, postgres_image: str) -> list[str]:
        """옮겨야 하는 라이브러리의 이름(soname)을 낸다."""
        sub("옮길 파일의 목록. 데이터베이스 이미지에서 세 실행 파일의 ldd 가 든 라이브러리마다")
        script = "; ".join(f"ldd {PG_BIN}/{name}" for name in BINARIES)
        ran = must(
            call(["docker", "run", "--rm", "--entrypoint", "sh", postgres_image, "-c", script]),
            "ldd",
        )
        needed: dict[str, str] = {}
        for line in ran.out.splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[1] == "=>":
                needed[parts[0]] = parts[2]
        sonames = sorted(needed)
        paths = [f"{LIB_DIR}/{name}" for name in sonames]
        in_db = describe(postgres_image, paths)
        in_base = describe(BASE_IMAGE, paths)
        missing: list[str] = []
        for name, path in zip(sonames, paths, strict=True):
            source = in_db[path]
            if source is None:
                say(f"  {name}: 데이터베이스 이미지의 {LIB_DIR} 에 없다(ldd 는 {needed[name]})")
                continue
            base = in_base[path]
            if base is None:
                verdict = "서버 이미지에 없다"
                missing.append(name)
            elif base.sha256 == source.sha256:
                verdict = "서버 이미지에 있다(같은 파일)"
            else:
                verdict = f"서버 이미지에 있다(다른 파일. {base.package} {base.version})"
            say(f"  {name} {source.size}바이트 {source.package} {source.version}: {verdict}")
        in_dockerfile = dockerfile_copied_libs()
        say(f"ldd 가 든 라이브러리 {len(sonames)}개 가운데 서버 이미지에 없는 것 {len(missing)}개")
        say(f"  서버 이미지에 없는 것: {' '.join(missing)}")
        say(f"  Dockerfile 이 옮기는 것 {len(in_dockerfile)}개: {' '.join(in_dockerfile)}")
        say(f"두 목록이 같은가: {sorted(missing) == in_dockerfile}")
        return missing

    def moved(self, postgres_image: str, libs: list[str]) -> None:
        sub("옮긴 파일이 원본과 같은지(경로|바이트|원본과 견준 것). 운영과 같은 조건에서 읽는다")
        lib_paths = [f"{LIB_DIR}/{name}" for name in libs]
        originals = describe(
            postgres_image, [*(f"{PG_BIN}/{name}" for name in BINARIES), *lib_paths]
        )
        copied = describe(
            WITH_DIR, [*(f"/usr/local/bin/{name}" for name in BINARIES), *lib_paths], flags=PROD
        )
        total = 0
        same_count = 0
        for source, (path, info) in zip(originals.values(), copied.items(), strict=True):
            if info is None or source is None:
                say(f"  {path}|없음")
                continue
            total += info.size
            same = info.sha256 == source.sha256
            same_count += same
            say(f"  {path}|{info.size}|{'원본과 같다' if same else '원본과 다르다'}")
        say(
            f"옮긴 파일 {len(copied)}개(원본과 같은 것 {same_count}개)의 바이트 합:"
            f" {total}({mib(total)})"
        )
        sub("이미지의 크기(docker image inspect 의 Size)")
        sizes = {image: image_size(image) for image in (BASE_IMAGE, WITH_DIR, NO_DIR)}
        for image, size in sizes.items():
            say(f"  {image} {size}바이트({mib(size)})")
        grown = sizes[WITH_DIR] - sizes[BASE_IMAGE]
        say(f"  도구를 옮기고 /backups 를 만든 이미지 - 서버 이미지 = {grown}바이트({mib(grown)})")
        self.summary["옮긴 파일 수"] = str(len(copied))
        self.summary["옮긴 파일의 바이트 합"] = f"{total}({mib(total)})"
        self.summary["이미지가 늘어난 크기"] = f"{grown}바이트({mib(grown)})"

    def stage_bundle(self) -> None:
        head("0-2. 배포 파일 묶음을 풀고 .env 를 쓴다")
        bundle = [sys.executable, "tools/release.py", "bundle", "--number", VERSION]
        built = must(
            show([*bundle, "--namespace", NAMESPACE, "--out", str(self.work)], cwd=ROOT),
            "묶음 짓기",
        )
        archive = Path(built.out.strip().splitlines()[-1])
        target = self.work / "unpacked"
        target.mkdir()
        with tarfile.open(archive) as opened:
            opened.extractall(target, filter="data")
        folders = [entry for entry in target.iterdir() if entry.is_dir()]
        if len(folders) != 1:
            raise SystemExit(f"묶음에 폴더가 하나가 아니다: {[entry.name for entry in folders]}")
        self.bundle = folders[0]
        name_path(self.bundle, "<묶음>")
        files = sorted(
            path.relative_to(self.bundle).as_posix()
            for path in self.bundle.rglob("*")
            if path.is_file()
        )
        say(f"묶음 폴더 {self.bundle.name} 의 파일 {len(files)}개: {' '.join(files)}")
        values = {
            "RAG_ENGINE_NAMESPACE": NAMESPACE,
            "RAG_ENGINE_VERSION": VERSION,
            "RAG_ALLOWED_HOSTS": HOST_NAMES,
            "POSTGRES_PASSWORD": self.password,
        }
        example = (self.bundle / ".env.example").read_text(encoding="utf-8")
        (self.bundle / ".env").write_text(fill_env(example, values), encoding="utf-8", newline="\n")
        (self.bundle / "sources").mkdir(exist_ok=True)
        say(f".env 에 채운 칸: {', '.join(values)} (비밀번호는 실행마다 새로 지은 버릴 값이다)")
        in_bundle = (self.bundle / "compose.yaml").read_bytes()
        in_repo = (ROOT / COMPOSE_IN_REPO).read_bytes().replace(b"\r\n", b"\n")
        say(f"묶음의 compose.yaml 이 저장소의 {COMPOSE_IN_REPO} 와 같은가: {in_bundle == in_repo}")
        pinned = re.search(r"^\s+image: (pgvector/\S+)$", decode(in_bundle), re.MULTILINE)
        same = pinned is not None and pinned.group(1) == dockerfile_arg("POSTGRES_IMAGE")
        say(f"compose.yaml 의 postgres 이미지가 Dockerfile 의 POSTGRES_IMAGE 와 같은가: {same}")
        sub("덧씌움 파일을 얹은 뒤의 서비스와 볼륨")
        self.images[self.main] = WITH_DIR
        self.compose(self.main, "config", "--services")
        self.compose(self.main, "config", "--volumes")

    # ---------- 1 ----------
    def permission_case(self, project: str, *, first: str) -> Ran:
        """새 프로젝트에서 볼륨을 처음 만드는 컨테이너로 /backups 를 본다. `first` 는 그 컨테이너를
        만드는 길이다(`up` 이나 `run`)."""
        say(f"볼륨을 처음 만드는 길: {first} / 이미지: {self.images[project]}")
        if first == "up":
            must(self.up(project), "스택 띄우기")
            ran = self.compose(project, "exec", "-T", "server", "sh", "-c", PERMISSION_SH)
        else:
            ran = self.compose(project, *RUN, "server", "sh", "-c", PERMISSION_SH)
        return ran

    def stage_permissions(self) -> None:
        head("1. 새 볼륨의 권한")
        cases = (
            ("가", self.main, "up", "/backups 를 만든 이미지"),
            ("나", self.project("rd"), "run", "/backups 를 만든 이미지"),
            ("다", self.project("nd", NO_DIR), "up", "/backups 를 만들지 않은 대조 이미지"),
            ("라", self.project("rn", NO_DIR), "run", "/backups 를 만들지 않은 대조 이미지"),
        )
        for mark, project, first, title in cases:
            sub(f"({mark}) {title}, 볼륨을 처음 만드는 컨테이너는 {first}")
            ran = self.permission_case(project, first=first)
            key = f"1({mark}) {title}, {first}"
            self.summary[key] = f"{value_of(ran, 'backups')} / write={value_of(ran, 'write')[:80]}"
            if first == "run":
                say("같은 프로젝트에서 한 번 더 돌려, 앞 컨테이너가 쓴 파일이 볼륨에 남았는지 본다")
                self.compose(project, *RUN, "server", "ls", "-ln", "/backups")
        sub(
            "(마) 대조 이미지로 먼저 만든 볼륨에, 이미지를 /backups 를 만든 것으로 바꿔 다시 띄운다"
        )
        swapped = self.main + "-nd"
        self.images[swapped] = WITH_DIR
        must(self.up(swapped), "이미지를 바꿔 다시 띄우기")
        ran = self.compose(swapped, "exec", "-T", "server", "sh", "-c", PERMISSION_SH)
        self.summary["1(마) 대조 이미지로 만든 볼륨에 이미지를 바꾼 뒤"] = (
            f"{value_of(ran, 'backups')} / write={value_of(ran, 'write')[:80]}"
        )
        for suffix in ("rd", "nd", "rn"):
            self.down(f"{self.main}-{suffix}")

    # ---------- 2 ----------
    def stage_copy_out(self) -> None:
        head("2. 꺼내기")
        path = "/backups/sample.bin"
        make = f"head -c 1048576 /dev/urandom > {path} && chmod 600 {path}"
        self.compose(self.main, "exec", "-T", "server", "sh", "-c", make)
        inside = cell(sha_line(self.helper(self.main, "sha", path, running=True), path), "sha256")
        for state, running in (("도는 동안", True), ("멈춘 동안", False)):
            sub(f"서버가 {state}")
            if not running:
                self.compose(self.main, "stop", "server", quiet=True)
                self.ps(self.main)
            target = self.work / ("out-running" if running else "out-stopped")
            target.mkdir()
            ran = self.compose(self.main, "cp", f"server:{path}", str(target))
            copied = target / "sample.bin"
            outside = sha256_of(copied) if copied.is_file() else "(파일이 없다)"
            say(f"  호스트로 꺼낸 파일의 sha256: {outside}")
            same = outside == inside
            say(f"서버가 {state} 꺼낸 파일의 sha256 이 컨테이너 안 값과 같은가: {same}")
            self.summary[f"2 서버가 {state} 꺼내기"] = f"종료 코드 {ran.code}, sha256 같음 {same}"
        must(self.up(self.main), "서버 다시 띄우기")

    # ---------- 3 ----------
    def stage_copy_in(self) -> None:
        head("3. 넣기")
        plain = self.work / "in-plain.bin"
        plain.write_bytes(secrets.token_bytes(300_000))
        archived = self.work / "in-archive.bin"
        archived.write_bytes(secrets.token_bytes(300_000))
        mode = oct(plain.stat().st_mode & 0o777)
        say(f"호스트의 파일 {plain.name}: 호스트({sys.platform})가 보인 모드 {mode}")
        container = self.container(self.main, "server")
        OUTPUT.aliases[container] = "<서버 컨테이너 id>"

        sub("(가) docker compose cp 로 넣는다(서버는 돌고 있다)")
        for source, flags in ((plain, ()), (archived, ("-a",))):
            ran = self.compose(self.main, "cp", *flags, str(source), "server:/backups/")
            line = sha_line(
                self.helper(self.main, "sha", f"/backups/{source.name}", running=True),
                f"/backups/{source.name}",
            )
            same = cell(line, "sha256") == sha256_of(source)
            say(f"호스트의 파일과 sha256 이 같은가: {same}")
            key = f"3(가) compose cp {' '.join(flags)}".strip()
            self.summary[key] = (
                f"종료 코드 {ran.code}, owner={cell(line, 'owner')} mode={cell(line, 'mode')}"
                f" read={cell(line, 'read')}"
            )

        sub("(나) 소유 1000, 모드 600 인 머리를 가진 tar 흐름을 docker cp - 로 넣는다")
        for name, flags in (("in-tar.bin", ()), ("in-tar-a.bin", ("-a",))):
            data = secrets.token_bytes(200_000)
            stream = tar_of(name, data, owner=1000, mode=0o600)
            ran = show(
                ["docker", "cp", *flags, "-", f"{container}:/backups/"],
                stdin=stream,
                note=f"tar 흐름 {len(stream)}바이트. 든 파일 {name}, uid=gid=1000, 모드 600",
            )
            line = sha_line(
                self.helper(self.main, "sha", f"/backups/{name}", running=True), f"/backups/{name}"
            )
            key = f"3(나) docker cp {' '.join(flags)} -".replace("  ", " ")
            self.summary[key] = (
                f"종료 코드 {ran.code}, owner={cell(line, 'owner')} mode={cell(line, 'mode')}"
                f" read={cell(line, 'read')}"
            )
        say("읽지 못한 파일의 소유를 컨테이너 안의 root 로 바꾼 뒤 다시 읽는다")
        chown = ("exec", "-T", "-u", "0", "server", "chown", "10001:10001", "/backups/in-tar.bin")
        self.compose(self.main, *chown)
        line = sha_line(
            self.helper(self.main, "sha", "/backups/in-tar.bin", running=True),
            "/backups/in-tar.bin",
        )
        self.summary["3(나) exec -u 0 chown 뒤"] = (
            f"owner={cell(line, 'owner')} read={cell(line, 'read')}"
        )

        sub("(다) 서버 컨테이너가 없는 새 프로젝트(postgres 만 띄운 상태)에서 docker compose cp")
        fresh = self.project("put")
        must(self.up(fresh, "postgres"), "postgres 띄우기")
        self.ps(fresh)
        ran = self.compose(fresh, "cp", str(plain), "server:/backups/")
        self.summary["3(다) 서버 컨테이너가 없을 때 compose cp"] = f"종료 코드 {ran.code}"
        self.volumes(fresh)
        say("덧붙여: 서버 컨테이너를 띄우지 않고 만들기만 한 뒤에 넣는다")
        self.compose(fresh, "up", "--no-start", "--no-deps", "server", quiet=True)
        self.ps(fresh)
        self.volumes(fresh)
        ran = self.compose(fresh, "cp", str(plain), "server:/backups/")
        line = sha_line(
            self.helper(fresh, "sha", f"/backups/{plain.name}", running=False),
            f"/backups/{plain.name}",
        )
        self.summary["3(다) 만들기만 한 서버 컨테이너에 compose cp"] = (
            f"종료 코드 {ran.code}, owner={cell(line, 'owner')} mode={cell(line, 'mode')}"
            f" read={cell(line, 'read')}"
        )
        self.down(fresh)

        sub("(라) docker compose run 의 표준 입력으로 받아 쓴다(아무것도 띄우지 않은 새 프로젝트)")
        piped = self.project("in")
        self.volumes(piped)
        target = "/backups/in-stdin.bin"
        write = (*RUN, "--entrypoint", "sh", "server", "-c", f"set -C; cat > {target}")
        first = secrets.token_bytes(2_000_000)
        ran = self.compose(piped, *write, stdin=first, note=f"무작위 {len(first)}바이트")
        self.volumes(piped)
        line = sha_line(self.helper(piped, "sha", target, running=False), target)
        same = cell(line, "sha256") == hashlib.sha256(first).hexdigest()
        say(f"넣은 바이트와 sha256 이 같은가: {same}")
        self.summary["3(라) run 의 표준 입력으로 넣기"] = (
            f"종료 코드 {ran.code}, owner={cell(line, 'owner')} mode={cell(line, 'mode')}"
            f" sha256 같음 {same}"
        )
        say("같은 이름으로 다른 내용을 한 번 더 넣는다")
        second = secrets.token_bytes(1_000)
        again = self.compose(piped, *write, stdin=second, note=f"무작위 {len(second)}바이트")
        after = sha_line(self.helper(piped, "sha", target, running=False), target)
        kept = cell(after, "sha256") == cell(line, "sha256")
        say(f"원래 파일이 그대로인가: {kept}")
        self.summary["3(라) 같은 이름이 이미 있을 때"] = (
            f"종료 코드 {again.code}, 원래 파일 그대로 {kept}"
        )
        self.down(piped)

    # ---------- 4 ----------
    def facts(self, container: str) -> dict[str, str]:
        """컨테이너의 환경 변수(값은 찍지 않는다), 붙은 볼륨, 그 밖의 조건을 읽는다."""
        inspect = ["docker", "inspect", "--format"]
        env_lines = call([*inspect, "{{range .Config.Env}}{{println .}}{{end}}", container])
        env = dict(line.split("=", 1) for line in env_lines.out.splitlines() if "=" in line)
        template = (
            "{{range .Mounts}}{{.Type}}|{{.Name}}|{{.Destination}}|rw={{.RW}}{{println}}{{end}}"
        )
        mounts = sorted(call([*inspect, template, container]).out.split())
        template = (
            "readonly_rootfs={{.HostConfig.ReadonlyRootfs}} user={{.Config.User}}"
            " tmpfs={{json .HostConfig.Tmpfs}} image={{.Config.Image}}"
        )
        other = call([*inspect, template, container]).out.strip()
        template = "{{range $name, $_ := .NetworkSettings.Networks}}{{println $name}}{{end}}"
        networks = sorted(call([*inspect, template, container]).out.split())
        url = urlsplit(env.get("RAG_DATABASE_URL", ""))
        facts = {f"env:{name}": value for name, value in env.items()}
        facts["mounts"] = "\n".join(mounts)
        facts["other"] = other
        facts["networks"] = " ".join(networks)
        facts["database"] = (
            f"RAG_DATABASE_URL 의 사용자 {url.username}, 호스트 {url.hostname}:{url.port},"
            f" 데이터베이스 {url.path.lstrip('/')} / RAG_DATA_DIR={env.get('RAG_DATA_DIR')}"
        )
        return facts

    def compare_facts(self, service: dict[str, str], run: dict[str, str]) -> None:
        names = sorted(name.removeprefix("env:") for name in service if name.startswith("env:"))
        run_names = sorted(name.removeprefix("env:") for name in run if name.startswith("env:"))
        say(f"  server 컨테이너의 환경 변수 이름 {len(names)}개: {' '.join(names)}")
        say(f"  run 컨테이너의 환경 변수 이름이 같은가: {names == run_names}")
        differing = [name for name in names if service[f"env:{name}"] != run.get(f"env:{name}")]
        say(f"  값이 다른 환경 변수 {len(differing)}개: {' '.join(differing) or '없음'}")
        for title, facts in (("server", service), ("run", run)):
            say(f"  {title}: {facts['database']}")
            say(f"  {title}: {facts['other']}")
            say(f"  {title}: 네트워크 {facts['networks']}")
            for line in facts["mounts"].splitlines():
                say(f"  {title}: 붙은 것 {line}")
        same = all(service[key] == run[key] for key in ("mounts", "other", "networks", "database"))
        same = same and names == run_names and not differing
        say(f"run 컨테이너의 환경 변수와 붙은 볼륨이 server 컨테이너와 같은가: {same}")
        self.summary["4 run 컨테이너가 server 컨테이너와 같은가"] = str(same)

    def stage_failed_migrate(self) -> None:
        head("4. migrate 가 실패하는 상태")
        original = self.value(self.main, "SELECT version_num FROM alembic_version")
        say(f"지금의 alembic_version: {original}")
        self.compose(self.main, "stop", "server", quiet=True)
        self.pg(self.main, "UPDATE alembic_version SET version_num = '9999_probe';\n")
        sub("스택을 띄우려 하면")
        failed = self.compose(self.main, "up", "-d", "--wait", "--wait-timeout", "300", "server")
        self.ps(self.main)
        self.compose(self.main, "logs", "--no-log-prefix", "--tail", "3", "migrate")
        self.summary["4 alembic_version 을 모르는 번호로 바꾼 뒤 up"] = f"종료 코드 {failed.code}"

        sub("(가) --no-deps 로 도는 관리 명령")
        ran = self.compose(self.main, *RUN, "server", "rag-engine", "--version")
        self.summary["4(가) run --no-deps rag-engine --version"] = f"종료 코드 {ran.code}"
        sub("(나) --no-deps 로 데이터베이스에 닿는 파이썬")
        ran = self.helper(self.main, "psycopg", running=False)
        self.summary["4(나) run --no-deps 로 select 1"] = f"종료 코드 {ran.code}"
        self.helper(self.main, "query", "SELECT version_num FROM alembic_version", running=False)
        sub("(다) --no-deps 없이 run 을 치면")
        ran = self.compose(self.main, "run", "--rm", "-T", "server", "rag-engine", "--version")
        self.summary["4(다) --no-deps 없는 run"] = f"종료 코드 {ran.code}"

        sub("(라) run 컨테이너의 환경 변수와 붙은 볼륨을 server 컨테이너와 견준다")
        name = f"{self.main}-run-inspect"
        sleep = ("run", "-d", "--no-deps", "--name", name, "--entrypoint", "sleep", "server", "120")
        self.compose(self.main, *sleep, quiet=True)
        self.compare_facts(self.facts(self.container(self.main, "server")), self.facts(name))
        self.helper(self.main, "conninfo", running=False)
        show(["docker", "rm", "-f", name], quiet=True)

        sub("(마) postgres 가 멈춰 있을 때 run --no-deps")
        self.compose(self.main, "stop", "postgres", quiet=True)
        ran = self.compose(self.main, *RUN, "server", "rag-engine", "--version")
        after = self.ps(self.main)
        started = "postgres|running" in after.out
        say(f"run --no-deps 가 postgres 를 스스로 띄웠는가: {started}")
        self.summary["4(마) postgres 가 멈췄을 때 run --no-deps"] = (
            f"종료 코드 {ran.code}, postgres 를 띄웠는가 {started}"
        )
        ran = self.helper(self.main, "psycopg", running=False)
        self.summary["4(마) postgres 가 멈췄을 때 데이터베이스에 닿는 run --no-deps"] = (
            f"종료 코드 {ran.code}"
        )
        say("--no-deps 없이 치면")
        ran = self.compose(self.main, "run", "--rm", "-T", "server", "rag-engine", "--version")
        after = self.ps(self.main)
        started = "postgres|running" in after.out
        self.summary["4(마) postgres 가 멈췄을 때 --no-deps 없는 run"] = (
            f"종료 코드 {ran.code}, postgres 를 띄웠는가 {started}"
        )

        sub("alembic_version 을 되돌리고 다시 띄운다")
        must(self.up(self.main, "postgres"), "postgres 띄우기")
        self.pg(self.main, f"UPDATE alembic_version SET version_num = '{original}';\n")
        must(self.up(self.main), "스택 다시 띄우기")
        self.ps(self.main)

    # ---------- 5 ----------
    def connections(self, when: str, *, running: bool) -> None:
        ran = self.helper(self.main, "query", CONNECTIONS_SQL, running=running)
        lines = ran.out.strip().splitlines()
        self.summary[f"5 다른 접속({when})"] = lines[-1] if lines else "?"

    def request(self, project: str, token: str) -> Ran:
        return self.compose(
            project,
            *("exec", "-T", "server", "python", "-c", HTTP_PY, ADMIN_URL),
            stdin=(token + "\n").encode(),
            note="토큰 한 줄. 찍지 않는다",
        )

    def seed(self) -> None:
        sub("행을 넣는다: 관리 명령 둘")
        account = "Aa1!" + secrets.token_hex(12)
        OUTPUT.secrets.append(account)
        self.compose(
            self.main,
            *("exec", "-T", "server", "rag-engine", "create-system-admin", "probe-admin"),
            stdin=(account + "\n").encode(),
            note="비밀번호 한 줄. 찍지 않는다",
        )
        issued = self.compose(
            self.main, "exec", "-T", "server", "rag-engine", "bootstrap-token", hide_out=True
        )
        plain = [line for line in issued.out.splitlines() if line.strip() and line[0] != "{"]
        self.token = plain[-1].strip() if plain else ""
        if self.token:
            OUTPUT.secrets.append(self.token)
        say(f"받은 토큰: {'한 줄(찍지 않는다)' if self.token else '없다'}")
        sub("서버에 데이터베이스를 쓰는 요청 하나를 보낸다(관리 API 의 그룹 목록)")
        self.request(self.main, self.token)
        self.connections("서버가 요청 하나를 받은 뒤", running=True)
        sub("행을 넣는다: SQL")
        sql = (
            SEED_SQL.replace("@G@", GROUP_ID)
            .replace("@S@", SOURCE_ID)
            .replace("@D@", DOC_PREFIX)
            .replace("@I@", ID_PREFIX)
            .replace("@V@", INDEX_VERSION_SQL)
            .replace("@E@", VECTOR_SQL)
        )
        note = f"run.py 의 SEED_SQL. {len(sql.splitlines())}줄"
        must(self.pg(self.main, sql, note=note), "행 넣기")

    def stage_tools(self) -> None:
        head("5. 제품의 실제 표로 뜨고 되돌리기")
        sub("도구(서버 컨테이너 안. 사용자 번호 10001, 읽기 전용 루트)")
        self.helper(self.main, "whoami", running=True)
        self.helper(self.main, "versions", running=True)
        for key in ("옮긴 파일 수", "옮긴 파일의 바이트 합", "이미지가 늘어난 크기"):
            say(f"{key}: {self.summary[key]} (0-1 에서 잰 값)")
        sub("서버가 막 뜬 뒤의 다른 접속(서버 컨테이너에서 역할 rag 로 본다)")
        self.connections("서버가 막 뜬 뒤", running=True)

    def stage_dump(self) -> dict[str, str]:
        self.seed()
        base = self.snapshot(self.main, running=True)
        self.say_snapshot("처음 상태 S0(덤프를 뜨기 직전)", base)
        rows = [line.split("|") for line in base[ROWS_LABEL].splitlines()]
        empty = [cells[0] for cells in rows if len(cells) == 3 and cells[1] == "0"]
        say(f"표 {len(rows)}개 가운데 행이 없는 표 {len(empty)}개: {' '.join(empty) or '없음'}")
        self.summary["5 행이 없는 표"] = " ".join(empty) or "없음"
        sub("pg_dump -Fc 로 /backups 에 뜬다(서버는 돌고 있다)")
        ran = self.helper(self.main, "dump", DUMP, running=True)
        self.summary["5 pg_dump"] = (
            f"종료 코드 {ran.code}, {cell(sha_line(ran, DUMP), 'size')}바이트"
        )
        self.helper(self.main, "list", DUMP, running=True)
        return base

    def stage_restore_same(self, base: dict[str, str]) -> None:
        sub("덤프 뒤에 바꾼다: 표 하나와 행 몇 줄을 더하고 계정 하나를 지운다")
        self.pg(self.main, AFTER_DUMP_SQL.replace("@D@", DOC_PREFIX))
        self.say_snapshot("바꾼 뒤의 상태", self.snapshot(self.main, running=True), base)
        sub("서버를 멈춘다. 멈춘 뒤의 다른 접속")
        self.compose(self.main, "stop", "server", quiet=True)
        self.connections("서버를 멈춘 뒤", running=False)
        sub("DROP SCHEMA public CASCADE 가 확장 vector 를 지우는지(트랜잭션 안에서 보고 되돌린다)")
        self.pg(self.main, EXTENSION_SQL)
        sub("복원 A: 같은 서버에 되돌린다")
        ran = self.helper(self.main, "restore", DUMP, running=False)
        changed = self.say_snapshot(
            "복원 A 뒤의 상태", self.snapshot(self.main, running=False), base
        )
        self.summary["5 복원 A"] = f"종료 코드 {ran.code}, S0 과 다른 항목 {len(changed)}개"

    def stage_broken(self, base: dict[str, str]) -> None:
        sub(f"실패 주입: 끝 {CUT_BYTES}바이트를 뗀 덤프")
        self.helper(self.main, "truncate", DUMP, CUT_DUMP, str(CUT_BYTES), running=False)
        listed = self.helper(self.main, "list", CUT_DUMP, running=False)
        nulled = self.helper(self.main, "null", CUT_DUMP, running=False)
        self.summary["5 뗀 덤프에 pg_restore --list"] = f"종료 코드 {listed.code}"
        self.summary["5 뗀 덤프에 pg_restore -f /dev/null"] = f"종료 코드 {nulled.code}"
        # 셋째는 온전한 덤프를 푸는 pg_restore 를 고른 자리에서 죽여, 가드의 RAISE 문까지 닿게 한다
        # (in_container.py 의 독스트링).
        cases = (
            ("뗀 덤프를 가드와 함께", (CUT_DUMP,)),
            ("덤프가 아닌 파일을 가드와 함께", (GARBAGE,)),
            (
                "pg_restore 를 COPY 머리 뒤에서 죽이고 가드와 함께",
                (DUMP, "--kill-after", KILL_AFTER),
            ),
            ("뗀 덤프를 가드 없이", (CUT_DUMP, "--no-guard")),
        )
        self.helper(self.main, "garbage", GARBAGE, running=False)
        for title, args in cases:
            sub(f"실패 주입: {title} 복원한다")
            ran = self.helper(self.main, "restore", *args, running=False)
            changed = self.say_snapshot(
                f"{title} 복원한 뒤의 상태", self.snapshot(self.main, running=False), base
            )
            self.summary[f"5 {title} 복원"] = (
                f"pg_restore {value_of(ran, 'pg_restore_exit')}, psql {value_of(ran, 'psql_exit')},"
                f" S0 과 다른 항목 {len(changed)}개"
            )
        sub("온전한 덤프로 다시 되돌린다")
        ran = self.helper(self.main, "restore", DUMP, running=False)
        changed = self.say_snapshot(
            "다시 되돌린 뒤의 상태", self.snapshot(self.main, running=False), base
        )
        self.summary["5 온전한 덤프로 다시 복원"] = (
            f"종료 코드 {ran.code}, S0 과 다른 항목 {len(changed)}개"
        )

    def wait_for(self, needle: str, seconds: float) -> str:
        """`pg_stat_activity` 에 그 글이 든 줄이 보일 때까지 기다린다. 마지막으로 본 글을 낸다."""
        deadline = time.monotonic() + seconds
        seen = ""
        while time.monotonic() < deadline:
            seen = self.value(self.main, ACTIVITY_SQL)
            if needle in seen:
                break
            time.sleep(0.5)
        return seen

    def stage_lock(self, base: dict[str, str]) -> None:
        sub("다른 세션이 표를 읽는 트랜잭션을 연 채일 때")
        hold = f"BEGIN; SELECT count(*) FROM documents; SELECT pg_sleep({HOLD_SECONDS}); COMMIT;"
        psql = ("postgres", "psql", "-X", "-q", "-At", "-U", "rag", "-d", "rag", "-c", hold)
        holder = self.start(self.main, "exec", "-T", "-e", "PGAPPNAME=probe-holder", *psql)
        seen = self.wait_for("probe-holder|active", 20)
        say("pg_stat_activity(application_name|state|wait_event_type|wait_event|query 의 앞)")
        for line in seen.splitlines():
            say("    | " + line)
        self.connections("다른 세션이 트랜잭션을 연 채", running=False)
        sub("lock_timeout 을 2초로 주고 복원한다")
        timed = self.helper(self.main, "restore", DUMP, "--lock-timeout", "2s", running=False)
        changed = self.say_snapshot(
            "lock_timeout 으로 끝난 뒤의 상태", self.snapshot(self.main, running=False), base
        )
        self.summary["5 다른 세션이 연 채 lock_timeout 2s 복원"] = (
            f"psql {value_of(timed, 'psql_exit')}, {value_of(timed, 'elapsed_seconds')}초,"
            f" S0 과 다른 항목 {len(changed)}개"
        )
        sub("lock_timeout 없이 복원한다")
        waiting = self.start(self.main, *self.helper_args("restore", DUMP, running=False))
        seen = self.wait_for("|Lock|", 40)
        say("기다리는 동안의 pg_stat_activity")
        for line in seen.splitlines():
            say("    | " + line)
        say("기다리는 동안의 pg_locks(받지 못한 잠금)")
        for line in self.value(self.main, WAITING_LOCKS_SQL).splitlines():
            say("    | " + line)
        waited = "|Lock|" in seen
        say(f"복원의 세션이 잠금을 기다리는 것이 보였는가: {waited}")
        done = self.finish(waiting, "lock_timeout 없는 복원")
        self.finish(holder, "표를 읽는 트랜잭션을 연 세션")
        self.summary["5 다른 세션이 연 채 lock_timeout 없는 복원"] = (
            f"잠금을 기다림 {waited}, psql {value_of(done, 'psql_exit')},"
            f" {value_of(done, 'elapsed_seconds')}초"
        )
        self.say_snapshot("그 뒤의 상태", self.snapshot(self.main, running=False), base)

    def stage_restore_new(self, base: dict[str, str]) -> None:
        sub("복원 B: 새 볼륨의 postgres 에 되돌린다(migrate 를 돌리지 않은 빈 데이터베이스)")
        target = self.work / "dump-out"
        target.mkdir()
        self.compose(self.main, "cp", f"server:{DUMP}", str(target))
        dump = (target / Path(DUMP).name).read_bytes()
        fresh = self.project("new")
        must(self.up(fresh, "postgres"), "새 postgres 띄우기")
        write = (*RUN, "--entrypoint", "sh", "server", "-c", f"set -C; cat > {DUMP}")
        self.compose(fresh, *write, stdin=dump, note=f"덤프 파일 {len(dump)}바이트")
        line = sha_line(self.helper(fresh, "sha", DUMP, running=False), DUMP)
        same = cell(line, "sha256") == hashlib.sha256(dump).hexdigest()
        say(f"새 프로젝트의 볼륨에 든 덤프가 꺼낸 파일과 같은가: {same}")
        self.ps(fresh)
        self.say_snapshot("복원 전의 상태(빈 데이터베이스)", self.snapshot(fresh, running=False))
        ran = self.helper(fresh, "restore", DUMP, running=False)
        changed = self.say_snapshot("복원 B 뒤의 상태", self.snapshot(fresh, running=False), base)
        self.summary["5 복원 B"] = f"종료 코드 {ran.code}, S0 과 다른 항목 {len(changed)}개"
        sub("복원 B 뒤에 스택을 띄운다(postgres, migrate, server)")
        up = self.compose(fresh, "up", "-d", "--wait", "--wait-timeout", "300", "server")
        after = self.ps(fresh)
        self.compose(fresh, "logs", "--no-log-prefix", "--tail", "5", "migrate")
        changed = self.say_snapshot(
            "migrate 와 server 가 뜬 뒤의 상태", self.snapshot(fresh, running=True), base
        )
        healthy = "server|running|exit=0|health=healthy" in after.out
        self.summary["5 복원 B 뒤 up"] = (
            f"종료 코드 {up.code}, server healthy {healthy}, S0 과 다른 항목 {len(changed)}개"
        )
        say("새 서버가 옛 토큰을 받는지, 첫 토큰 명령이 이미 토큰이 있다고 하는지")
        ran = self.request(fresh, self.token)
        self.summary["5 복원 B 뒤 옛 토큰으로 관리 API"] = ran.out.strip()
        ran = self.compose(
            fresh, "exec", "-T", "server", "rag-engine", "bootstrap-token", hide_out=True
        )
        self.summary["5 복원 B 뒤 bootstrap-token"] = f"종료 코드 {ran.code}"
        self.down(fresh)

    def stage_same_server_up(self, base: dict[str, str]) -> None:
        sub("복원한 같은 서버에서 스택을 다시 띄운다")
        up = self.up(self.main)
        self.ps(self.main)
        changed = self.say_snapshot(
            "다시 띄운 뒤의 상태", self.snapshot(self.main, running=True), base
        )
        ran = self.request(self.main, self.token)
        self.summary["5 복원 A 뒤 up"] = (
            f"종료 코드 {up.code}, S0 과 다른 항목 {len(changed)}개, 관리 API {ran.out.strip()}"
        )

    # ---------- 6 ----------
    def volume_shape(self, volume: str, image: str) -> str:
        mount = ["docker", "run", "--rm", "-v", f"{volume}:/from:ro", "--entrypoint", "sh"]
        return show([*mount, image, "-c", VOLUME_SH]).out.strip()

    def stage_volume_copy(self) -> None:
        head("6. 볼륨 통째 복사")
        image = dockerfile_arg("POSTGRES_IMAGE")
        OUTPUT.aliases[image] = "<데이터베이스 이미지>"
        say(f"<데이터베이스 이미지> 는 {image.split('@')[0]}@<compose.yaml 이 고정한 digest> 다")
        sub("data 볼륨에 파일을 하나 쓴다(서버 컨테이너에서)")
        blob = "/data/probe/blob.bin"
        make = f"mkdir -p /data/probe && head -c 262144 /dev/urandom > {blob}"
        self.compose(self.main, "exec", "-T", "server", "sh", "-c", make)
        before_blob = cell(
            sha_line(self.helper(self.main, "sha", blob, running=True), blob), "sha256"
        )
        sub("서버를 멈추고 상태를 적은 뒤 모든 서비스를 멈춘다")
        self.compose(self.main, "stop", "server", quiet=True)
        base = self.snapshot(self.main, running=False)
        self.say_snapshot("볼륨을 뜨기 전의 상태 S6", base)
        self.compose(self.main, "stop", quiet=True)
        self.ps(self.main)
        names = self.volumes(self.main)
        say(f"이 프로젝트의 볼륨: {' '.join(names)}")
        target = self.work / "volumes"
        target.mkdir()
        shapes: dict[str, str] = {}
        for name in ("postgres", "data"):
            volume = f"{self.main}_{name}"
            sub(f"{name} 볼륨을 뜬다")
            shapes[name] = self.volume_shape(volume, image)
            mounts = ["-v", f"{volume}:/from:ro", "-v", f"{target}:/to"]
            tar = ["--entrypoint", "tar", image, "czf", f"/to/{name}.tar.gz", "-C", "/from", "."]
            ran = show(["docker", "run", "--rm", *mounts, *tar])
            archive = target / f"{name}.tar.gz"
            size = archive.stat().st_size if archive.is_file() else -1
            say(f"  호스트에 생긴 {archive.name}: {size}바이트")
            self.summary[f"6 {name} 볼륨 뜨기"] = f"종료 코드 {ran.code}, {size}바이트"
        for name in ("postgres", "data"):
            volume = f"{self.main}_{name}"
            sub(f"{name} 볼륨을 비우고 풀어 넣는다")
            empty = ["docker", "run", "--rm", "-v", f"{volume}:/to", "--entrypoint", "sh", image]
            show([*empty, "-c", EMPTY_SH])
            mounts = ["-v", f"{volume}:/to", "-v", f"{target}:/from:ro"]
            tar = ["--entrypoint", "tar", image, "xzf", f"/from/{name}.tar.gz", "-C", "/to"]
            ran = show(["docker", "run", "--rm", *mounts, *tar])
            same = self.volume_shape(volume, image) == shapes[name]
            say(f"풀어 넣은 {name} 볼륨의 모양(소유, 모드, 파일 내용)이 뜨기 전과 같은가: {same}")
            self.summary[f"6 {name} 볼륨 풀어 넣기"] = f"종료 코드 {ran.code}, 모양 같음 {same}"
        sub("스택을 다시 띄운다")
        up = self.up(self.main)
        self.ps(self.main)
        changed = self.say_snapshot(
            "다시 띄운 뒤의 상태", self.snapshot(self.main, running=True), base, "S6"
        )
        after_blob = cell(
            sha_line(self.helper(self.main, "sha", blob, running=True), blob), "sha256"
        )
        say(f"data 볼륨의 파일이 그대로인가: {after_blob == before_blob}")
        self.summary["6 다시 띄운 뒤"] = (
            f"up 종료 코드 {up.code}, S6 과 다른 항목 {len(changed)}개,"
            f" data 의 파일 같음 {after_blob == before_blob}"
        )
        self.stage_old_compose()

    def stage_old_compose(self) -> None:
        sub(f"{OLD_TAG} 의 compose.yaml 이 적은 볼륨 이름과 붙는 자리")
        git = ["git", "-C", str(ROOT)]
        diff = show([*git, "diff", "--quiet", OLD_TAG, "HEAD", "--", COMPOSE_IN_REPO])
        old = must(call([*git, "show", f"{OLD_TAG}:{COMPOSE_IN_REPO}"]), "옛 compose.yaml 읽기")
        new = (ROOT / COMPOSE_IN_REPO).read_text(encoding="utf-8")
        old_lines = volume_lines(old.out)
        new_lines = volume_lines(new)
        say(f"  {OLD_TAG}: {' '.join(old_lines)}")
        say(f"  지금 커밋: {' '.join(new_lines)}")
        say(f"볼륨 이름과 붙는 자리가 같은가: {old_lines == new_lines}")
        self.summary[f"6 {OLD_TAG} 의 compose.yaml"] = (
            f"git diff --quiet 종료 코드 {diff.code}, 볼륨 줄 같음 {old_lines == new_lines}"
        )

    # ---------- 7 ----------
    def stage_cleanup(self, *, keep: bool, keep_images: bool) -> None:
        head("7. 치우기")
        if keep:
            say("--keep 이라 컨테이너와 볼륨과 작업 폴더를 지우지 않았다")
        else:
            if self.bundle != Path():
                for project in self.images:
                    self.down(project)
            call(["docker", "rm", "-f", f"{self.main}-run-inspect"])
            shutil.rmtree(self.work, ignore_errors=True)
        if keep_images:
            say("--keep-images 라 이미지를 지우지 않았다")
        else:
            call(["docker", "image", "rm", "-f", WITH_DIR, NO_DIR, BASE_IMAGE])
        listings = (
            ("컨테이너", ["ps", "-a", "--filter", f"name={self.main}", "--format", "{{.Names}}"]),
            ("볼륨", ["volume", "ls", "--filter", f"name={self.main}", "--format", "{{.Name}}"]),
            (
                "네트워크",
                ["network", "ls", "--filter", f"name={self.main}", "--format", "{{.Name}}"],
            ),
            ("이미지", ["image", "ls", f"{NAMESPACE}/*", "--format", "{{.Repository}}:{{.Tag}}"]),
        )
        for name, args in listings:
            left = call(["docker", *args]).out.split()
            say(f"남은 {name} {len(left)}개: {' '.join(left)}")
        say(f"작업 폴더가 남았는가: {self.work.exists()}")

    def run(self) -> None:
        self.stage_environment()
        self.stage_images()
        self.stage_bundle()
        self.stage_permissions()
        self.stage_copy_out()
        self.stage_copy_in()
        self.stage_failed_migrate()
        self.stage_tools()
        base = self.stage_dump()
        self.stage_restore_same(base)
        self.stage_broken(base)
        self.stage_lock(base)
        self.stage_restore_new(base)
        self.stage_same_server_up(base)
        self.stage_volume_copy()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    parser.add_argument("--work", type=Path, default=None, help="묶음을 풀 작업 폴더")
    parser.add_argument("--keep", action="store_true", help="끝난 뒤 만든 것을 지우지 않는다")
    parser.add_argument("--keep-images", action="store_true", help="끝난 뒤 이미지를 지우지 않는다")
    args = parser.parse_args()
    out: Path = args.out
    given: Path | None = args.work
    keep: bool = args.keep
    keep_images: bool = args.keep_images
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    suffix = secrets.token_hex(4)
    parent = Path(tempfile.gettempdir()) if given is None else given.resolve()
    work = parent / f"{PROJECT_PREFIX}{suffix}"
    work.mkdir(parents=True)
    password = secrets.token_hex(24)
    code = HELPER.read_text(encoding="utf-8")
    OUTPUT.secrets.append(password)
    OUTPUT.aliases[code] = "<in_container.py>"
    OUTPUT.aliases[HTTP_PY] = "<HTTP_PY>"
    OUTPUT.aliases[sys.executable] = "python"
    name_path(HERE, "<프로브>")
    name_path(ROOT, "<저장소>")
    name_path(work, "<작업>")
    probe = Probe(work, f"{PROJECT_PREFIX}{suffix}", password, code, clean_environment())
    finished = False
    with out.open("w", encoding="utf-8", newline="\n") as opened:
        OUTPUT.file = opened
        try:
            probe.run()
            finished = True
        finally:
            probe.stage_cleanup(keep=keep, keep_images=keep_images)
            head("간추림")
            say(f"모든 단계를 끝까지 돌았는가: {finished}")
            for label, value in probe.summary.items():
                say(f"{label}: {value}")
            OUTPUT.file = None
    return 0 if finished else 1


if __name__ == "__main__":
    sys.exit(main())
