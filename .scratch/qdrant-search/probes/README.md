# qdrant-search 프로브

검색을 Qdrant로 옮길지 정하고 옮기는 방법을 고르려고 설계 세션이 2026-12-23과 24일(UTC)에 돌린 스크립트와 그 출력이다. ADR 0045와 ADR 0008 이력 2026-12-24의 수는 여기서 나왔다. 제품 코드가 아니다. 커밋 `025004b`의 사본을 고쳐 쓴 시험용 코드로 잰 것이라, 제품 코드로 지은 뒤 다시 잰다.

**기계.** 클라우드 세션의 컨테이너다. 네 코어(Intel Xeon 2.10GHz), 메모리 15GB, Linux 6.18.44, Docker 29.10.1. PostgreSQL과 Qdrant와 재는 스크립트가 같은 기계의 코어를 나눠 썼다. 임베딩 모델은 돌리지 않았고, 실제 bge-m3가 낸 벡터는 저장소의 추론 기록(`evals/public-docs/records`)에서 읽었다.

**판정한 실행.** 저장소로 옮기기 전에 돌린 첫 실행이 판정이다. 근거 문장의 수는 모두 첫 실행의 출력에 있다. 옮기면서 경로와 서식을 고쳤으므로, 옮긴 스크립트를 2026-12-24에 다시 돌려 그대로 도는지 봤다(손으로 봤다). 늘 같은 값을 내야 하는 것(`quality/`, `reindex-failure/`, `copy-sync/same_order.py`)은 첫 실행과 같은 값이 나왔다. `quality/rank_variants_out.txt`와 `quality/qdrant_report.md`는 다시 돌린 출력으로 바꿔 두었다. 앞의 것은 첫 출력에 기준 보고서의 값을 옮겨 찍는 줄 여섯이 빠져 있었기 때문이고, 뒤의 것은 실행 시각과 커밋 칸만 다르다. 시간을 재는 것은 다시 돌리면 값이 달라지지만 결론은 같았다. 다시 돌린 값은 `speed/again_out.txt`와 `copy-sync/again_out.txt`에 있고, 근거로는 쓰지 않는다.

**셀프 리뷰 뒤에 바뀐 것.** `quality/split_words.py`는 옮긴 뒤에 지었고, 커밋한 출력이 그 스크립트의 판정한 실행이다. 그 결과로 `support/qdrant_search.py`에 질의의 낱말을 PostgreSQL로 쪼개는 단계를 더했다. 그 코드로 보고서를 다시 내니 `quality/qdrant_report.md`와 실행 시각과 커밋 칸만 달랐다(2026-12-24에 손으로 `diff`를 봤다). `speed/`와 `copy-sync/gap.py`의 시간은 그 단계가 없던 코드로 잰 값이다.

**PR 직전 리뷰 뒤에 바뀐 것.** `copy-sync/changed_midway.py`는 그때 지었고, 커밋한 출력이 그 스크립트의 판정한 실행이다. 아래 "차례"도 그때 고쳤고, 빈 컨테이너에서 밟아 봤다("차례를 밟아 본 것").

**출력을 읽을 때.** 출력과 주석의 "원본"은 PostgreSQL의 조각 표를, "사본"은 Qdrant의 검색 사본을, "질문"은 평가 세트의 질의를 뜻한다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `speed/time_search.py` | 후보를 모으는 단계(제품의 `search_candidates` 한 번)의 시간. 한 사람이 차례로 검색할 때와 여덟 사람이 쉬지 않고 검색할 때. 지금 제품, 점수 함수만 `ts_rank`로 바꾼 사본, 후보 뽑기만 Qdrant가 하는 사본을 같은 조각 102,193개에서 견준다. 질의를 임베딩하는 시간과 리랭크는 들지 않는다. 출력 `search_100k_out.txt` | ADR 0045 | 아래 "차례"의 1~5. 사본의 `src`를 PYTHONPATH로 준다 | pgvector 0.8.7, PostgreSQL 18, Qdrant 1.20.0 |
| `speed/time_parallel.py` | 같은 검색을 PostgreSQL의 프로세스 하나가 할 때와 셋이 나눠 할 때의 시간. 뒤의 것은 나누는 데 드는 비용을 0으로 적어 억지로 나누게 한 것이고 제품의 설정이 아니다. 질의 여덟 개씩의 가운데값이다. 출력 `search_100k_parallel_out.txt` | ADR 0045 | 위와 같다 | 위와 같다 |
| `speed/time_parts.py` | 제품의 검색을 벡터 쪽만, 키워드 쪽만으로 갈라 잰 시간과 키워드에 걸린 조각의 수, 벡터 색인이 정확한 상위 50개를 담는 비율. 조각의 수가 위의 둘과 조금 다르다(101,939개). 데이터베이스가 달랐기 때문이다. PostgreSQL이 일을 나눠 도는 것을 막지 않았다(아래 "손으로 본 것"). 출력 `parts_100k_out.txt` | ADR 0045 | 아래 "차례"의 1과 4 | 위와 같다. Qdrant는 쓰지 않는다 |
| `speed/build_many_chunks.py`, `speed/fill_postgres.py`, `speed/fill_qdrant.py` | 재는 것이 아니라 조각을 불려 넣는 도구다. 불리는 방법은 아래 "불린 자료" | (위 셋의 준비) | `fill_qdrant.py`는 qdrant-client가 있는 환경 | qdrant-client 1.21.0 |
| `quality/qdrant_report.md` | 저장소의 평가 도구(`tools/search_eval.py run --through fused`)를 후보 뽑기만 Qdrant가 하는 사본의 코드로 돌린 보고서. 적중률이 지금 기준 보고서와 얼마나 다른지 본다. 머리의 커밋 칸은 사본을 뜬 커밋이고 검색 코드는 시험용이다 | ADR 0045 | 아래 "차례"의 1~3 | Qdrant 1.20.0, kiwipiepy 0.24.1(모델 0.24.0) |
| `quality/rank_variants.py` | 키워드 순위의 점수 함수만 바꾸면(BM25, `ts_rank`, 길이 보정) 합친 검색의 적중률이 어떻게 되는지. 먼저 지금 제품의 방식을 다시 셈해 저장소의 기준 보고서와 같은 적중률이 나오는지 본다. MRR(맞은 조각이 몇 번째인지의 역수를 평균한 값)은 셈하는 법이 조금 달라 기준 보고서와 끝자리가 다르다. 출력 `rank_variants_out.txt` | ADR 0045 | 아래 "차례"의 1~2 | pgvector 0.8.7, PostgreSQL 18, numpy 2.5.4 |
| `quality/builtin_analyzers.py` | 같은 조각의 같은 글을 우리 Kiwi로 나눴을 때와 Qdrant에 든 분석기 둘(`multilingual`, `word`)로 나눴을 때의 적중률. 출력 `builtin_analyzers_out.txt` | ADR 0045 | 아래 "차례"의 1~3 | Qdrant 1.20.0 |
| `quality/word_numbers.py` | 서로 다른 낱말이 같은 번호(crc32)를 받는 일이 평가 세트를 색인한 키워드 열의 낱말에서 있는지. Kiwi가 나눈 낱말을 PostgreSQL이 적은 모양이다. 낱말이 더 많을 때의 쌍의 수는 잰 것이 아니라 셈한 것이다. 출력 `word_numbers_out.txt` | ADR 0045 | 아래 "차례"의 1~2 | 표준 라이브러리의 `zlib.crc32`, 파이썬 3.12.3 |
| `quality/split_words.py` | 날짜나 번호처럼 PostgreSQL이 키워드 열에 적으며 다시 쪼개는 낱말을 검색 사본에서도 찾는지. 질의의 낱말을 그대로 번호로 바꿀 때와 같은 함수로 쪼갠 뒤 바꿀 때를 지금 제품과 견준다. 평가 질의에 그런 낱말이 있는지와, 쪼개려고 PostgreSQL에 한 번 묻는 시간도 잰다. 출력 `split_words_out.txt` | ADR 0045, 기능 계획 | 아래 "차례"의 1~3. 조각을 불리기 전에 돈다 | PostgreSQL 18, Qdrant 1.20.0, kiwipiepy 0.24.1(모델 0.24.0) |
| `quality/average_length.py` | 키워드 점수에 넣는 조각의 평균 길이를 틀리게 적었을 때(절반, 두 배, 네 배, Qdrant의 기본값) 상위 5개의 적중이 몇 개의 질의에서 달라지는지. Qdrant를 부르지 않고 같은 점수 식을 파이썬으로 셈했다. 출력 `average_length_out.txt` | ADR 0045 | 아래 "차례"의 1~2 | numpy 2.5.4 |
| `copy-sync/while_editing.py` | 문서 하나를 쉬지 않고 고치는 동안 검색 넷이 그 문서를 찾는다. 조각 표를 먼저 바꾸는 차례와 Qdrant에 먼저 넣는 차례에서 찾지 못한 횟수를 센다. 출력 `while_editing_out.txt` | ADR 0045, 기능 계획 | 아래 "맞추기 시험의 차례" | Qdrant 1.20.0, PostgreSQL 18, httpx 0.28.1, psycopg 3.3.8 |
| `copy-sync/break_things.py` | 작업자 여섯이 문서 200개를 고치고 지우고 옮기는 동안 작업자를 강제로 끄고(SIGKILL) Qdrant를 8초 멈춘다. 끝난 뒤 남은 표시를 비우고 조각 표와 사본을 하나씩 견준다. 출력 `break_things_out.txt` | ADR 0045 | 위와 같다. 벡터의 숫자는 64개(`PROBE_DIMENSIONS=64`) | 위와 같다 |
| `copy-sync/changed_midway.py` | 새 조각을 Qdrant에 넣은 뒤 조각 표를 바꾸기 전에 문서의 값이 바뀌면 사본에 옛 값이 남는지. 표시의 번호만 볼 때와, 넣은 값이 조각 표에 쓴 값과 같은지도 볼 때를 견준다. 갱신일 대신 `rules.py`가 사본에 담는 그룹 칸을 바꿔 흉내 냈다. 겹치는 문서의 수는 돌릴 때마다 다르다. 출력 `changed_midway_out.txt` | ADR 0045, 기능 계획 | 위와 같다(64개) | 위와 같다 |
| `copy-sync/lose_copy.py` | 컬렉션을 통째로 잃었을 때 다시 채우는 일, 표시 없이 어긋난 것을 견줘서 찾는 일, 벡터를 넣지 않은 조각 10만 개를 견주는 시간. 출력 `lose_copy_out.txt` | ADR 0045 | 위와 같다(64개) | 위와 같다 |
| `copy-sync/refill_time.py` | 조각 10,000개(벡터의 숫자 1,024개)를 다시 채우는 시간. 프로세스 하나와 넷. 출력 `refill_time_out.txt` | ADR 0045 | 위와 같다(1,024개) | 위와 같다 |
| `copy-sync/many_collections.py` | 조각 100개씩 든 컬렉션이 열 개, 쉰 개일 때 Qdrant의 메모리(`docker stats`). 출력 `many_collections_out.txt` | ADR 0045 | 위와 같다(1,024개) | 위와 같다 |
| `copy-sync/same_order.py` | 같은 조각을 다른 차례로 넣은 사본 둘에서 키워드 검색의 점수와 순서가 같은지, 지운 조각이 점수에 남는지. 낱말을 무작위로 지어낸 자료라 동점이 많다. 출력 `same_order_out.txt` | ADR 0045 | 위와 같다 | 위와 같다 |
| `copy-sync/gap.py` | 조각 표와 사본이 어긋난 동안의 검색 결과. 문서 하나를 PostgreSQL에서만 지우거나 볼 수 없는 그룹으로 옮긴 때, PostgreSQL에만 있는 때. PostgreSQL의 변경은 모두 되돌린다. 끝의 두 줄은 조각 2,193개에서 후보를 모으는 시간이다. 출력 `gap_out.txt` | ADR 0045, 기능 계획 | 아래 "차례"의 1~3. 조각을 불리기 전에 돈다 | Qdrant 1.20.0, pgvector 0.8.7 |
| `copy-sync/rules.py`, `copy-sync/run.sh` | 재는 것이 아니라 맞추기 시험이 함께 쓰는 규칙과, 시험용 컨테이너 둘을 띄우고 내리는 도구다. 이 규칙은 표시의 번호만 보므로 `changed_midway.py`가 보인 구멍이 있다. 제품은 ADR 0045의 규칙으로 짓는다 | (`copy-sync/`에서 `gap.py`를 뺀 일곱의 준비) | Docker | |
| `container/container_check.sh` | Qdrant 컨테이너를 운영에 쓸 조건으로 띄운다. root가 아닌 사용자, 읽기 전용 루트, 권한을 모두 뺌, 비밀 키, 사용 통계 끔, 내장 화면 끔. 키가 없는 요청의 응답과, 질의의 내용이 로그에 남는지도 본다. 출력 `container_out.txt` | ADR 0045 | Docker | `qdrant/qdrant:v1.20.0-unprivileged`(digest는 출력 첫 줄) |
| `container/slow_requests_check.py` | Qdrant가 느린 질의를 적는 목록에 질의의 내용이 남는지. 컨테이너가 쓸 CPU를 0.01개로 조여 느린 질의를 만들었다. 출력 `slow_requests_out.txt` | ADR 0045 | Docker | 위와 같다 |
| `reindex-failure/trial_reindex.py` | 문서 셋을 재색인하면서 없음, 하나, 셋을 실패하게 했을 때 검색에 무엇이 남는지. 지금 코드(`before_out.txt`)와 새 규칙 둘을 더한 사본(`after_out.txt`). 단언하지 않고 찍기만 한다. 임베딩 서버는 스텁이다 | ADR 0008 이력 2026-12-24 | 시험 PostgreSQL(`compose.test.yml`), `support/make_copies.sh`, `reindex-failure/run.sh` | 커밋 `025004b`, pytest 9.2.0 |
| `reindex-failure/trial_recover.py` | 새 규칙을 더한 사본에서, 옛 조각으로 검색되던 문서를 다시 수집했을 때와 바꾸지 않은 재색인을 다시 시작했을 때. 출력 `recover_out.txt` | ADR 0008 이력 2026-12-24 | 위와 같다 | 위와 같다 |
| `reindex-failure/patch_carry.py` | 재는 것이 아니라 사본에 새 규칙 가운데 둘(옛 조각을 옮겨 담기, 성공한 문서가 없으면 바꾸지 않기)을 더하는 패치다. 이미 맞는 버전을 건너뛰는 규칙과 화면에 보이는 것은 들지 않았다. 그래서 `after_out.txt`에서도 실패가 없는 재색인이 글 여섯을 보낸다. 글자가 없어 조각 없이 성공한 문서도 성공으로 세므로 ADR 0008 이력의 규칙과 그만큼 다르다 | 기능 계획 | 커밋 `025004b`의 코드 | |
| `support/` | 임베딩 서버를 흉내 내는 서버 둘, 후보 뽑기만 Qdrant가 하는 시험용 검색 코드, 조각 표에서 사본을 채우는 도구, 사본 넷을 만드는 도구 | (위의 준비) | `recorded_tei.py`는 아래 "낱말표" | sentencepiece 0.2.3, tokenizers 0.22.2, protobuf 7.37.1, fastapi 0.168.4, uvicorn 0.58.0 |

## 불린 자료

조각 10만 개는 실제 문서가 아니라 불린 것이다. 바탕은 제품의 색인 작업이 `evals/public-docs`의 문서 46개에서 만든 조각이고, 벡터는 저장소에 기록된 실제 bge-m3의 값이다. 새 조각은 가까운 두 실제 벡터의 사이에 작은 잡음을 더해 만들고, 낱말은 두 조각의 실제 낱말을 섞는다. 주제를 열로 나눠 여러 문서에 두루 나오지 않는 낱말에는 주제마다 꼬리표를 붙인다. 질의는 주제 하나의 실제 질의다. 문서 하나에 조각 20개를 둔다. 불리지 않은 실제 문서 10만 조각에서는 재지 않았다. 문서마다 낱말이 겹치는 정도가 다르면 키워드 검색의 시간도 달라진다(어림).

불린 자료의 파일(약 1.6GB)은 커밋하지 않는다. `build_many_chunks.py`가 다시 만든다.

## 차례

저장소 루트에서 친다. 아래에서 줄여 적은 경로는 이 폴더(`.scratch/qdrant-search/probes/`) 아래의 것이다. `.sh`는 `bash <경로>`로, `.py`는 `uv run python <경로>`로 부른다(실행 권한을 주지 않은 파일이다). 다른 라이브러리가 필요한 둘은 버전까지 적은 명령을 그대로 쓴다. 주소와 비밀번호는 시험용 컨테이너의 것이고 스크립트에 고정되어 있다. 로컬 주소로 가는 요청이 프록시를 타는 환경이면 `NO_PROXY=127.0.0.1 no_proxy=127.0.0.1`을 붙인다.

1. **컨테이너와 흉내 임베딩 서버 둘.** `docker run -d --name probe-pg -e POSTGRES_USER=rag -e POSTGRES_PASSWORD=probe -e POSTGRES_DB=postgres -p 127.0.0.1:55440:5432 --shm-size 6g pgvector/pgvector:0.8.7-pg18-trixie`와 `docker run -d --name probe-qdrant -p 127.0.0.1:16333:6333 -p 127.0.0.1:16336:6334 qdrant/qdrant:v1.20.0`. 공유 메모리를 처음부터 6GB로 준다. 4의 스크립트가 벡터 색인을 지을 때 메모리를 4GB까지 쓰게 해서, 1GB로 띄우면 `could not resize shared memory segment`로 실패한다. 볼륨을 붙이지 않은 컨테이너라, 도중에 지우고 다시 띄우면 2에서 만든 데이터베이스가 사라진다. 흉내 서버 둘은 창을 따로 열어 띄워 둔다. 2와 3은 `uv run --with sentencepiece==0.2.3 --with tokenizers==0.22.2 --with protobuf==7.37.1 python .scratch/qdrant-search/probes/support/recorded_tei.py 18083 <낱말표 파일>`을 쓰고, 4는 `support/two_letter_tei.py 18084`를 쓴다.
2. **평가 세트를 색인한다.** `docker exec probe-pg createdb -U rag rag_eval_real`로 데이터베이스를 만들고 `RAG_EVAL_DATABASE_URL=postgresql://rag:probe@127.0.0.1:55440/rag_eval_real RAG_EVAL_EMBEDDING_URL=http://127.0.0.1:18083 RAG_EVAL_DATA_DIR=<빈 폴더> uv run python tools/search_eval.py index evals/public-docs`. 조각 2,193개가 나온다.
3. **사본을 만들고 Qdrant를 채운다.** `support/make_copies.sh <빈 폴더>`, 이어서 위의 데이터베이스 주소와 `RAG_QDRANT_URL=http://127.0.0.1:16333`으로 `support/fill_qdrant.py`. 보고서는 2의 환경 변수 셋과 `RAG_QDRANT_URL`을 그대로 두고 `PYTHONPATH=<사본 폴더>/qdrant/src`를 앞에 붙여 `tools/search_eval.py run evals/public-docs --through fused --out <폴더>`로 낸다.
4. **조각을 불리고 부분마다 잰다.** 데이터베이스 `rag_eval_letters`를 만들고, 임베딩 서버의 주소를 `http://127.0.0.1:18084`로, `RAG_EVAL_DATA_DIR`을 다른 빈 폴더로 바꾸고, 명령 끝에 `--records off`를 붙여 2처럼 색인한다. 조각 1,939개가 나온다. `--records off`는 저장소의 추론 기록을 읽지 않게 하는 값이다. 흉내 서버가 낸 벡터는 그 기록에 없어서, 빼면 평가 도구가 문서를 `embedding_rejected`로 실패시키고 멈춘다. `docker exec probe-pg createdb -U rag -T rag_eval_letters scale`로 복제하고, `PROBE_DATA_DIR=<자료 폴더>`로 `speed/build_many_chunks.py 100000`을 돌린다. 2에서 만든 `rag_eval_real`은 5가 쓰므로 그대로 둔다. 5가 쓰는 자료 파일 열 벌(한 벌에 조각 10,000개)도 이때 나온다. 그 뒤 `speed/time_parts.py`를 돌린다(`BUDGET=30 … <이름표> recall`, `BUDGET=25 … <이름표> search`). 옮긴 뒤에는 조각 10,000개만 더해 끝까지 도는지 봤고, 10만 개로는 다시 돌리지 않았다.
5. **같은 조각에서 지금 제품과 Qdrant를 견준다.** 4와 같은 `PROBE_DATA_DIR`로 `speed/fill_postgres.py 10`이 `rag_eval_real`을 `whole`로 복제해 조각을 더하고, `uv run --with qdrant-client==1.21.0 python .scratch/qdrant-search/probes/speed/fill_qdrant.py <현재 버전 id 16진수> <그룹 id> 10`이 3에서 채운 Qdrant에 같은 조각을 더한다(그래서 5 뒤에 3의 보고서를 다시 내려면 `support/fill_qdrant.py`부터 다시 돌린다. 섞인 채로 내니 문장형 적중률이 91.6%가 아니라 89.7%로 나왔다. 2026-12-24에 손으로 봤다). 두 id는 `rag_eval_real`에 `SELECT replace(current_index_version_id::text, '-', ''), (SELECT group_id FROM chunks LIMIT 1) FROM knowledge_bases`를 물으면 나온다. 그 뒤 `RAG_EVAL_DATABASE_URL`이 `whole`을 가리키게 하고 `speed/time_search.py`를 세 번 돌린다. 지금 제품은 `KIND=pg`, 점수 함수만 바꾼 것은 `KIND=pg PYTHONPATH=<사본 폴더>/tsrank/src`, Qdrant는 `KIND=qdrant PYTHONPATH=<사본 폴더>/qdrant/src`와 3의 `RAG_QDRANT_URL`이다(`SECONDS_EACH`는 PostgreSQL 13, Qdrant 6). `speed/time_parallel.py`는 앞의 둘로 돌린다.

**낱말표.** `recorded_tei.py`는 bge-m3와 낱말표가 같은 XLM-R의 sentencepiece 모델(5,069,051바이트, sha256 `cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865`)로 토큰을 나눈다. 받은 주소는 `https://s3.amazonaws.com/models.huggingface.co/bert/xlm-roberta-base-sentencepiece.bpe.model`이다. 이 모델로 나누면 색인한 조각의 글이 저장소의 추론 기록과 같아져 기록된 실제 벡터를 그대로 쓴다.

**차례를 밟아 본 것.** 2026-12-24에 컨테이너 둘을 지우고 위의 차례를 1부터 5까지 밟았다(손으로 봤다). 4에서는 조각을 100,000개가 아니라 10,000개만 더했고, 4와 5에서 재는 시간도 줄였다. 두 번 막혔고 그때마다 위의 글을 고쳤다. 처음에는 버전을 적지 않은 `uv run --with tokenizers`가 새로 나온 1.0.0을 깔아 `recorded_tei.py`가 뜨지 않았다. 그래서 명령에 버전을 적고 1부터 다시 했다. 그다음에는 4의 색인에 `--records off`가 빠져 있어 멈췄다. 붙이고 4부터 이어서 하니 끝까지 돌았다.

1부터 3까지 마친 데서 근거가 되는 출력도 다시 냈다. `quality/`의 여섯 가운데 넷은 커밋한 것과 글자까지 같았다. `split_words_out.txt`는 걸린 시간을 적은 줄만, `qdrant_report.md`는 실행 시각과 커밋 칸만 달랐다. `copy-sync/gap_out.txt`도 끝의 시간 두 줄만 달랐다. `reindex-failure/`의 셋은 시험 PostgreSQL로 따로 다시 돌렸고, 걸린 시간 말고는 같았다.

**맞추기 시험의 차례.** `bash .scratch/qdrant-search/probes/copy-sync/run.sh up` 뒤에 `PROBE_DATABASE_URL=postgresql://probe:probe@127.0.0.1:55433/probe PROBE_QDRANT_URL=http://127.0.0.1:16334 PROBE_QDRANT_KEY=probe-key`를 주고 하나씩 돌린다. `PROBE_DIMENSIONS`는 표에 적은 벡터의 숫자 개수다. 표와 컬렉션을 함께 쓰므로 동시에 돌리지 않는다. 끝나면 같은 스크립트를 `down`으로 부른다.

## 손으로 본 것

- **PostgreSQL이 일을 나눠 했는지.** `EXPLAIN (ANALYZE)`로 봤다. 조각 102,193개의 데이터베이스 `whole`에서는 질의 넷에 대해 제품의 검색 SQL과 키워드 쪽만의 SQL 모두 `Gather`가 없었다(2026-12-24). 그래서 `search_100k_out.txt`의 `ts_rank_cd`는 프로세스 하나로 돈 시간이다. `parts_100k_out.txt`를 낸 묶음에서는 보지 않았다. 같은 방법으로 먼저 불린 묶음(조각 101,939개)에서는 키워드 쪽이 `Workers Launched: 2`로 셋이 나눠 돌았다(2026-12-23).
- **Qdrant가 쓴 메모리와 디스크.** 조각 102,193개를 담은 뒤 `docker stats`가 597.3MiB를, `docker exec probe-qdrant du -sh /qdrant/storage`가 634M을 냈다.
- **이미지의 크기.** `docker manifest inspect -v qdrant/qdrant:v1.20.0-unprivileged`에서 linux/amd64의 층을 더하면 72,586,778바이트다(받을 때). 푼 크기는 `container/container_out.txt` 첫 줄의 276,438,664바이트다.
- **공식 파이썬 클라이언트가 끌고 오는 것.** qdrant-client 1.21.0을 설치해 그 패키지의 `METADATA`를 읽었다. `grpcio`, `httpx[http2]`, `numpy`, `portalocker`, `protobuf`, `pydantic`, `urllib3`, `certifi`가 필요하고, 라이선스는 Apache-2.0이며 `py.typed`가 들어 있다.
- **컨테이너의 사용자.** 이미지의 사용자(1000:1000)가 아닌 10001:10001로 띄우면 볼륨에 쓰지 못해(`Permission denied`) 뜨지 않았다. 읽기 전용 루트에서 `QDRANT__STORAGE__SNAPSHOTS_PATH`와 `QDRANT__STORAGE__TEMP_PATH`를 주지 않으면 스냅샷 폴더를 만들지 못해(`Read-only file system`) 뜨지 않았다. 본 명령은 `docker run --rm --read-only --cap-drop ALL -v <빈 볼륨>:/qdrant/storage qdrant/qdrant:v1.20.0-unprivileged`이고, 앞의 것은 여기에 `--user 10001:10001`과 두 값을 더했다(2026-12-24).
- **재색인과 색인의 기존 시험.** 새 규칙 둘을 더한 사본에서 `98 passed, 3 failed`였다. 실패한 셋은 지금 규칙을 그대로 단언하는 시험이다. 이름은 기능 계획(`.scratch/qdrant-search/plan.md`)에 있다.
