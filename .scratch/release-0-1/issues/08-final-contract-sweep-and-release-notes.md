# 08: 연동 형식을 마지막으로 훑고 0.1.0의 릴리스 노트 원고를 쓴다

**What to build:** 0.1.0에 실릴 연동 형식에서, 굳은 뒤에 고치면 비싼 것이 남아 있지 않다는 것을 확인한다. 그리고 0.1.0을 처음 설치하는 운영자가 소개 글에서 되는 일과 아직 되지 않는 일을 함께 읽고, 업그레이드할 때 할 일은 건너뛰어도 된다는 것을 안다. 지금 소개 글은 기능이 둘뿐일 때 쓴 것이라 관리자 페이지도 백업도 나오지 않는다.

**Blocked by:** 01(이름을 잘못 적은 요청을 거절한다), 02(어긋난 목록 이름을 맞추고 늘 비어 있는 칸을 지운다), 03(상한을 넘는 파일을 받다가 끊는다), 04(재색인을 바로 다시 눌러도 끊기지 않는다), 05(라이선스 글과, 옮긴 이미지를 견주는 명령을 고친다). 다른 기능의 마지막 티켓도 기다린다. eval-screen 26(허용하지 않은 글이 나가지 않는 것을 브라우저로 확인하고 기능을 닫는다), qdrant-search 24(멈춤과 재색인의 실패를 처음부터 끝까지 밟아 보고, 속도를 다시 재고, 기능을 닫는다)

**Status:** done

- [x] 시작하기 전에 기능 계획의 `**Blocked by:**`에 든 기능이 모두 끝났는지 본다. 저마다의 `.scratch/<기능>/plan.md`에 `**끝:**` 줄이 dev에 있으면 끝난 것이다. 하나라도 없으면 시작하지 않는다.
- [x] 첫 훑기 뒤에 바뀐 연동 형식을 훑는다. 형식 문서의 차이(`git diff 65c91d5f <dev의 머리> -- openapi.json`)와, 프로브 `contract-sweep`을 다시 돌린 출력의 차이다. 검색 도구의 칸은 프로브의 출력에서만 보인다(명세 "연동 형식의 마지막 훑기").
- [x] 바뀐 칸마다 명세의 물음 셋을 묻는다. 이름의 꼴이 다른 칸이나 목록과 같은가, 늘 비어 있거나 "지금은"이라고 적힌 칸인가, 뒤의 기능이 지우거나 뜻을 바꾸기로 한 칸인가. 목록의 이름은 첫 훑기가 둘을 놓쳤으므로 바뀐 것만이 아니라 모든 목록을 한 번 더 나란히 놓고 본다.
- [x] 고칠 것이 나오면 여기서 고친다. 화면까지 크게 바뀌면 새 번호의 티켓으로 나누고, 09의 `**Blocked by:**`에 더한다. 형식을 바꾸면 느낌표와 업그레이드 원고를 함께 싣는다.
- [x] 훑은 커밋, 고친 것, 그대로 두기로 한 것과 까닭을 `## Comments`에 적는다. 10이 승인을 물을 때 이 글을 보인다.
- [x] 0.1.0의 소개 글(`docs/release-notes/intro/0.1.0.md`)을 다시 쓴다. 이 제품이 하는 일, 0.1.0에서 되는 일, 아직 되지 않는 일, 업그레이드 절을 읽어야 하는 사람을 적는다(명세 "릴리스 노트", 스토리 35, 36). 출시 후보의 노트에도 같은 글이 실리므로 그렇게 읽어도 틀리지 않아야 한다. eval-screen 26이 고친 검색 평가 문장의 뜻을 남긴다.
- [x] 아직 되지 않는 일은 명세가 적은 여덟에서 시작해 `docs/PRD.md`의 1.0 줄과 설치 안내의 "보증하는 환경"을 다시 읽어 맞춘다. 문서가 아주 많은 지식베이스에서 재색인을 누를 때 시간 초과가 보일 수 있다는 것도 든다.
- [x] 이 기능의 단락 원고(`docs/release-notes/features/release-0-1.md`)를 쓴다. 운영자의 말로 한 단락, 400자 이하다. 끝 줄은 여기서 적지 않는다. 12가 적는다.
- [x] 업그레이드 원고는 줄이거나 빼지 않는다. 도구로 0.1.0의 노트를 만들어 그동안의 업그레이드 안내가 모두 실리는지 본다(스토리 37). 만든 노트의 길이를 적는다.
- [x] 설치 안내의 "업그레이드"에, 건너뛴 릴리스가 있으면 그 노트들의 "업그레이드할 때 할 일"도 오래된 것부터 읽으라는 말을 더한다.
- [x] 소개 글이 드는 파일 형식이 서버가 받는 형식과 같은지 보는 시험을 `tests/tools/test_deploy_guide.py`에 더한다.
- [x] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)이 초록이다. 형식을 고쳤으면 웹 검사(`pnpm -C web verify`)도 초록이다.

## Comments

### 연동 형식의 둘째 훑기 (2027-01-01)

**훑은 커밋.** dev의 머리 `52a67d6b`를 첫 훑기의 커밋 `65c91d5f`와 견줬다.

**방법.** 프로브 `contract-sweep`을 다시 돌린 출력(`.scratch/release-0-1/probes/contract-sweep/sweep_out_52a67d6b.txt`)을 첫 출력 `sweep_out.txt`와 `diff`로 견줬다. `git diff 65c91d5f 52a67d6b -- openapi.json`의 차이는 동작, 매개변수, 스키마의 칸 단위로, 응답의 배열 칸과 수를 세는 칸은 한 목록으로, 커밋하지 않은 임시 스크립트로 뽑아 손으로 봤다.

**결과: 칸 둘의 이름을 고쳤다.** 처음에는 이 훑기가 둘을 놓쳤고 셀프 리뷰(티켓·명세 축)가 찾았다.

| 고친 칸 | 새 이름 | 까닭 |
|---|---|---|
| `EvaluationDropResponse.threshold` | `drop_threshold` | 같은 값을 일정의 요청과 응답은 `drop_threshold`로 적는다 |
| `BaselineComparisonResponse.baseline_stages`(단계 이름의 배열) | `baseline_measured_stages` | 평가 짝의 `baseline_stages`는 단계별 지표의 객체라, 이름이 같고 형식이 달랐다. 짝 목록의 응답에는 둘이 함께 실렸다 |

**느낌표와 업그레이드 원고를 싣지 않았다.** 두 칸은 `0.1.0-rc.7`의 `openapi.json`에 없어 어느 릴리스에도 실린 적이 없다(손으로 봤다). 운영자가 손댈 것이 없으므로 `docs/constitution/operations.md`의 "느낌표의 기준"에 들지 않는다. 이 티켓의 "형식을 바꾸면 느낌표와 업그레이드 원고를 함께 싣는다"와는 글자로 다르다.

**첫 훑기 뒤에 바뀐 것.**

- 동작이 105개에서 108개가 됐다. 새 동작은 `list_evaluation_attention`, `list_evaluation_candidates`, `add_evaluation_candidate_evidence`다.
- 모르는 이름을 거절하지 않는 요청 본문이 9개에서 0개가 됐다(티켓 01).
- 목록 칸 넷의 이름이 바뀌고 검색 결과의 `access_groups`가 없어졌다(티켓 02).
- 응답에 칸이 늘었다. 대시보드의 `search_copy`와 `evaluation_attention`, 지식베이스 상세의 `search_copy`, 평가 짝의 `recent_runs`와 `baseline_stages`, 판정의 `candidate_count`, 검색 시험 503의 `cause`, 새 후보 목록의 칸들이다.
- 오류 코드 넷이 늘었다(`search_copy_unavailable`, `evaluation_candidate_not_found`, `evaluation_query_changed`, `too_many_evidence`).
- 검색 도구(MCP)에서 달라진 것은 `format_version`과 `block_kind`의 설명, `access_groups` 삭제뿐이다.

**물음 셋.**

- 늘 비어 있거나 "지금은"이라고 적힌 칸: 새로 생긴 것은 `SearchUnavailableProblem.type` 하나다. 다른 오류 응답의 `type`과 같은 표준 칸이라 둔다.
- 뒤의 기능이 지우거나 뜻을 바꾸기로 한 칸: 끝 줄이 없는 기능의 명세와 계획을 새 칸의 이름으로 grep했다. change-log가 `add_evaluation_candidate_evidence`를 기록할 일로 적었을 뿐이고, 지우거나 뜻을 바꾸는 것은 찾지 못했다.
- 이름의 꼴: 목록 응답 20개의 배열은 모두 대상의 이름이고, 전체 수를 싣는 목록의 칸은 모두 `total`이다. 고친 둘 밖에 아래 다섯이 꼴이 달라 보이지만 그대로 둔다. 이름이 같고 형식이 다른 칸도 뽑았는데, 고친 `baseline_stages`와 아래 `added`를 빼면 `kind`, `status`, `code`처럼 대상마다 뜻이 다른 이름이다.

**그대로 두기로 한 것과 까닭.**

| 칸 | 다른 곳의 꼴 | 두는 까닭 |
|---|---|---|
| 검색 사본의 `state`(`SearchCopyProgressResponse`, `PreparingKnowledgeBaseResponse`) | 대부분 `status` | qdrant-search 명세가 Qdrant의 것은 "상태", 사본의 것은 "모습"이라는 다른 말로 적었다(읽었다). `AccountSummary.state`도 이미 있다 |
| `total_chunks`, `filled_chunks` | 재색인과 평가의 진행은 `total` | 목록의 전체 수가 아니라 진행의 칸이다. `total_bytes`, `remaining_documents`처럼 무엇의 수인지 붙인 칸이 이미 있다 |
| `evaluation_attention` | 목록의 배열은 복수형 | "attention"은 복수형으로 쓰지 않는 낱말이다. 동작과 경로와 대시보드 칸이 같은 이름이다 |
| 후보 추가 경로의 `{hit_id}` | 다른 경로는 대상의 이름(`run_id`, `set_id`) | 요청에는 값만 실리고 이름은 실리지 않아, 0.1.0 뒤에 바꿔도 호출이 깨지지 않는다. 이름이 보이는 곳은 형식 문서와 값이 틀렸을 때의 `errors[].loc`이다. eval-screen 명세가 적은 이름이다 |
| 후보의 `added.at`, `added.by` | 실행의 `requested_at`, `started_by` | 추가한 적이 없으면 둘이 함께 없으므로 `added` 하나로 묶었다. 동기화 기록의 `added`는 더한 문서의 수지만 대상이 다르다 |

`EvaluationDropResponse.stage`가 정해진 값의 목록이 아닌 글자 칸인 것은, 첫 훑기 때부터 있던 `EvaluationComparisonResponse.stage`, `EvaluationPairLatestRunResponse.stage`와 같은 꼴이다.

### 0.1.0의 릴리스 노트

`52a67d6b`에 이 티켓의 원고를 얹은 임시 커밋으로 `uv run python tools/release.py notes --number 0.1.0 --head <임시 커밋> --contract-versions <rag-engine --version의 둘째 줄부터를 담은 파일>`을 돌렸다(손으로 봤다). 노트는 51,054자이고 그 가운데 "업그레이드할 때 할 일"이 35,944자다. 업그레이드 원고 31개와 기능 단락 10개의 글이 모두 실렸고 소개 글도 실렸다.
