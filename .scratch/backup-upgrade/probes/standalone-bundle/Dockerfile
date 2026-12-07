# syntax=docker/dockerfile:1
# backup-upgrade 명세의 프로브. 저장소 HEAD 에서 지은 실제 서버 이미지 위에 파생 이미지 둘을 짓는다.
# 짓고 돌리는 것은 같은 폴더의 run.py 다(실행 명령은 그 독스트링).
#
# SERVER_IMAGE 는 run.py 가 deploy/images/docker-bake.hcl 의 server 대상으로 지은 이미지의 이름이다.
# POSTGRES_IMAGE 는 deploy/standalone/compose.yaml 의 postgres 서비스가 고정한 digest 그대로다. run.py 가 이 줄과
# compose.yaml 의 줄이 같은지 찍는다.
ARG SERVER_IMAGE
ARG POSTGRES_IMAGE=pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949dfcdf308eb0cd31c950c93c14895c77f33fbedfecf1fa511ab1d4bcd2

FROM ${POSTGRES_IMAGE} AS pg

# ------------------------------ 도구를 옮긴 서버 이미지 ------------------------------
# 실행 파일 셋(pg_dump, pg_restore, psql)과, 그 셋의 ldd 가 든 라이브러리 가운데 서버 이미지에 없는 것을 옮긴다.
# 실행 파일은 /usr/bin/ 의 것(펄 스크립트 pg_wrapper 로 가는 링크)이 아니라 /usr/lib/postgresql/18/bin/ 의 것이다.
# 라이브러리는 로더가 찾는 이름(soname)으로 적는다. COPY 가 링크를 따라가 진짜 파일의 내용을 그 이름으로 둔다.
# 목록이 맞는지는 run.py 가 다시 세어 이 파일과 견준다. ldconfig 는 돌리지 않는다.
FROM ${SERVER_IMAGE} AS tools
COPY --from=pg \
    /usr/lib/postgresql/18/bin/pg_dump \
    /usr/lib/postgresql/18/bin/pg_restore \
    /usr/lib/postgresql/18/bin/psql \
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

# ------------------------------ 대조: /backups 를 만들지 않은 이미지 ------------------------------
FROM tools AS no-dir

# ------------------------------ /backups 를 사용자 번호 10001 의 것으로 만들어 둔 이미지 ------------------------------
# deploy/images/Dockerfile 이 /data 를 만드는 방법과 같다.
FROM tools AS with-dir
USER 0
RUN mkdir -p /backups \
 && chown 10001:10001 /backups
USER 10001:10001
