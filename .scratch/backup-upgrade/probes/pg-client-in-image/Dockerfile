# syntax=docker/dockerfile:1
# backup-upgrade 설계의 프로브. 서버·작업자 이미지에 PostgreSQL 18 의 pg_dump 와 pg_restore 를 넣는 두 방법을
# 작은 이미지로 지어 본다. 짓고 돌리는 것은 같은 폴더의 run.py 다(실행 명령은 그 독스트링).
#
# 두 바탕 이미지는 배포가 고정한 digest 그대로다. PYTHON_IMAGE 는 deploy/images/Dockerfile 의 runtime 단계가
# 쓰는 것이고, POSTGRES_IMAGE 는 deploy/standalone/compose.yaml 의 postgres 서비스가 쓰는 것이다.
ARG PYTHON_IMAGE=python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b
ARG POSTGRES_IMAGE=pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949dfcdf308eb0cd31c950c93c14895c77f33fbedfecf1fa511ab1d4bcd2

FROM ${POSTGRES_IMAGE} AS pg

# ------------------------------ 견줄 바탕 ------------------------------
# deploy/images/Dockerfile 의 runtime 단계에서 가상 환경(/app/.venv)만 뺀 것이다. tini, uid·gid 10001 의 rag
# 사용자, 그 사용자가 가진 /data 가 같다. 크기가 얼마나 느는지는 이 이미지와 견준다.
FROM ${PYTHON_IMAGE} AS baseline
RUN apt-get update \
 && apt-get install -y --no-install-recommends tini \
 && rm -rf /var/lib/apt/lists/*
RUN groupadd --gid 10001 rag \
 && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin rag \
 && mkdir -p /data \
 && chown 10001:10001 /data
USER 10001:10001
ENTRYPOINT ["/usr/bin/tini", "--"]

# ------------------------------ 방법 가: 데이터베이스 이미지에서 옮겨 온다 ------------------------------
# 실행 파일은 데이터베이스 이미지의 /usr/bin/pg_dump 가 아니라 /usr/lib/postgresql/18/bin/ 의 것을 옮긴다.
# /usr/bin/ 의 것은 펄 스크립트(pg_wrapper)로 가는 링크다.
# 라이브러리는 soname(로더가 찾는 이름)으로 적는다. 그 이름은 데이터베이스 이미지에서 진짜 파일로 가는 링크이고,
# COPY 는 이름을 하나씩 적은 원본의 링크를 따라가 진짜 파일의 내용을 그 이름으로 둔다(run.py 가 옮긴 파일이 링크가
# 아닌 보통 파일이고 sha256 이 원본과 같은지 찍는다). 목록은 pg_dump 와 pg_restore 의 ldd 가 든 것 가운데 견줄
# 바탕에 없는 것 전부다(run.py 가 이 목록과 다시 센 목록이 같은지 찍는다). ldconfig 는 돌리지 않는다.
FROM baseline AS copy
COPY --from=pg \
    /usr/lib/postgresql/18/bin/pg_dump \
    /usr/lib/postgresql/18/bin/pg_restore \
    /usr/local/bin/
COPY --from=pg \
    /usr/lib/x86_64-linux-gnu/libpq.so.5 \
    /usr/lib/x86_64-linux-gnu/libgssapi_krb5.so.2 \
    /usr/lib/x86_64-linux-gnu/libkrb5.so.3 \
    /usr/lib/x86_64-linux-gnu/libk5crypto.so.3 \
    /usr/lib/x86_64-linux-gnu/libkrb5support.so.0 \
    /usr/lib/x86_64-linux-gnu/libcom_err.so.2 \
    /usr/lib/x86_64-linux-gnu/libkeyutils.so.1 \
    /usr/lib/x86_64-linux-gnu/libldap.so.2 \
    /usr/lib/x86_64-linux-gnu/liblber.so.2 \
    /usr/lib/x86_64-linux-gnu/libsasl2.so.2 \
    /usr/lib/x86_64-linux-gnu/

# ------------------------------ 방법 나: 바탕 이미지의 Debian 저장소에서 깐다 ------------------------------
# 받는 패키지의 판은 짓는 날의 Debian 저장소가 정한다(digest 처럼 고정되지 않는다). 그날 저장소가 보인 후보를
# /apt-policy.txt 에 남겨 run.py 가 찍는다. PGDG 저장소는 더하지 않는다.
FROM baseline AS apt
USER 0
RUN apt-get update \
 && { apt-cache policy postgresql-client postgresql-client-17 postgresql-client-18 > /apt-policy.txt 2>&1; \
      apt-cache search --names-only '^postgresql-client' > /apt-search.txt 2>&1; } \
 && apt-get install -y --no-install-recommends postgresql-client \
 && rm -rf /var/lib/apt/lists/*
USER 10001:10001
