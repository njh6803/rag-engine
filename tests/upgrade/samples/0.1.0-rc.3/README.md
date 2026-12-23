# 업그레이드 견본 0.1.0-rc.3

`0.1.0-rc.3` 설치가 만든 데이터다. 업그레이드 시험(`tests/upgrade/test_upgrade_samples.py`)이 이 데이터를 지금 코드에 넣고 `migrate`를 돌려, 옛 데이터를 읽는지 본다. 이 릴리스에는 백업 명령이 없어서 진짜 백업 파일이 아니라 손으로 뜬 덤프다. 그래서 이 견본은 "옛 릴리스가 만든 백업 파일을 새 릴리스의 복원 명령이 읽는가"(스토리 54)를 보지 않는다. 그 길은 백업 명령이 든 첫 정식 릴리스의 견본부터 본다.

## 안에 든 것

| 파일 | 내용 |
|---|---|
| `database.dump` | 그 설치의 데이터베이스를 `pg_dump -Fc`로 뜬 파일. 역할 `rag`의 것이다. |
| `data/` | 그 설치의 파일 저장소(`RAG_DATA_DIR`) 내용. 밀어 넣는 원천의 문서 둘이 올린 원본이 `blobs/` 아래에 든다. |
| `queries.json` | 질의 넷. 질의마다 글, 그 설치의 임베딩 서버가 낸 벡터(1024차원), 그 설치가 낸 조각 셋의 차례(원천, 문서 키, 조각 글의 sha256). |
| `expectations.json` | 지금 코드가 이 데이터를 읽은 결과. `migrate`가 지식베이스마다 찍는 줄과 지식베이스의 `reindex_reasons`. |

## 데이터

- 원천 둘을 새로 만들었다(기본으로 있는 `default`, `upload`는 따로). 밀어 넣는 원천 `handbook`과, 일정(`0 3 * * *`)이 있는 가져오는 원천 `policies`(`server_path` 커넥터, 폴더 `policies`)다.
- 문서 넷이다. `handbook`에 `휴가규정.docx`와 `출장비규정.docx`, `policies`에 `보안수칙.docx`와 `복지안내.docx`. 각각 제목 하나와 문단 하나로 된 한 쪽짜리 DOCX다. 가져오는 원천의 원본은 설치의 `sources/` 폴더에 있고 데이터베이스와 파일 저장소에는 오지 않아서, `data/`에는 밀어 넣은 둘의 원본만 있다.
- 시스템 관리자 계정 `sample` 하나와 `admin` 토큰 하나. 비밀번호, 토큰, 서명 키는 견본을 만들 때 지은 버릴 값이고 어디에도 쓰지 않는다.
- 작업은 모두 끝난 상태(`succeeded` 여섯)로 떴다. 이 릴리스에는 백업 예약이 없다. 켜진 백업 예약과 대기 중인 동기화 작업은 백업 명령이 든 릴리스부터의 견본에 넣는다.
- 데이터베이스의 모양 번호(`alembic_version`)는 `0006`이다.

## 만든 방법

받은 이미지는 모두 `0.1.0-rc.3`의 `deploy/standalone/compose.yaml`이 적은 것이다.

| 이미지 | 받은 것 |
|---|---|
| `njh6803/rag-engine-server:0.1.0-rc.3` | `sha256:3f28ff89c8fd8bd5b301cd7988fa5192961c53594594c33337c0e33ad62454da` |
| `njh6803/rag-engine-worker:0.1.0-rc.3` | `sha256:f405bd3720bdec246de4138b27e912a284ea40d0e289c1e257d1948d4acfaef5` |
| `ghcr.io/huggingface/text-embeddings-inference:cpu-1.9.4` | `sha256:2538ea1c9640d3763b15af668039d24172d063b42337b0c27796fc2be180c78d` |
| `pgvector/pgvector:0.8.7-pg18-trixie` | `sha256:5895949dfcdf308eb0cd31c950c93c14895c77f33fbedfecf1fa511ab1d4bcd2` |

임베딩 모델은 `BAAI/bge-m3`이다. 덤프를 뜬 `pg_dump`는 PostgreSQL 18.6이다. 프록시와 관리자 페이지는 띄우지 않았다.

1. 태그 `v0.1.0-rc.3`의 배포 파일을 임시 폴더에 푼다(`git archive v0.1.0-rc.3 deploy/standalone`). `.env`에는 `RAG_ENGINE_NAMESPACE=njh6803`, `RAG_ENGINE_VERSION=0.1.0-rc.3`, `RAG_ALLOWED_HOSTS=localhost`, 버릴 `POSTGRES_PASSWORD`를 적는다. 서버의 8000 포트를 이 PC 안(`127.0.0.1:18000`)에만 여는 덮어쓰기 파일을 하나 둔다. 모델 폴더(`models/embedding`)에는 `BAAI/bge-m3`의 내려받은 파일을 미리 넣어 둔다.
2. 다른 설치의 볼륨을 건드리지 않게 프로젝트 이름을 따로 준다. `docker compose -p rc3sample -f compose.yaml -f override.yaml up -d --wait postgres embedding migrate server worker`.
3. 서버 컨테이너 안에서 계정과 토큰을 만든다. `rag-engine create-system-admin sample`(비밀번호는 표준 입력으로), `rag-engine bootstrap-token --name sample-token`.
4. 관리 API로 원천 둘을 만들었다(요청마다 `Authorization: Bearer <토큰>`을 단다). `POST /api/v1/admin/sources`에 밀어 넣는 원천은 `{"name": "handbook", "kind": "push"}`, 가져오는 원천은 `{"name": "policies", "kind": "pull", "connector": "server_path", "config": {"folder": "policies"}, "schedule": "0 3 * * *"}`를 보냈다. 밀어 넣는 원천의 문서 둘은 `POST /api/v1/ingest/documents`에 양식 칸 `key`(파일 이름), `source`(`handbook`), `file`로 올렸다. 가져오는 원천은 설치의 `sources/policies/`에 문서 둘을 놓고 `POST /api/v1/admin/sources/policies/sync`로 한 번 가져왔다. `GET /api/v1/admin/documents`가 네 문서 모두 `indexed`라고 할 때까지 기다렸다.
5. 질의마다 임베딩 서버에 `POST /v1/embeddings`(`{"input": [질의], "model": "BAAI/bge-m3"}`)로 벡터를 받고, `POST /api/v1/admin/search`(`{"query": 질의, "knowledge_base": <기본 지식베이스의 UUID>, "top_k": 3}`)로 그 설치가 낸 조각의 차례를 받았다. 이 호출이 받는 지식베이스는 UUID뿐이므로 `GET /api/v1/admin/knowledge-bases`에서 `is_default`가 참인 항목의 `id`를 읽어 쓴다. 이 견본을 만들 때는 이름 `default`를 보냈고, 이 버전 이후의 서버는 이름을 422로 거부한다.
6. 서버와 작업자를 멈추고 덤프와 원본을 떴다. `docker compose exec -T postgres pg_dump -Fc -U rag -d rag > database.dump`, 데이터 볼륨의 내용은 `docker run --rm -v rc3sample_data:/from:ro -v <견본 폴더>/data:/to alpine cp -a /from/. /to/`.
7. 지금 코드로 시험을 돌려 `expectations.json`에 적을 값을 읽었다.
8. 임시 설치를 내린다. `docker compose -p rc3sample -f compose.yaml -f override.yaml down -v`. 프로젝트 이름이 따로라 다른 설치의 볼륨은 지워지지 않는다. 내리지 않으면 같은 이름으로 다시 만들 때 옛 볼륨의 데이터가 섞인다.

## 이 시험이 보지 않는 것

- 배포 파일 묶음을 실제로 갈아 끼우는 단계와 리눅스 서버에서의 동작. 설치 안내를 손으로 밟아 보는 일로 남는다.
- 옛 릴리스가 만든 백업 파일을 복원 명령이 읽는지(스토리 54). 백업 명령이 든 첫 정식 릴리스의 견본부터 본다.
- 재색인이 필요하다는 알림이 뜨는 쪽. 지금 코드는 이 견본에서 재색인 까닭을 찾지 않아 `reindex_reasons`가 비어 있다. 까닭이 있을 때의 판정은 `tests/test_migrate_command.py`가 본다.

## 견본을 더하는 규칙

- 견본은 정식 릴리스마다 하나다. 출시 후보마다 더하지 않는다. 이 견본은 정식 릴리스 `0.1.0`의 견본이 들어오기 전의 첫 견본이라 출시 후보로 만들었다.
- 정식 릴리스를 낸 뒤 그 릴리스의 이미지로 견본을 만들어 다음 PR로 더한다. 옛 견본은 지우지 않는다.
- 빠뜨리면 릴리스 도구(`tools/release.py`)가 다음 릴리스 번호를 정할 때 빠진 번호를 알리고 멈춘다. `0.1.0`부터 본다.
- `expectations.json`은 그때의 코드가 그 견본을 읽은 결과다. 색인 버전의 요소(조각 나누기의 구현, 낱말 분석기, 색인의 형식)를 바꾸는 PR이 모든 견본의 이 파일을 함께 고친다. 빠뜨리면 업그레이드 시험이 빨개진다.
- 데이터베이스의 표나 칸을 바꾸는 PR이 옛 데이터를 읽지 못하게 만들면 이 시험이 병합 전에 빨개진다. 그때는 마이그레이션을 고치거나, 색인을 다시 만들어야 하는 변경이면 `expectations.json`을 고치고 업그레이드 원고를 쓴다.
