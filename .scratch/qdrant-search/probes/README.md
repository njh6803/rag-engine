# qdrant-search 프로브

검색을 Qdrant로 옮길지 정하고 옮기는 방법을 고르려고 설계 세션이 2026-12-23과 24일(UTC)에 돌린 스크립트와 그 출력이다. ADR 0046과 ADR 0008 이력 2026-12-24의 수는 여기서 나왔다. 제품 코드가 아니다. 커밋 `025004b`의 사본을 고쳐 쓴 시험용 코드로 잰 것이라, 제품 코드로 지은 뒤 다시 잰다. `deleted-source/`, `refusals/`, `retired-marks/`, `restart/`의 넷은 명세 세션이 2026-12-27에 더한 것이다. 명세(`.scratch/qdrant-search/spec.md`)가 근거로 들고, 제품의 코드를 쓰지 않는다.

**기계.** 클라우드 세션의 컨테이너다. 네 코어(Intel Xeon 2.10GHz), 메모리 15GB, Linux 6.18.44, Docker 29.10.1. PostgreSQL과 Qdrant와 재는 스크립트가 같은 기계의 코어를 나눠 썼다. 임베딩 모델은 돌리지 않았고, 실제 bge-m3가 낸 벡터는 저장소의 추론 기록(`evals/public-docs/records`)에서 읽었다. 명세 세션의 넷도 네 코어, 메모리 15GB, 같은 Linux의 컨테이너에서 돌렸고 Docker만 29.10.2였다.

**판정한 실행.** 커밋한 출력이 그 스크립트의 판정한 실행이고, 근거 문장의 수는 거기에 있다. 출력이 없는 수는 아래 "손으로 본 것"에 모았다. 출력은 세 갈래다. 첫째는 저장소로 옮기기 전에 돌린 첫 실행이다. 옮기면서 경로와 서식을 고쳤으므로 옮긴 스크립트를 2026-12-24에 다시 돌려 그대로 도는지 봤다(손으로 봤다). 늘 같은 값을 내야 하는 것(`quality/`, `reindex-failure/`)은 첫 실행과 같은 값이 나왔고, 시간을 재는 것은 값이 달라졌지만 결론은 같았다. 둘째는 옮긴 뒤에 바꿔 둔 출력이다. `quality/rank_variants_out.txt`는 첫 출력에 기준 보고서의 값을 옮겨 찍는 줄 여섯이 빠져 있어서 바꿨고, `quality/qdrant_report.md`는 실행 시각과 커밋 칸만 다르다. `quality/split_words.py`와 `copy-sync/changed_midway.py`는 옮긴 뒤 리뷰를 고치며 지은 것이다. 셋째는 바로 아래에 적은, 다시 잰 것이다.

**다시 잰 것.** [PR 256](https://github.com/njh6803/rag-engine/pull/256)의 CodeRabbit 리뷰가 재는 조건의 잘못을 짚어 2026-12-24에 스크립트를 고치고 다시 쟀다. `speed/`의 셋, `copy-sync/`의 `while_editing_out.txt`, `gap_out.txt`, `same_order_out.txt`, 그리고 `quality/average_length_out.txt`가 그때의 출력이다. 고치기 전의 출력은 그 PR의 커밋 `e596be63`에 있고 근거로 쓰지 않는다. 리뷰를 따라 고친 것은 다음과 같다.

- **무엇을 재든 같은 질의 마흔 개를 모두 돈다.** `speed/time_search.py`는 시간을 정해 두고 돌아서, 느린 쪽은 앞의 질의 몇 개만 돌고 빠른 쪽은 여러 바퀴를 돌았다. 서로 다른 질의를 견준 셈이다. 이제 한 번 잴 때 마흔 개를 저마다 같은 횟수씩 돈다. 그 횟수는 잴 것마다 다르고 출력의 줄마다 찍힌다. 조각 102,193개에서 한 사람일 때 지금 제품과 점수 함수만 바꾼 것은 한 바퀴, 흔한 낱말을 뺀 것은 세 바퀴, Qdrant는 열 바퀴이고, 여덟 사람은 그 두 배다. 느린 쪽을 적게 돌려 재는 시간을 줄인 것이고, 횟수까지 같게 하고는 재지 않았다. 조각 2,193개에서는 모두 다섯 바퀴다. 셋이 나눠 하게 시킨 때를 질의 여덟 개로 따로 재던 스크립트도 여기에 합쳤다.
- **불린 조각의 낱말과 벡터가 같은 조각에서 온다.** 앞의 `speed/build_many_chunks.py`는 둘을 서로 다른 조각에서 가져왔다.
- **부분을 재는 것도 같은 데이터베이스와 질의를 쓴다.** `speed/time_parts.py`는 조각의 수도 질의도 다른 묶음에서 쟀다.
- **시험용 검색 코드가 ADR 0046의 규칙을 따른다.** `support/qdrant_search.py`는 확인에서 조각이 빠져도 모자란 채로 답했고, 검색에 건 그룹과 갱신일 조건을 확인하지 않았다. 이제 받는 수를 늘려 다시 묻고 두 조건도 확인한다.

고치면서 이 세션이 찾은 것도 넣었다.

- **PostgreSQL이 실행 계획을 외우지 않게 한다.** `speed/time_search.py`는 몇 안 되는 연결로 같은 검색을 되풀이해서, PostgreSQL이 벡터 색인을 쓰지 않는 계획을 외워 썼다. 실제 서버에서는 대개 일어나지 않는 일이고 지금 제품이 실제보다 느리게 나온다(아래 "손으로 본 것").
- **PostgreSQL에 두고 손볼 수 있는 것을 더 쟀다.** 흔한 낱말을 찾는 조건에서 빼는 것(`RARE=1`)과 색인을 더 쓰게 하는 설정(`PAGES=1`)이다.
- **확인하는 SQL이 받은 조각만 찾는다.** `support/qdrant_search.py`가 조각 표를 모두 읽고 있던 것을 고쳤다(아래 "손으로 본 것").
- **지운 조각이 낱말의 무게에 남는지를 나눠 본다.** 앞의 `copy-sync/same_order.py`는 절반을 지운 때만 보고 남지 않는다고 했다. 적게 지우면 남는다.

`reindex-failure/run.sh`, `container/slow_requests_check.py`, `copy-sync/refill_time.py`, `copy-sync/break_things.py`가 쓰는 `rules.py`, `quality/builtin_analyzers.py`도 리뷰를 따라 고쳤다. 다시 돌리니 결론이 같아 커밋한 출력을 그대로 두었다(손으로 봤다).

**출력을 읽을 때.** 출력과 주석의 "원본"은 PostgreSQL의 조각 표를, "사본"은 Qdrant의 검색 사본을, "질문"은 평가 세트의 질의를 뜻한다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `speed/time_search.py` | 후보를 모으는 단계(제품의 `search_candidates` 한 번)의 시간. 한 사람이 차례로 검색할 때와 여덟 사람이 쉬지 않고 검색할 때. 지금 제품, 점수 함수만 `ts_rank`로 바꾼 사본, 거기에 흔한 낱말을 찾는 조건에서 뺀 것(`RARE=1`), 후보 뽑기만 Qdrant가 하는 사본을 같은 조각 102,193개와 같은 질의 마흔 개로 견준다. PostgreSQL이 색인을 더 쓰게 하는 설정(`PAGES=1`)과 검색 하나를 셋이 나눠 하게 시키는 설정(`SPLIT=1`)을 켠 때도 잰다. 둘 다 지금 제품에는 없는 설정이다. 실제로 나눴는지는 PostgreSQL이 더 띄운 프로세스의 수로 본다. 조각 2,193개(평가 세트 그대로)에서도 잰다. 질의를 임베딩하는 시간과 리랭크, 흔한 낱말을 미리 세는 시간은 들지 않는다. 출력 `search_100k_out.txt`, `search_2k_out.txt` | ADR 0046, 기능 계획 | 아래 "차례"의 1~5 | pgvector 0.8.7, PostgreSQL 18, Qdrant 1.20.0 |
| `speed/time_parts.py` | 위와 같은 조각 102,193개와 질의에서 제품의 검색을 벡터 쪽만, 키워드 쪽만으로 갈라 잰 시간. 질의의 낱말이 든 조각의 수와, 벡터 색인이 낸 50개에 정확한 상위 50개가 든 비율도 잰다. 출력 `parts_100k_out.txt` | ADR 0046 | 위와 같다 | 위와 같다. Qdrant는 쓰지 않는다 |
| `speed/build_many_chunks.py`, `speed/fill_postgres.py` | 재는 것이 아니라 조각을 불려 넣는 도구다. 불리는 방법은 아래 "불린 자료" | (위 둘의 준비) | 아래 "차례"의 1~2 | numpy 2.5.4, pgvector의 파이썬 라이브러리 0.5.1 |
| `quality/qdrant_report.md` | 저장소의 평가 도구(`tools/search_eval.py run --through fused`)를 후보 뽑기만 Qdrant가 하는 사본의 코드로 돌린 보고서. 적중률이 지금 기준 보고서와 얼마나 다른지 본다. 머리의 커밋 칸은 사본을 뜬 커밋이고 검색 코드는 시험용이다 | ADR 0046 | 아래 "차례"의 1~3 | Qdrant 1.20.0, kiwipiepy 0.24.1(모델 0.24.0) |
| `quality/rank_variants.py` | 키워드 순위의 점수 함수만 바꾸면(BM25, `ts_rank`, 길이 보정) 합친 검색의 적중률이 어떻게 되는지. 먼저 지금 제품의 방식을 다시 셈해 저장소의 기준 보고서와 같은 적중률이 나오는지 본다. MRR(맞은 조각이 몇 번째인지의 역수를 평균한 값)은 셈하는 법이 조금 달라 기준 보고서와 끝자리가 다르다. 출력 `rank_variants_out.txt` | ADR 0046 | 아래 "차례"의 1~2 | pgvector 0.8.7, PostgreSQL 18, numpy 2.5.4 |
| `quality/builtin_analyzers.py` | 같은 조각의 같은 글을 우리 Kiwi로 나눴을 때와 Qdrant에 든 분석기 둘(`multilingual`, `word`)로 나눴을 때의 적중률. 출력 `builtin_analyzers_out.txt` | ADR 0046 | 아래 "차례"의 1~3 | Qdrant 1.20.0 |
| `quality/word_numbers.py` | 서로 다른 낱말이 같은 번호(crc32)를 받는 일이 평가 세트를 색인한 키워드 열의 낱말에서 있는지. Kiwi가 나눈 낱말을 PostgreSQL이 적은 모양이다. 낱말이 더 많을 때의 쌍의 수는 잰 것이 아니라 셈한 것이다. 출력 `word_numbers_out.txt` | ADR 0046 | 아래 "차례"의 1~2 | 표준 라이브러리의 `zlib.crc32`, 파이썬 3.12.3 |
| `quality/split_words.py` | 날짜나 번호처럼 PostgreSQL이 키워드 열에 적으며 다시 쪼개는 낱말을 검색 사본에서도 찾는지. 질의의 낱말을 그대로 번호로 바꿀 때와 같은 함수로 쪼갠 뒤 바꿀 때를 지금 제품과 견준다. 평가 질의에 그런 낱말이 있는지와, 쪼개려고 PostgreSQL에 한 번 묻는 시간도 잰다. 출력 `split_words_out.txt` | ADR 0046, 기능 계획 | 아래 "차례"의 1~3. 조각을 불리기 전에 돈다 | PostgreSQL 18, Qdrant 1.20.0, kiwipiepy 0.24.1(모델 0.24.0) |
| `quality/average_length.py` | 키워드 점수에 넣는 조각의 평균 길이를 틀리게 적었을 때(절반, 두 배, 네 배, Qdrant의 기본값)의 적중률과, 상위 5개 안에 정답이 들었는지가 달라지는 질의의 수. 상위 5개의 순서나 정답이 아닌 조각이 바뀐 것은 세지 않는다. Qdrant를 부르지 않고 같은 점수 식을 파이썬으로 셈했다. 출력 `average_length_out.txt` | ADR 0046 | 아래 "차례"의 1~2 | numpy 2.5.4 |
| `copy-sync/while_editing.py` | 문서 하나를 쉬지 않고 고치는 동안 검색하는 쪽 넷이 그 문서를 찾는다. 조각이 여섯인 문서와 120개인 문서로 돌린다. 뒤의 것은 검색 한 번이 받는 50개보다 많다. 조각 표를 먼저 바꾸는 차례, Qdrant에 먼저 넣는 차례, 거기에 같은 수로 한 번 더 찾기를 더한 것, 받는 수를 늘려 다시 찾기를 더한 것에서 문서를 찾지 못한 횟수와 조각이 모자란 횟수를 센다. 출력 `while_editing_out.txt` | ADR 0046, 기능 계획 | 아래 "맞추기 시험의 차례". 벡터의 숫자는 1,024개(`PROBE_DIMENSIONS=1024`) | Qdrant 1.20.0, PostgreSQL 18, httpx 0.28.1, psycopg 3.3.8 |
| `copy-sync/break_things.py` | 작업자 여섯이 문서 200개를 고치고 지우고 옮기는 동안 작업자를 강제로 끄고(SIGKILL) Qdrant를 8초 멈춘다. 끝난 뒤 남은 표시를 비우고 조각 표와 사본을 하나씩 견준다. 출력 `break_things_out.txt` | ADR 0046 | 위와 같다. 벡터의 숫자는 64개(`PROBE_DIMENSIONS=64`) | 위와 같다 |
| `copy-sync/changed_midway.py` | 새 조각을 Qdrant에 넣은 뒤 조각 표를 바꾸기 전에 문서의 값이 바뀌면 사본에 옛 값이 남는지. 표시의 번호만 볼 때와, 넣은 값이 조각 표에 쓴 값과 같은지도 볼 때를 견준다. 갱신일 대신 `rules.py`가 사본에 담는 그룹 칸을 바꿔 흉내 냈다. 겹치는 문서의 수는 돌릴 때마다 다르다. 출력 `changed_midway_out.txt` | ADR 0046, 기능 계획 | 위와 같다(64개) | 위와 같다 |
| `copy-sync/lose_copy.py` | 컬렉션을 통째로 잃었을 때 다시 채우는 일, 표시 없이 어긋난 것을 견줘서 찾는 일, 벡터를 넣지 않은 조각 10만 개를 견주는 시간. 출력 `lose_copy_out.txt` | ADR 0046 | 위와 같다(64개) | 위와 같다 |
| `copy-sync/refill_time.py` | 조각 10,000개(벡터의 숫자 1,024개)를 다시 채우는 시간. 프로세스 하나와 넷. 출력 `refill_time_out.txt` | ADR 0046 | 위와 같다(1,024개) | 위와 같다 |
| `copy-sync/many_collections.py` | 조각 100개씩 든 컬렉션이 열 개, 쉰 개일 때 Qdrant의 메모리(`docker stats`). 출력 `many_collections_out.txt` | ADR 0046 | 위와 같다(1,024개) | 위와 같다 |
| `copy-sync/same_order.py` | 같은 조각을 다른 차례로 넣은 사본 둘에서 키워드 검색의 점수와 순서가 같은지. 그리고 조각의 5, 15, 25, 50%를 지운 사본에서 낱말의 무게가 남은 조각만 센 값으로 바뀌는지와 그때까지 걸린 시간(40초까지 지켜본다). 낱말을 무작위로 지어낸 자료라 동점이 많다. 벡터는 넣지 않는다. 출력 `same_order_out.txt` | ADR 0046 | 아래 "맞추기 시험의 차례" | 위와 같다 |
| `copy-sync/gap.py` | 조각 표와 사본이 어긋난 동안의 검색 결과. 문서 하나를 PostgreSQL에서만 지우거나, 볼 수 없는 그룹으로 옮기거나, 갱신일을 검색에 건 조건 밖으로 옮긴 때와, PostgreSQL에만 있는 때. PostgreSQL의 변경은 모두 되돌린다. 사본에서는 문서 하나를 지웠다가 다시 넣는다. 출력 `gap_out.txt` | ADR 0046, 기능 계획 | 아래 "차례"의 1~3. 조각을 불리기 전에 돈다 | Qdrant 1.20.0, pgvector 0.8.7 |
| `copy-sync/rules.py`, `copy-sync/run.sh` | 재는 것이 아니라 맞추기 시험이 함께 쓰는 규칙과, 시험용 컨테이너 둘을 띄우고 내리는 도구다. 이 규칙은 표시의 번호만 보므로 `changed_midway.py`가 보인 구멍이 있다. 제품은 ADR 0046의 규칙으로 짓는다 | (`copy-sync/`에서 `gap.py`를 뺀 일곱의 준비) | Docker | |
| `container/container_check.sh` | Qdrant 컨테이너를 운영에 쓸 조건으로 띄운다. root가 아닌 사용자, 읽기 전용 루트, 권한을 모두 뺌, 비밀 키, 사용 통계 끔, 내장 화면 끔. 키가 없는 요청의 응답과, 질의의 내용이 로그에 남는지도 본다. 출력 `container_out.txt` | ADR 0046 | Docker | `qdrant/qdrant:v1.20.0-unprivileged`(digest는 출력 첫 줄) |
| `container/slow_requests_check.py` | Qdrant가 느린 질의를 적는 목록에 질의의 내용이 남는지. 컨테이너가 쓸 CPU를 0.01개로 조여 느린 질의를 만들었다. 출력 `slow_requests_out.txt` | ADR 0046 | Docker | 위와 같다 |
| `deleted-source/deleted_source.py` | 큰 원천을 지운 직후처럼 사본에 지울 조각이 많이 남은 때의 검색 시간. 확인에서 빠진 만큼 받는 수를 네 배씩 늘려 다시 찾는 방법과, 사본에 원천의 식별자를 두고 그것으로 거르는 방법을 조각 100,000개에서 견준다. 남은 조각이 50,000개, 10,000개, 2,000개, 100개인 때다. 지우기 전에 Qdrant가 벡터 색인을 짓기 전과 지은 뒤의 검색 시간과, 색인을 짓는 데 걸린 시간도 잰다. 벡터는 실제 bge-m3의 값 둘을 섞은 것이고 낱말은 지어낸 것이다. 출력 `deleted_source_out.txt` | 명세 | 아래 "명세 세션이 돌린 넷" | Qdrant 1.20.0, PostgreSQL 18.7, httpx 0.28.1, psycopg 3.3.8, numpy 2.5.4 |
| `refusals/refusals.py` | Qdrant에 닿는데 요청이 거절되는 때마다의 응답. 키가 틀림, 없는 컬렉션, 있는 이름으로 또 만듦, 요청의 모양이 틀림, 디스크가 참이다. 디스크가 찬 동안의 검색, 지우기, 건강 확인과, 자리를 낸 직후 다시 띄우지 않고 넣은 결과도 본다. 디스크는 크기를 400MiB로 정한 메모리 디스크로 흉내 냈다. 출력 `refusals_out.txt` | 명세 | 위와 같다 | `qdrant/qdrant:v1.20.0-unprivileged`, httpx 0.28.1 |
| `retired-marks/retired_marks.py` | 색인 버전이 물러나는 순간에 조각을 쓰던 작업이 물러난 버전에 반영 대기 표시를 남기는지. 버전의 행을 잠그지 않을 때와 함께 읽는 잠금(`FOR SHARE`)으로 잡을 때를 1,500번씩 되풀이해 견준다. 겹치는 횟수는 돌릴 때마다 다르다. 출력 `retired_marks_out.txt` | 명세 | 위와 같다 | PostgreSQL 18.7, psycopg 3.3.8 |
| `restart/restart.py` | Qdrant 컨테이너가 다시 뜨는 동안, 있는 컬렉션을 없다고 답하는 때가 있는지. 다시 띄울 때와 강제로 끄고 다시 띄울 때에 쉬지 않고 묻는다. 조각 100,000개가 든 컬렉션 하나로 봤다. 출력 `restart_out.txt` | 명세 | 위와 같다 | 위의 Qdrant와 같다 |
| `restart/restart_per_request.py` | 위와 같은 때에 요청마다 상태 번호를 적는다. 컬렉션 정보, 조각 수, 목록, 넣기, 지우기를 묻고 두 방법을 세 번씩 되풀이한다. 조각 100,000개짜리 컬렉션을 묻는다(그 Qdrant에는 같은 크기의 컬렉션이 둘 더 있었다. 손으로 봤다). 출력 `restart_per_request_out.txt` | 티켓 11 | 아래 "티켓 11이 돌린 둘" | 위의 Qdrant와 같다 |
| `fill/fill_time.py` | 제품 코드(작업자의 반영 반복)로 조각 100,000개의 사본을 처음부터 채우는 시간. 문서마다 조각 20개, 2,000개, 1개의 세 모양이고, 함께 반영하는 문서 수와 요청 하나의 조각 수를 바꿔 본다. 출력 `fill_time_out.txt` | 티켓 11 | 아래 "티켓 11이 돌린 둘" | PostgreSQL 18.7, 위의 Qdrant |
| `copy_loop_mutations.toml` | 티켓 11(반영 반복, 채우기, 사본 잠금)의 시험이 주요 조건을 잡는지 | 티켓 11의 일지 | 시험 PostgreSQL과 Qdrant(`compose.test.yml`), `tools/mutate.py` | 티켓 11의 코드 |
| `reindex-failure/trial_reindex.py` | 문서 셋을 재색인하면서 없음, 하나, 셋을 실패하게 했을 때 검색에 무엇이 남는지. 지금 코드(`before_out.txt`)와 새 규칙 둘을 더한 사본(`after_out.txt`). 단언하지 않고 찍기만 한다. 임베딩 서버는 스텁이다 | ADR 0008 이력 2026-12-24 | 시험 PostgreSQL(`compose.test.yml`), `support/make_copies.sh`, `reindex-failure/run.sh` | 커밋 `025004b`, pytest 9.2.0 |
| `reindex-failure/trial_recover.py` | 새 규칙을 더한 사본에서, 옛 조각으로 검색되던 문서를 다시 수집했을 때와 바꾸지 않은 재색인을 다시 시작했을 때. 출력 `recover_out.txt` | ADR 0008 이력 2026-12-24 | 위와 같다 | 위와 같다 |
| `reindex-failure/patch_carry.py` | 재는 것이 아니라 사본에 새 규칙 가운데 둘(옛 조각을 옮겨 담기, 성공한 문서가 없으면 바꾸지 않기)을 더하는 패치다. 이미 맞는 버전을 건너뛰는 규칙과 화면에 보이는 것은 들지 않았다. 그래서 `after_out.txt`에서도 실패가 없는 재색인이 글 여섯을 보낸다. 글자가 없어 조각 없이 성공한 문서도 성공으로 세므로 ADR 0008 이력의 규칙과 그만큼 다르다 | 기능 계획 | 커밋 `025004b`의 코드 | |
| `support/` | 임베딩 서버를 흉내 내는 서버, 후보 뽑기만 Qdrant가 하는 시험용 검색 코드, 조각 표에서 사본을 채우는 도구, 사본 넷을 만드는 도구 | (위의 준비) | `recorded_tei.py`는 아래 "낱말표" | sentencepiece 0.2.3, tokenizers 0.22.2, protobuf 7.37.1, fastapi 0.168.4, uvicorn 0.58.0 |
| `reindex_history_mutations.toml` | 티켓 03(재색인 기록)의 시험 가운데 구현 전에 빨강을 보지 않은 것이 코드를 깨뜨리면 빨개지는지 | 티켓 03의 일지 | 시험 PostgreSQL(`compose.test.yml`), `web/`의 의존성 | 티켓 03의 코드 |
| `reindex_misses_mutations.toml` | 남은 실패의 목록과 마지막 재색인을 고르는 조건을 하나씩 망가뜨리면 `tests/app/test_reindex_misses.py`가 실패하는지. 하나(임시 삭제한 문서를 거르는 조건)는 초록이 맞다 | 일지 `2026-12-29-0613-remaining-misses-and-kept-index-notice.md` | `tools/mutate.py`, 시험용 PostgreSQL | PostgreSQL 18 |
| `document-list/time_document_list.py` | 문서 10,000건, 조각 110,060개에서 문서 목록 한 쪽(50건)을 읽는 시간. 티켓 05가 조각의 옛 설정 여부와 빠진 까닭을 함께 읽게 하기 전과 뒤를 번갈아 세 번씩 쟀다. 출력 `results.txt` | 티켓 05의 PR 본문, 티켓 17이 다시 돈다 | 시험 PostgreSQL(`compose.test.yml`), 머리 주석의 명령 | PostgreSQL 18.7, SQLAlchemy 2.1.8, psycopg 3.3.8 |

## 불린 자료

조각 10만 개는 실제 문서가 아니라 불린 것이다. 바탕은 제품의 색인 작업이 `evals/public-docs`의 문서 46개에서 만든 조각이고, 벡터는 저장소에 기록된 실제 bge-m3의 값이다. 새 조각은 가까운 두 실제 벡터의 사이에 작은 잡음을 더해 만들고, 낱말은 그 두 조각의 실제 낱말을 섞는다. 글과 위치는 앞 조각의 것이다. 주제를 열로 나눠, 여러 문서에 두루 나오지 않는 낱말에는 주제마다 꼬리표를 붙이고 주제 하나는 그대로 둔다. 질의는 그 주제의 실제 질의다. 문서 하나에 조각 20개를 둔다. 불리지 않은 실제 문서 10만 조각에서는 재지 않았다. 문서마다 낱말이 겹치는 정도가 다르면 키워드 검색의 시간도 달라진다(어림).

불린 자료의 파일(약 520MB)은 커밋하지 않는다. `build_many_chunks.py`가 다시 만든다.

## 차례

저장소 루트에서 친다. 아래에서 줄여 적은 경로는 이 폴더(`.scratch/qdrant-search/probes/`) 아래의 것이다. `.sh`는 `bash <경로>`로, `.py`는 `uv run python <경로>`로 부른다(실행 권한을 주지 않은 파일이다). 다른 라이브러리가 필요한 하나는 버전까지 적은 명령을 그대로 쓴다. 비밀번호는 시험용 컨테이너의 것이다. 로컬 주소로 가는 요청이 프록시를 타는 환경이면 `NO_PROXY=127.0.0.1 no_proxy=127.0.0.1`을 붙인다.

1. **컨테이너와 흉내 임베딩 서버.** `docker run -d --name probe-pg -e POSTGRES_USER=rag -e POSTGRES_PASSWORD=probe -e POSTGRES_DB=postgres -p 127.0.0.1:55440:5432 --shm-size 2g pgvector/pgvector:0.8.7-pg18-trixie`와 `docker run -d --name probe-qdrant -p 127.0.0.1:16333:6333 -p 127.0.0.1:16336:6334 qdrant/qdrant:v1.20.0`. 공유 메모리를 2GB로 주는 것은 4의 스크립트가 벡터 색인을 지을 때 메모리를 900MB까지 쓰게 하기 때문이다. 볼륨을 붙이지 않은 컨테이너라, 도중에 지우고 다시 띄우면 2에서 만든 데이터베이스가 사라진다. 흉내 서버는 창을 따로 열어 `uv run --with sentencepiece==0.2.3 --with tokenizers==0.22.2 --with protobuf==7.37.1 python .scratch/qdrant-search/probes/support/recorded_tei.py 18083 <낱말표 파일>`로 띄워 둔다.
2. **평가 세트를 색인한다.** `docker exec probe-pg createdb -U rag rag_eval_real`로 데이터베이스를 만들고 `RAG_EVAL_DATABASE_URL=postgresql://rag:probe@127.0.0.1:55440/rag_eval_real RAG_EVAL_EMBEDDING_URL=http://127.0.0.1:18083 RAG_EVAL_DATA_DIR=<빈 폴더> uv run python tools/search_eval.py index evals/public-docs`. 조각 2,193개가 나온다.
3. **사본을 만들고 Qdrant를 채운다.** `support/make_copies.sh <빈 폴더>`, 이어서 위의 데이터베이스 주소와 `RAG_QDRANT_URL=http://127.0.0.1:16333`으로 `support/fill_qdrant.py`. 보고서는 2의 환경 변수 셋과 `RAG_QDRANT_URL`을 그대로 두고 `PYTHONPATH=<사본 폴더>/qdrant/src`를 앞에 붙여 `tools/search_eval.py run evals/public-docs --through fused --out <폴더>`로 낸다. 보고서는 사본을 새로 채운 바로 뒤에 낸다. `copy-sync/gap.py`를 먼저 돌리면 지운 조각이 낱말의 무게에 남아 적중률이 조금 달라진다(아래 "손으로 본 것").
4. **조각을 불린다.** 2의 데이터베이스 주소와 `PROBE_DATA_DIR=<빈 폴더>`로 `speed/build_many_chunks.py 10`을 돌리면 자료 파일 열 벌(한 벌에 조각 10,000개)이 나온다. 이어서 같은 `PROBE_DATA_DIR`로 `speed/fill_postgres.py 10`이 `rag_eval_real`을 `whole`로 복제해 조각을 더한다. 그 뒤 `RAG_EVAL_DATABASE_URL`이 `whole`을 가리키게 하고 `support/fill_qdrant.py`를 다시 돌린다. `whole`은 복제한 것이라 색인 버전의 id가 같고, 그래서 3에서 채운 컬렉션을 지우고 같은 이름으로 다시 채운다. 3의 보고서나 `copy-sync/gap.py`, 조각 2,193개의 시간을 다시 내려면 `rag_eval_real`의 주소로 `support/fill_qdrant.py`부터 다시 돌린다.
5. **같은 조각과 질의로 잰다.** `whole`의 주소로 `speed/time_search.py`를 열 번 돌린다. 지금 제품(`KIND=pg PYTHONPATH=<사본 폴더>/now/src`)과 점수 함수만 바꾼 것(`KIND=pg PYTHONPATH=<사본 폴더>/tsrank/src`)은 저마다 그대로, `PAGES=1`, `SPLIT=1`로 세 번씩이다. 흔한 낱말을 뺀 것은 뒤의 사본에 `RARE=1 PASSES=3`을 주고 그대로, `PAGES=1`, `PAGES=1 SPLIT=1`로 세 번이다. Qdrant는 `KIND=qdrant PASSES=10 PYTHONPATH=<사본 폴더>/qdrant/src`와 3의 `RAG_QDRANT_URL`이다. 이어서 `PYTHONPATH=<사본 폴더>/now/src`로 `speed/time_parts.py`를 돌린다. `search_2k_out.txt`는 `rag_eval_real`로 사본을 다시 채운 뒤 넷(지금 제품, 점수 함수만 바꾼 것, `RARE=1 PAGES=1`, Qdrant)을 `PASSES=5`로 돌린 것이다. 서로 부하를 주지 않게 하나씩 차례로 돌린다.

**낱말표.** `recorded_tei.py`는 bge-m3와 낱말표가 같은 XLM-R의 sentencepiece 모델(5,069,051바이트, sha256 `cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865`)로 토큰을 나눈다. 받은 주소는 `https://s3.amazonaws.com/models.huggingface.co/bert/xlm-roberta-base-sentencepiece.bpe.model`이다. 이 모델로 나누면 색인한 조각의 글이 저장소의 추론 기록과 같아져 기록된 실제 벡터를 그대로 쓴다.

**차례를 밟아 본 것.** 2026-12-24에 빈 컨테이너 둘을 새로 띄우고 위의 차례를 1부터 5까지 밟았다(손으로 봤다). 5의 스크립트는 도중에 고쳐 여러 번 돌렸고, 커밋한 것은 고친 뒤의 마지막 실행이다. 같은 날 앞서 돌린 값과는 한 사람일 때의 가운데값과 여덟 사람일 때의 초당 건수가 3분의 1까지 달랐다. 여덟 사람일 때 Qdrant는 1초에 116.7~148.7건, PostgreSQL에 두고 셋을 손본 것은 23.8~26.2건이었다. 함께 쓰는 기계라 빠르기가 그때마다 다른 것으로 보인다(어림).

1부터 3까지 마친 데서 `quality/`의 스크립트도 모두 다시 돌렸다. 고친 `average_length.py`의 찍는 글과, 걸린 시간을 적은 줄, 보고서의 실행 시각과 커밋 칸 말고는 커밋한 것과 같았다. 보고서는 사본을 두 번 새로 채워 세 번 냈고 세 번 모두 같았다.

**맞추기 시험의 차례.** `bash .scratch/qdrant-search/probes/copy-sync/run.sh up` 뒤에 `PROBE_DATABASE_URL=postgresql://probe:probe@127.0.0.1:55433/probe PROBE_QDRANT_URL=http://127.0.0.1:16334 PROBE_QDRANT_KEY=probe-key`를 주고 하나씩 돌린다. `PROBE_DIMENSIONS`는 표에 적은 벡터의 숫자 개수다. `while_editing.py`는 문서의 조각 수를 인자로 주어 6과 120으로 두 번 돌리고 출력을 이어 붙인다. 표와 컬렉션을 함께 쓰므로 동시에 돌리지 않는다. 끝나면 같은 스크립트를 `down`으로 부른다.

**명세 세션이 돌린 넷.** 컨테이너 둘을 쓴다. PostgreSQL은 위 1의 명령과 같고, Qdrant는 `docker run -d --name probe-qdrant --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges -e QDRANT__TELEMETRY_DISABLED=true -e QDRANT__STORAGE__SNAPSHOTS_PATH=/qdrant/storage/snapshots -e QDRANT__STORAGE__TEMP_PATH=/tmp -p 127.0.0.1:16333:6333 -v probe-qdrant-data:/qdrant/storage qdrant/qdrant:v1.20.0-unprivileged`다. 데이터베이스는 `docker exec probe-pg createdb -U rag <이름>`으로 `deleted_source`와 `retired_marks`를 하나씩 만든다.

- `deleted-source/deleted_source.py`는 `PROBE_DATABASE_URL=postgresql://rag:probe@127.0.0.1:55440/deleted_source PROBE_QDRANT_URL=http://127.0.0.1:16333`으로 `fill`, `plain`, `deleted`를 이 차례로 한 번씩 돌리고 출력을 이어 붙인다.
- `restart/restart.py`는 그 뒤에 `PROBE_QDRANT_CONTAINER=probe-qdrant`를 더 주고 `deleted_source`를 인자로 돌린다. 앞의 스크립트가 채운 컬렉션을 쓰고, 컨테이너를 두 번 껐다 켠다.
- `retired-marks/retired_marks.py`는 `PROBE_DATABASE_URL`의 데이터베이스 이름만 `retired_marks`로 바꿔 돌린다. 커밋한 출력은 `restart/restart.py`와 나란히 돌린 것이다.
- `refusals/refusals.py`는 환경 변수가 없고 자기 컨테이너를 스스로 띄우고 지운다.

**티켓 11이 돌린 둘.** 네 코어, 메모리 15GB, Linux 6.18.44의 클라우드 컨테이너에서 2026-12-29에 돌렸다. 컨테이너는 `docker run -d --name probe-pg -e POSTGRES_USER=rag -e POSTGRES_PASSWORD=probe -e POSTGRES_DB=postgres -p 127.0.0.1:55440:5432 --shm-size 2g -v probe-pg-data:/var/lib/postgresql pgvector/pgvector:0.8.7-pg18-trixie`와, 위 "명세 세션이 돌린 넷"의 Qdrant 명령에 `-e QDRANT__SERVICE__API_KEY=probe-key`를 더한 것이다. 환경 변수는 `PROBE_POSTGRES_URL=postgresql://rag:probe@127.0.0.1:55440/postgres`, `PROBE_QDRANT_URL=http://127.0.0.1:16333`, `PROBE_QDRANT_API_KEY=probe-key`다. `fill/fill_time.py prepare <per20|single|per2000>`로 데이터베이스를 만든 뒤 `fill <모양> <함께 반영하는 문서 수> <요청 하나의 조각 수>`를 출력의 줄 차례대로 하나씩 돌린다. `restart/restart_per_request.py <컬렉션>`은 그 뒤에 남은 컬렉션 하나를 인자로, `PROBE_QDRANT_CONTAINER=probe-qdrant`를 더 주고 돌린다.

## 손으로 본 것

- **PostgreSQL이 외워 둔 계획.** 한 연결이 같은 문장을 되풀이하면 PostgreSQL은 질의에 맞춘 계획 대신 외워 둔 계획을 쓰기도 한다. `speed/time_search.py`에서 `plan_cache_mode` 설정을 빼고(기본값 `auto`) 돌린 두 번은 지금 제품의 한 사람 가운데값이 1,526밀리초와 1,493밀리초였고, 붙이고 돌린 두 번은 1,116밀리초와 1,174밀리초였다(2026-12-24). 제품의 검색과 키워드 쪽만의 검색을 질의마다 번갈아 재는 짧은 스크립트로 보면, 열한 번째 질의부터 전체가 키워드 쪽만보다 0.6~0.8초 더 걸렸고, 설정을 붙이자 그 차이가 0.14초 아래로 내려갔다. 실제 서버에서는 대개 일어나지 않는다. 검색 앞의 토큰 확인이 끝날 때 보내는 `ROLLBACK`에서 psycopg가 되풀이 횟수를 지우기 때문이다(psycopg 3.3.8의 `_preparing.py`에서 읽었다). 서버를 띄워 한 번에 한 명에서 다섯 명까지 몰리게 한 뒤 검색 열여섯 번씩을 세니, 준비된 문장으로 돈 것이 네 명일 때 열두 번이고 나머지는 0번이었다(2026-12-23).
- **되풀이한 횟수.** 조각 2,193개의 사본에서 `speed/time_search.py`를 `KIND=qdrant`에 `PASSES=1`과 `PASSES=5`로 이어서 돌렸다. 한 바퀴일 때 한 사람의 가운데값이 19밀리초, 여덟 사람은 1초에 122.9건이었고, 다섯 바퀴일 때 17밀리초와 120.8건이었다(2026-12-24). 조각 102,193개에서는 횟수를 바꿔 재지 않았다.
- **확인하는 SQL이 표를 모두 읽던 것.** `support/qdrant_search.py`의 넷째 차례(조각 표에서 확인하기)가 받은 조각과 조각 표를 그냥 잇던 때에는 조각 102,193개에서 Qdrant 쪽의 가운데값이 196밀리초였다. `EXPLAIN (ANALYZE)`로 보니 PostgreSQL이 한 번도 통계를 낸 적이 없는 작은 표(`sources`, 두 줄) 때문에 어림을 틀려 그 버전의 조각을 모두 읽었다. 받은 조각만 열쇠로 하나씩 찾게 고치니 15밀리초였다. 커밋한 출력(`speed/search_100k_out.txt`)은 그 뒤에 잰 것이고 19밀리초다.
- **Qdrant의 벡터 색인이 빠뜨리는 조각.** `speed/time_parts.py`와 같은 조각과 질의 마흔 개로, Qdrant의 벡터 색인이 낸 50개를 모든 조각을 견준 상위 50개와 대 봤다. 든 비율이 평균 0.994, 최소 0.88이었다. PostgreSQL의 벡터 색인은 평균 0.831, 최소 0.00이다(`speed/parts_100k_out.txt`). 살피는 후보의 수가 다르다. PostgreSQL은 제품의 설정대로 50개이고, Qdrant에는 따로 적지 않아 기본값으로 살폈다(컬렉션 정보의 `ef_construct`가 100이다). PostgreSQL이 살피는 수(`hnsw.ef_search`)를 100개로 늘리면 평균 0.877, 최소 0.02였고, 200개로 늘리면 평균 0.939, 최소 0.32였다. 질의 마흔 개 모두 색인을 쓴 것을 `speed/time_parts.py`와 같은 방법으로 확인했다.
- **지운 조각이 무게에 남는 것.** 정리하는 기본 설정은 컬렉션 정보(`GET /collections/<이름>`)의 `optimizer_config`와 이미지의 `/qdrant/config/config.yaml` 190~195행에서 봤다. `deleted_threshold` 0.2, `vacuum_min_vector_number` 1000이고, 컬렉션을 나눠 담은 묶음(segment)마다 본다. 평가 세트의 사본에서 `copy-sync/gap.py`가 문서 하나(조각 115개)를 지웠다 다시 넣은 뒤 보고서를 내니, 문장형의 적중률@5가 0.916에서 0.910으로 달라지고 키워드형은 0.923 그대로였다. 사본을 새로 채우자 커밋한 보고서와 같아졌다. `copy-sync/same_order.py`를 네 번 돌린 결론은 모두 같았고, 순서까지 같은 질의의 수만 151개에서 161개 사이로 달라졌다.
- **Qdrant가 쓴 메모리와 디스크.** 조각 102,193개를 두 번 새로 채워 봤다. `docker stats`가 채운 직후에 852.4MiB와 918.3MiB, 재고 난 뒤와 질의 마흔 개를 물은 뒤에 654.1MiB와 731.8MiB를 냈다. `docker exec probe-qdrant du -sh /qdrant/storage`는 612M과 623M을 냈다.
- **이미지의 크기.** `docker manifest inspect -v qdrant/qdrant:v1.20.0-unprivileged`에서 linux/amd64의 층을 더하면 72,586,778바이트다(받을 때). 푼 크기는 `container/container_out.txt` 첫 줄의 276,438,664바이트다.
- **공식 파이썬 클라이언트가 끌고 오는 것.** qdrant-client 1.21.0을 설치해 그 패키지의 `METADATA`를 읽었다. `grpcio`, `httpx[http2]`, `numpy`, `portalocker`, `protobuf`, `pydantic`, `urllib3`, `certifi`가 필요하고, 라이선스는 Apache-2.0이며 `py.typed`가 들어 있다.
- **컨테이너의 사용자.** 이미지의 사용자(1000:1000)가 아닌 10001:10001로 띄우면 볼륨에 쓰지 못해(`Permission denied`) 뜨지 않았다. 읽기 전용 루트에서 `QDRANT__STORAGE__SNAPSHOTS_PATH`와 `QDRANT__STORAGE__TEMP_PATH`를 주지 않으면 스냅샷 폴더를 만들지 못해(`Read-only file system`) 뜨지 않았다. 본 명령은 `docker run --rm --read-only --cap-drop ALL -v <빈 볼륨>:/qdrant/storage qdrant/qdrant:v1.20.0-unprivileged`이고, 앞의 것은 여기에 `--user 10001:10001`과 두 값을 더했다(2026-12-24).
- **재색인과 색인의 기존 시험.** 새 규칙 둘을 더한 사본에서 `98 passed, 3 failed`였다. 실패한 셋은 지금 규칙을 그대로 단언하는 시험이다. 이름은 기능 계획(`.scratch/qdrant-search/plan.md`)에 있다.
- **값이 잘못된 요청에 Qdrant가 답하는 것(2026-12-27, 명세 세션).** 벡터 1,024차원과 낱말 칸을 둔 컬렉션에 `PUT /collections/<이름>/points?wait=true`로 조각을 하나씩 실어 보냈다. 벡터의 숫자가 여덟 개일 때, 없는 벡터 이름일 때, `NaN`이 들었을 때는 400이었다. 한 조각에 같은 낱말 번호를 두 번 실었을 때와 낱말 번호와 값의 수가 다를 때는 422였다. 34,179,124바이트의 요청은 한도(33,554,432바이트)를 넘어 400이었다. 조각 셋 가운데 하나의 벡터만 틀리게 하면 요청이 통째로 400이었고, 컬렉션의 조각 수(`POST /collections/<이름>/points/count`)는 보내기 전과 같은 1개였다. 낱말이 하나도 없는 조각과 벡터의 숫자가 모두 0인 조각은 200이었다. 없는 컬렉션에서 조각을 지우면(`POST /collections/none/points/delete?wait=true`) 404였고, 이미 있는 찾기 색인을 또 만들면(`PUT /collections/<이름>/index`) 200이었다.
- **큰 컬렉션을 지우는 시간(2026-12-27).** `deleted-source/deleted_source.py fill`이 조각 100,000개를 채운 컬렉션을 `DELETE /collections/deleted_source`로 지우니 71밀리초 뒤에 200이 왔다.
- **틀린 비밀 키(2026-12-27).** Qdrant 1.20.0의 실행 파일을 `QDRANT__SERVICE__API_KEY`를 주어 따로 띄우고, 다른 키를 `api-key` 머리글에 실어 불렀다. 컬렉션 목록 보기(`GET /collections`), 검색, 지우기, 없는 컬렉션의 검색이 모두 401이었다.
- **잠그는 차례(2026-12-27).** PostgreSQL 18.7에 지식베이스, 색인 버전, 사본의 상태, 표시, 문서를 흉내 낸 작은 표를 만들고, 연결 둘로 두 작업 단위를 0.2~0.6초 엇갈려 돌렸다. 짝은 일곱이다. 갱신일만 바뀐 수집과 버전 전환, 갱신일만 바뀐 수집과 버전 행 여럿을 문장 하나로 고치는 지식베이스 삭제, 채우기 시작과 표시 지우기, 마지막 표시 둘을 함께 지우기, '모두 다시 수집'과 문서 삭제, 조각을 고친 뒤에 지식베이스를 잠그는 문서 삭제와 버전 전환, 지식베이스 둘을 거꾸로 잠그는 두 작업 단위. 명세의 규칙을 어긴 꼴은 여섯에서 한쪽이 교착으로 취소됐고, 마지막 표시 둘을 함께 지운 짝은 표시가 0개인데 다 채웠다고 적히지 않았다. 규칙을 지킨 꼴은 일곱 모두 끝났고 다 채웠다고 적혔다.
- **색인 만들기를 끈 코드 사본에서 돌린 시험(2026-12-27).** 저장소(`fc87585`)를 복사해 `create_version_index`와 `drop_version_index`는 아무것도 하지 않고 `has_version_index`는 언제나 참을 내게 고친 뒤, `pytest`로 `tests/app`, `tests/adapters`, `tests/contract`, `tests/server`, `tests/upgrade`와 `tests/test_migrate_command.py`, `tests/test_ingest_command.py`, `tests/test_worker_command.py`, `tests/test_serve_command.py`, `tests/tools/test_search_eval*.py`를 돌렸다. `34 failed, 4559 passed, 9 errors`였다. 실패 열하나와 오류 아홉은 이 컴퓨터에서 도커를 쓸 수 없어서다. 나머지 실패 스물셋 가운데 열하나는 명세의 "통째로 지울 시험"에 들고, 아홉은 색인을 만들거나 보는 줄이 든 시험이고, 셋은 재색인 시작이 조각 표를 막는 것에 기대던 `tests/app/test_move_source_group.py`의 시험이다.
- **문서 삭제의 새 규칙(2026-12-27).** 위의 사본에 명세의 삭제 규칙(시작할 때 잠그지 않은 지식베이스의 '대기'는 지우지 않고, 대기열의 작업을 지운 뒤에 '대기'가 남았으면 색인 작업을 하나 넣는다)을 더하고 `tests/app`에서 삭제, 복구, 재색인, 수집, 동기화, 정리, 그룹을 보는 시험을 돌렸다. `6 failed, 430 passed`였고, 실패 여섯은 규칙을 더하기 전에도 실패한 것이다(위의 셋과, 색인을 보는 줄이 든 셋). 위의 셋을 명세대로 고친 것과, 문서의 색인 상태를 지운 뒤 대기열의 작업을 지우기 바로 앞에 재색인을 시작시키는 시험 하나를 더해 돌리니 넷 모두 통과했다. 같은 넷을 규칙이 없는 사본에서 돌리면 둘이 실패했다. 재색인이 끝나지 않고 만드는 중에 머물렀다.
- **지식베이스 행을 늦게 잠그는 곳(2026-12-27).** 작업 단위가 잡은 행을 적는 장치를 넣은 사본에서 `pytest`로 `tests/app`, `tests/adapters`, `tests/contract`, `tests/server`, `tests/test_ingest_command.py`, `tests/test_worker_command.py`를 돌렸다. `1 failed, 4249 passed`였고 실패 하나는 도커가 없어서다. 조각이나 버전 행을 고친 뒤에 새 지식베이스 행을 잠근 곳은 문서 삭제(`app/delete_document.py`) 하나만 적혔다. 명세가 적은 나머지 셋(원천 삭제, 원천 복구, 색인 작업의 첫 단계)은 코드를 읽어 찾은 것이고, 그 겹침을 밟는 시험이 없어 적히지 않았다.
- **반영을 마쳤는지를 적는 값(2026-12-27).** Qdrant 1.20.0이 내주는 API 정의(`GET /dashboard/openapi.json`)를 읽었다. 넣기와 지우기의 답에 실리는 상태(`UpdateStatus`)는 `acknowledged`, `completed`, `wait_timeout`의 셋이다. `refusals/refusals_out.txt`의 "자리를 낸 직후 지우기"가 `acknowledged`인 것은 `refusals.py`가 지우기를 `wait` 없이 부르기 때문이다.

## 변이 표

재는 프로브가 아니라 구현 티켓의 시험이 결함을 잡는지 보는 표다. `uv run python tools/mutate.py <표>`로 돌리고, 시험용 PostgreSQL과 Qdrant가 필요하다.

- `search_copy_mutations.toml`: 티켓 08(검색 사본 어댑터와 프록시 차단).
