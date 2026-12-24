# db-source 명세의 프로브가 데이터베이스에 붙을 때 쓰는 이미지다. 설계 때의 프로브(`../sql-drivers`)와
# 같은 파이썬 바탕 이미지에 같은 판의 드라이버를 깐다. 바탕 이미지는 run.py 가
# `deploy/images/Dockerfile` 의 `PYTHON_IMAGE` 를 읽어 넘긴다.
#
# - ODBC 부품(unixODBC, PostgreSQL 의 ODBC 드라이버, pyodbc)은 여기 없다. ODBC 로 붙는 대상(`odbc`,
#   `odbc-folder`)은 `Dockerfile.odbc` 의 이미지에서 돈다. 까닭은 그 파일의 머리에 있다.
# - PyPI 로 가는 길에서 TLS 를 다시 맺는 환경(클라우드 세션의 프록시)에서는 run.py 가 그 환경의 CA
#   묶음을 빌드 비밀 `ca` 로 넘긴다. 넘기지 않으면 pip 의 기본 CA 를 쓴다. 비밀은 이미지에 남지 않는다.
ARG PYTHON_IMAGE
FROM ${PYTHON_IMAGE}
RUN --mount=type=secret,id=ca,target=/run/ca.crt \
    if [ -s /run/ca.crt ]; then export PIP_CERT=/run/ca.crt; fi \
    && pip install --no-cache-dir --root-user-action=ignore \
        "sqlalchemy==2.1.8" "psycopg[binary]==3.3.8" \
        "PyMySQL==1.2.4" "oracledb==26.2.0" "pymssql==2.4.8"
COPY probe.py /probe.py
