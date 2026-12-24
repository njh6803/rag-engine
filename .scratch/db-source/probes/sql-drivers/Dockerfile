# db-source 설계의 프로브가 데이터베이스에 붙을 때 쓰는 이미지다. 제품과 같은 파이썬 바탕 이미지에
# 드라이버를 깐다. 바탕 이미지는 run.py 가 `deploy/images/Dockerfile` 의 `PYTHON_IMAGE` 를 읽어 넘긴다.
# SQLAlchemy 와 psycopg 는 `uv.lock` 의 판이고, 나머지 넷은 2026-12-23 에 PyPI 가 내던 판이다.
# 층을 셋으로 나눠 `docker history` 가 ODBC 부품과 새 드라이버가 늘리는 크기를 따로 보이게 한다.
ARG PYTHON_IMAGE
FROM ${PYTHON_IMAGE}
RUN apt-get update \
    && apt-get install -y --no-install-recommends unixodbc odbc-postgresql tdsodbc \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --root-user-action=ignore \
    "sqlalchemy==2.1.8" "psycopg[binary]==3.3.8"
RUN pip install --no-cache-dir --root-user-action=ignore \
    "PyMySQL==1.2.4" "oracledb==26.2.0" "pymssql==2.4.8" "pyodbc==5.5.0"
COPY probe.py /probe.py
