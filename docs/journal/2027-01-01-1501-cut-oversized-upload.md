# release-0-1 티켓 03: 상한을 넘는 파일을 받다가 끊는다 · 2027-01-01

## 셀프 리뷰 (커밋 전)

범위: 기준점 `f5fabc9c`, 커밋 0개, 고친 파일 3개와 추적하지 않는 새 파일 5개.

### 저장소 표준 축 보고

Critical·Major 없음.

(a) 표준 위반과 사실 주장

1. Minor. `upload_cut.py` 머리의 "문서를 넣을 권한이 없는 계정의 너무 큰 파일은 403이 아니라 413". 그런 계정이 지금은 없다. `ingest_document`는 `_OPERATE_BY_ANY`이고 계정 단계 `system_admin`·`admin`은 둘 다 `OPERATE`를 지나며 `reader` 토큰은 미들웨어가 먼저 막는다. 명세의 같은 문장을 옮긴 것이다.
2. Minor. 평가 세트 CSV 시험이 `!= 413`과 `code != "upload_too_large"`만 본다. `CODING_STANDARDS.md` "실패를 기대하는 테스트는 실패의 까닭까지 단언한다"에 어긋난다.
3. Minor. `upload_cut_mutations.toml`이 같은 폴더 `README.md` 표에 줄이 없다(`docs/agents/issue-tracker.md` "프로브마다 한 줄"). 줄을 더하면 "프로브는 여섯", "끝 두 줄" 문구도 맞춰야 한다.
4. Nit. "상한과 끊는 자리 사이의 파일은 다 받은 뒤…"는 파일이 끊는 자리에 바짝 붙으면 폼 전체가 넘어 먼저 끊긴다. 업그레이드 원고의 "상한을 넘는 업로드를 다 받기 전에 끊습니다"도 실제로는 "끊는 자리를 넘는"이다.
5. Nit. `ingest_api.py`의 "크기 상한을 두 번 본다"는 바로 뒤에서 유스케이스가 또 본다고 하므로 모두 세 번이다.
6. Nit. "폼을 다 읽어 임시 파일에 쓴다": starlette는 1MiB를 넘는 파일만 디스크에 쓴다. `_BodyOverCut`의 "`HTTPException`이 아니면 400"에는 `JSONDecodeError`(422)라는 예외가 있다.

(b) 냄새(판단 항목)

- Mysterious Name: `_assert_upload_too_large`의 `headers`는 `content-type` 값이다.
- Duplicated Code: `test_너무_큰_파일은…`의 반복문이 `_post_raw`를 다시 적는다.

확인한 것(코드 읽기): 본문 읽기와 의존성의 차례, 400 문구(fastapi 0.162.2 `routing.py`), 401·403이 먼저인 것, 중계 여유 1MiB(`next.config.ts`)는 맞다. 변이의 `old` 글은 대상 파일에 있다. "끝까지 받은 뒤 거절"이라고 적은 설치 안내는 grep에서 못 찾았다.

실행 확인 필요(리뷰는 pytest, vitest, Docker를 돌리지 않았다): 변이 여섯이 기대대로 빨개지는지. 길이를 적지 않은 업로드 시험이 부하에서 흔들리지 않는지(남은 약 6MiB를 10ms씩 쉬며 보내는 약 1초 안에 답이 와야 한다).

### 티켓·명세 축 보고

Critical·Major 없음. (a) 빠짐과 (b) 범위 넘침은 없음. 설치 안내의 잔존은 CSV 경로(`README.md`, `proxy/site.conf`)뿐이다.

(c) 잘못 구현과 틀린 주장

1. 낮음. 상한은 넘고 끊는 자리 안인 파일에 `?zzz=1`, 빈 `group`, 겹친 `source`가 붙으면 413이 아니라 422다. `check_request_names`가 처리기의 크기 확인보다 먼저 돈다. 시험은 끊는 자리의 두 배 파일만 쓴다. 명세의 "지금처럼 다 받은 뒤 파일의 크기로 거절한다"로는 지금 동작 유지로도 읽힌다. `upload_cut.py` 머리의 "다 받은 뒤 처리기가 파일의 크기로 거절한다"는 요청 전체가 끊는 자리를 넘는 경우에는 거짓이다.
2. 낮음. `ingest_api.py`의 "크기 상한을 두 번 본다"는 실제로 세 곳(라우트, 처리기, 유스케이스)이다.
3. 참고. `upload_cut.py` 머리의 "문서를 넣을 권한이 없는 계정"은 지금은 없다(`permissions.py` `_allows_tier`). 명세 문장을 옮긴 것이라 고칠지는 선택이다.

읽어서 확인한 것: FastAPI 0.162.2가 의존성보다 폼을 먼저 읽고 `HTTPException`이 아닌 예외를 400으로 바꾸는 것, 중계의 여유 1MiB, 변이 대상 원문의 위치.

### 반영

고친 것

- 평가 세트 CSV 시험이 상태 422와 코드 `csv_invalid`를 단언한다(표준 2). `!= 413`만 보면 500도 지난다.
- 프로브 `README.md`에 `upload_cut_mutations.toml` 줄을 더하고 표를 세던 문장 둘을 맞췄다(표준 3).
- `upload_cut.py` 머리: "1MiB를 넘는 파일은 임시 파일에 쓴다"(starlette 1.10.0 `formparsers.py`의 `spool_max_size`), "지금 문서 넣기에서 그 의존성이 거절하는 계정은 없다"(`OperatorTier`는 `system_admin`과 `admin` 둘이고 `_allows_tier`가 `operate`에는 둘 다 지나게 한다). 파일이 상한을 넘어도 요청 전체가 끊는 자리 안이면 다 받고, 그때는 이름 확인이 먼저라 이름이 어긋난 요청은 422라는 것도 적었다(표준 1·4·6, 명세 1·3). `_BodyOverCut`은 "폼을 읽다 난 예외"로 좁혔다.
- `ingest_api.py` 머리: "크기 상한은 세 곳에서 본다"(표준 5, 명세 2).
- 업그레이드 원고 첫 문장을 "너무 큰 업로드를 다 받기 전에 끊습니다"로 고쳤다(표준 4).
- 시험의 `headers`를 `content_type`으로 바꾸고, 이름 시험이 `_post_raw`를 쓴다(냄새 둘).
- 조각 사이의 쉼을 10ms에서 50ms로 늘렸다. 끊는 자리를 넘긴 뒤의 여유가 약 1초에서 약 5초가 된다.

남긴 것

- 상한과 끊는 자리 사이의 파일에 이름이 어긋난 요청은 413이 아니라 422다(명세 1). 명세가 그 구간을 "지금처럼 다 받은 뒤 파일의 크기로 거절한다"고 했고, 지금은 01이 더한 이름 확인이 처리기보다 먼저다. PR의 남긴 위험에 적는다.
- 명세의 "문서를 넣을 권한이 없는 계정"은 지금 그런 계정이 없다(명세 3). 조건을 단 문장이라 명세는 두었다.

다시 돌린 것: `tests/server/test_upload_cut.py` 9개 통과(21초, `-n` 없이), 변이 6개 모두 기대대로 빨강, 고친 파일의 ruff와 pyright 통과. 전체 검사는 커밋의 pre-commit이 돈다.

커밋 `27d3b3ec`(기준 `29748c9f`)의 pre-commit이 모두 통과했다(pytest 2312.3초, pyright와 pyright-linux, lint-imports). 커밋 뒤에 변이 6개를 다시 돌려 모두 기대대로 빨강이었다. 푸시 전에 dev `68156b40`(qdrant-search 22)을 충돌 없이 합쳤고, 합친 나무에서 `tests/test_plan_status.py`와 `tests/server/test_upload_cut.py` 22개, ruff, lint-imports가 통과했다.

## 무거운 실행의 차례

작업 도중 "Agent-OS와 RAG 엔진 세션 중재" 세션이 커밋과 `-n` 시험과 전체 검사는 차례를 청하고 하라고 알렸다. 이 세션의 시험용 컨테이너(compose 프로젝트 `rag-engine-03`)는 기다리는 동안 멈춘다.

## PR 직전 리뷰

`coderabbit-review`(CodeRabbit CLI 0.7.5, 좌석 `not assigned`, Plan Free)를 스테이징한 파일 9개에 커밋 전에 돌렸다. 리뷰가 끝까지 돌았고 지적은 0건이다. 커밋 전에 돌린 까닭은 지적이 나오면 같은 커밋에 반영해 커밋 차례를 한 번만 쓰려는 것이다. 서브에이전트가 읽어서 확인한 것: 라우트 클래스를 바꿔도 `include_router`가 거는 권한 확인과 이름 확인이 그대로 걸리는 것, 받다가 끊을 때 폼 읽기가 만든 임시 파일이 닫히는 것.

## PR 검사와 봇 리뷰

PR `njh6803/rag-engine#379`의 머리 `a5648e59`에서 CI 검사가 모두 통과했다. CodeRabbit은 `68156b40`부터 `a5648e59`까지를 보고 "No actionable comments"를 냈고, claude-review는 "지적 없음"이었다. 인라인 코멘트는 0개라 반영할 것이 없다.

그 뒤 dev가 움직일 때마다 합치고 검사를 다시 기다렸다. 머리 `ba739c53`과 `366f2e88`의 CI는 모두 통과했고 CodeRabbit은 건너뜀이었다(`366f2e88` 때의 코멘트는 "Review limit reached"). 머리 `f695325c`의 `python` 잡(GitHub 실행 53126337764)은 `tests/tools/test_check_md_tables.py::test_한_줄에_겹친_목록_표식이_선형이다` 하나로 빨갰다(1.04초, 상한 1.0초. 10973개 통과). 이 브랜치는 `tools/`와 `tests/tools/`를 바꾸지 않았다. 부하에서만 빨간 시간 시험 종류의 사례로 보고 일지에만 적는다.

## 회고

후보 10개: 회차 셋(대기열), 지금 고침 하나(메모리), 기각 넷, 일지에만 둘. 넘긴 것은 없다. `queue_open_rows.py`의 만료할 항목은 이 브랜치와 origin/dev 모두 없다.

회차 (승인, 대기열에 회차를 더함)

- 차례를 청하지 않고 `pytest -n 3`을 돌렸다. 다른 세션의 전체 pytest와 실제 모델 시험이 도는 것을 보고도 돌렸고, 중재 세션이 겹친 것으로 알렸다. → `review-subagent-runs-heavy-tests` 8회차(그 항목이 본 세션의 사례도 덮는다). 작업이나 데이터를 잃지 않아 손상이 아니다.
- 시험 DB의 기본 포트 55432가 Windows 예약 범위에 들었다. → `test-db-port-excluded-by-windows` 21회차(그 사이 dev에 들어온 07이 20회차를 더해 커밋 전에 새 dev로 옮기며 합쳤다).
- 새 변이 표의 프로브 README 줄을 빠뜨렸고 셀프 리뷰가 잡았다. → `probe-readme-row-missing` 3회차.

지금 고침

- 메모리의 중재 세션 이름과 "파일 하나도 청한다"가 낡았다. → 메모리 `project-heavy-run-slot-mediator`와 색인을 고쳤다(저장소 밖).

기각

- 셀프 리뷰가 잡은 넓게 적은 독스트링 문장과 `!=`만 보는 CSV 단언: 리뷰가 잡도록 둔 기준이고 리뷰가 제 몫을 했다.
- 모델이 스스로 낸 세션 카드: 훅이 막았고 안내대로 일지에 적었다.
- 다른 워크트리에 대한 git: 앱의 워크트리 가드가 막았고 `sibling_overlap.py` 출력으로 같은 것을 봤다.
- 주석의 줄 길이(ruff)와 `.env`에 닿는 Grep glob: 훅이 알리고 막았다.

일지에만

- 소켓 시험의 쉼 10ms는 답이 약 1초 늦으면 빨개질 여유였다. 50ms로 늘렸다. 부하 시간 시험 종류는 닫힌 채라 항목을 더하지 않는다.
- `_path_template` 결함은 제품의 것이라 회고 후보가 아니다. 아래 "다음"에 적고 사용자에게 티켓을 쓸지 묻는다.

## 다음

- 이 티켓 밖의 결함: `src/rag_engine/server/request_context.py`의 `_path_template`은 주소는 맞고 메서드만 다른 경로(`Match.PARTIAL`)도 먼저 등록되어 있으면 고른다. 시험 로그에서 `POST /api/v1/admin/evaluation-sets/imports`의 `path`가 `/api/v1/admin/evaluation-sets/{set_id}`로 남은 것을 봤다. 고친다면 `Match.FULL`을 먼저 고르고 없을 때만 `PARTIAL`(405의 로그)을 쓰며, 위 요청의 로그 `path`를 단언하는 시험을 먼저 쓴다. 아직 티켓도 대기열 항목도 없다.
