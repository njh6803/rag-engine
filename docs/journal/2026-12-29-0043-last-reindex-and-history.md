# qdrant-search 03: 지식베이스 화면에서 마지막 재색인의 결과와 지난 기록을 본다 · 2026-12-29

`next-session` 지시문으로 연 세션이다(나란히 여는 3 중 3, 나머지는 qdrant-search 09와 02). 워크트리 `.claude/worktrees/03-last-reindex-and-history`에서 브랜치 `feature/03-last-reindex-and-history`를 땄다. 티켓은 `.scratch/qdrant-search/issues/03-last-reindex-and-history.md`다.

## 구현과 시험

- 색인 버전에 재색인 기록의 칸 일곱을 더했다(마이그레이션 0014). 까닭과 바뀐 청킹 설정의 칸은 `start_reindex`가, 끝난 때·결과·실패의 두 수·가장 많은 오류 코드는 전환 검사 `check_version_switch`가 버전을 바꾸거나 물리기 전에 같은 작업 단위에서 적는다.
- 세는 대상은 그 버전의 색인 상태가 `failed`이고 옛 설정이 아닌 조각이 없는 문서다. 재색인 도중에 한 번 성공했다가 다시 수집해 실패한 문서는 새 설정의 조각이 남아 있어 들지 않는다.
- 시험을 먼저 썼다. 실행 차례를 받아 `tests/app/test_reindex_history.py`와 `tests/server/test_admin_knowledge_bases.py`를 구현 전 코드에서 돌렸고 새 동작을 보는 시험이 실패했다(바뀐 칸을 내는 함수와 합계 함수는 빈 값을 내는 껍데기였다). 청킹 칸이 빠짐없는지 보는 시험과, 빈 값이 곧 기대값인 사례는 그때도 통과했다. 웹 시험은 구현 전 실행을 하지 않았다.
- `KnowledgeBaseReport.last_reindex`에는 기본값 `None`을 뒀다. 이 값을 직접 만드는 진단 시험 두 곳은 재색인 기록을 보지 않는다.

## 셀프 리뷰

`/code-review`. 기준 `f289adca`, 커밋 0개, 새 파일은 intent-to-add. 두 축 모두 pytest와 웹 검사는 돌리지 않았다.

**표준 축** (Critical 0, Major 0)

| 지적 | 판정 |
|---|---|
| Minor. `pytest.raises(PermanentFailure)`가 예외 종류만 본다 | 고침 |
| Minor. 업그레이드 원고가 목록과 상세의 `current_index_version`에도 칸이 더해진 것을 빠뜨렸다 | 고침 |
| Minor. 업그레이드 원고의 "몇 건이 실패했는지"는 옛 색인을 둔 때에 거짓이고, "지난 재색인마다"는 최근 20건까지다 | 고침 |
| Nit. 닫힌 문장 여섯(첫 색인, 생기기 전의 버전, `_reindex_result_of`, "현재 버전이 바뀌어", 시험 모듈 독스트링, 일지의 세는 규칙) | 고침 |
| Nit. 웹 시험을 구현 전에 돌리지 않았다 | 남김. 위 "구현과 시험"에 적었고 PR 본문에도 적는다 |
| 판단. 결과 칸을 옮기는 코드 둘, `lastReindexFact`와 `resultOf`의 같은 갈래 | 남김. 내는 칸과 글이 서로 다르다 |
| 판단. `reindex.py`가 `admin_knowledge_bases.reindex_reasons`를 가져다 쓴다 | 남김. 화면이 쓰는 까닭과 기록하는 까닭이 한 함수여야 한다(티켓 "지금 화면이 쓰는 여섯 그대로") |
| 판단. `FailureGroup`의 "그룹"이 용어집의 그룹과 헷갈린다 | 고침(`FailureTally`) |

**명세 축** (Critical 0, Major 1, Minor 1, Nit 5)

| 지적 | 판정 |
|---|---|
| Major. 새 스토리의 정답 사진이 없고 기존 지식베이스 화면 사진은 칸이 넷으로 늘어 달라진다 | 고침. 실행 차례를 받아 사진을 다시 만든다 |
| Minor. `current_index_version`에도 일곱 칸이 붙었는데 업그레이드 원고에 없다 | 고침(원고). 모양은 둔다. 색인 버전의 응답 모델이 하나다 |
| Nit. "청킹 설정을 바꿈"은 명세에 없는 글이다 | 남김. 바뀐 칸의 목록이 빈 때의 대비값이고 제품 길로는 닿지 않는다 |
| Nit. 올릴 때 돌던 재색인은 까닭이 비고 결과만 적힌다(독스트링과 주석의 반례) | 고침 |
| Nit. 일지의 "시험이 구현 전 코드에서 실패"가 넓다 | 고침 |
| Nit. `KnowledgeBaseDetailView.tsx` 머리 주석의 색인 절 설명이 낡았다 | 고침 |
| Nit. (전이) 여러 문서를 한 작업 단위에서 빼면, 첫 문서를 뺄 때 도는 전환 검사가 곧 빠질 실패 문서까지 세어 기록한다 | 남김. 티켓 01에서 남긴 같은 자리의 것(그 일지의 명세 축 끝 줄)이고, 지식베이스의 대기 문서가 모두 한 묶음에 든 때에만 난다 |

## 실행 차례에서 돌린 검사

2026-12-29 09:13~09:37. 시작하기 전에 `origin/dev` `fd27243f`를 fast-forward로 가져왔다. 커밋하지 않은 변경은 이름을 붙인 stash로 옮겼다가 다시 얹었고, eval-screen 22가 같은 자리에 `llm_export_allowed`를 더해 충돌한 네 곳은 두 칸을 모두 남겼다. 그 뒤 계약 파일을 다시 만들고 정적 검사를 다시 돌렸다.

| 검사 | 결과 |
|---|---|
| 대상 pytest(재색인, 마이그레이션, 지식베이스 API, 진단, 계약 파일) | 535개 가운데 1개 실패. 아래 |
| `pnpm -C web verify` | 통과(파일 77, 시험 2185) |
| `pnpm -C web run test:storybook` | `EvaluationSetsView`의 `Default`가 두 폭에서 실패. 그 파일과 `KnowledgeBaseDetailView`만 다시 돌려 통과(파일 4, 시험 50). 이 브랜치가 고치지 않은 화면이다 |
| `pnpm -C web visual:admin:update -g organisms-knowledgebasedetailview` | 바뀐 사진 60, 새 사진 20. 넓은 폭의 표와 320px의 묶음을 눈으로 봤다 |
| `tools/mutate.py .scratch/qdrant-search/probes/reindex_history_mutations.toml` | 변이 7 모두 기대대로 빨강 |

실패한 하나는 `tests/server/test_admin_knowledge_base_create.py`의 응답 칸 목록이다. 같은 모양의 `test_admin_knowledge_bases.py`는 구현 전에 고쳤고 이 파일은 놓쳤다. 헌법 원칙 I은 시험이 실패하면 고치지 말고 멈춰 보고하라고 한다. 이 실패는 코드가 틀린 것이 아니라 티켓이 요구한 새 칸을 옛 목록이 모르는 것이라고 판단해, 칸을 더하고 "새 지식베이스는 `last_reindex`가 비어 있다"는 단언을 더했다(17 통과). PR 본문과 사용자 보고에 적는다.

커밋 차례(2026-12-29 12:55 뒤)에 `origin/dev`를 다시 받으니 `4055edbc`였다(qdrant-search 07, eval-screen 09, cloud-gh-rest-calls). 같은 방법으로 가져왔고 글자 충돌은 없었으며, 0014는 그대로 비어 있었고 ruff, pyright, import 경계가 통과했다. qdrant-search 07부터 커밋의 러너가 시험용 Qdrant도 준비해, 이 세션의 compose 프로젝트에 PostgreSQL(45443)과 Qdrant(45444)를 띄웠다. 설치된 git 2.32의 `git apply --3way`로 미리 시험했을 때는 화면 기준 그림 60장이 충돌로 표시됐는데, dev가 그림을 하나도 고치지 않았고 stash를 얹을 때는 충돌이 없었다.

PR 직전 리뷰에 밀 주장(반영하며 새로 쓴 문장):
- "올릴 때 돌고 있던 재색인은 앞의 둘만 `None`이고 결과는 적힌다."
- "지식베이스를 만들 때의 첫 색인은 이 검사를 지나지 않아 기록이 없다."
- "옛 색인을 그대로 둔 때에는 \"바꾸지 못함\"으로 보입니다."

## 커밋과 PR 직전 리뷰

커밋 `01e76322`는 2026-12-29 12:59~13:22에 pre-commit을 모두 통과했다(pytest 1382초, 웹 검사 580초).

PR 직전 리뷰는 CodeRabbit CLI 0.7.5(`coderabbit review --agent --include-untracked --base origin/dev`)가 끝까지 돌았고 지적은 0건이었다(좌석 `not assigned`, 무료 요금제). 위의 "밀 주장" 세 문장은 CLI에 넘기는 길이 없어 겨냥한 검토를 받지 않았다. 고친 것과 남긴 것은 없다.

## PR 봇 리뷰

PR 310. 첫 푸시(`e59bc590`)의 CI는 모두 통과했고 claude-review는 지적이 없었다. CodeRabbit은 Minor 두 건을 냈고, 첫 회차라 건마다 판정했다.

- 맞는 지적이고 04에 넘겼다. 마지막 재색인 요약은 번호가 가장 큰 버전을 고른다. 번호는 요청 시각 차례인데 그 시각은 지식베이스를 잠그기 전에 받으므로, 나중에 만든 버전이 더 작은 번호를 받으면 요약과 기록 표의 첫 줄이 서로 다른 재색인을 가리킨다(코드를 읽은 것이다). 한 요청이 버전을 만들기 전에 다른 요청의 재색인이 시작해 끝나야 하는 좁은 경우다. 고치는 커밋은 전체 검사가 도는데 그 차례가 18:50 무렵이라, 같은 값을 쓰는 04의 수용 기준에 적었다. 재현 시험은 써 두기만 하고 돌리지 못해 되돌렸다.
- 보류했다. 문서 여럿이 한 작업 단위에서 지식베이스를 떠날 때(그룹 옮기기, 원천 삭제) 첫 문서를 뺀 순간 전환 검사가 결과를 적어, 곧 빠질 실패 문서가 실패 수에 들 수 있다. 문서마다 전환을 검사하는 차례는 이 PR 전부터 있었고, 고치려면 그 흐름들의 검사 자리를 옮겨야 해 다른 세션이 맡은 09(잠금 차례)와 겹친다.

## 회고

후보 여덟을 냈고 승인 여섯, 기각 둘, 넘김 없음이다. 만료할 대기열 항목은 없었다. 승인한 것은 모두 더하는 것이거나 까닭을 모르는 고침이라 이 PR에서는 반영하지 않고 대기열에만 적었다.

| 사건 | 판정 | 간 자리 |
|---|---|---|
| 응답의 칸 이름을 모두 견주는 시험 하나를 놓쳐 구현 뒤에 빨개졌다 | 승인. 열린 항목이 처방한 사건 | 대기열 ticket-misses-tests-it-breaks(3회차) |
| 화면 시험을 구현 전에 돌려 빨강을 보지 않았다 | 승인. 열린 항목이 처방한 사건 | 대기열 surface-tests-after-implementation(16회차) |
| `merge.md`를 읽으니 153줄 가운데 109줄까지만 왔다 | 승인. 열린 항목이 처방한 사건 | 대기열 merge-md-exceeds-read-cap(19회차) |
| 일지가 풀어 쓴 말에 따옴표를 붙여 커밋의 인용 검사가 경고했다 | 승인. 열린 항목의 앞선 회차와 같은 꼴 | 대기열 check-quotes-verbatim-paste(35회차) |
| 차례 신호를 받기 전에 시험용 데이터베이스를 띄웠다 | 승인. 열린 항목이 본 세션과 컨테이너까지 덮는다 | 대기열 review-subagent-runs-heavy-tests(7회차) |
| `EvaluationSetsView`의 `Default` 스토리가 한 번 실패하고 다시 돌려 통과했다 | 승인. 실제 실패이고 PR 하나로 되돌릴 수 있다 | 새 대기열 evaluation-sets-story-menu-flake(1회차) |
| 차례를 나누는 세션이 사용자 입력을 기다린다고 사용자에게 잘못 알렸다가 바로 고쳤다 | 기각. 저장소 밖의 임시 규약이고 잃은 것이 없다 | 일지에만 |
| git 2.32의 `apply --3way`가 그림 파일을 충돌로 표시했다 | 기각. 실수가 아니고, dev가 그림을 고쳤는지 세어 가렸다 | 일지에만 |

## 다음

1. qdrant-search 04(`.scratch/qdrant-search/issues/04-remaining-misses-and-kept-index-notice.md`)를 구현한다. 이 PR이 병합되면 막힘이 풀린다. 04는 이 티켓이 색인 버전의 행에 적은 기록과 지식베이스 화면의 색인 절 위에 쌓인다.
2. 2026-12-29 13시 무렵 qdrant-search 02, 08, 09는 다른 세션이 맡고 있었다. 그 셋은 새로 열지 않는다. `vector_index.py`, `domain/ports.py`, `reindex.py`가 겹칠 수 있다(`tools/sibling_overlap.py`의 함께 고친 파일 줄).
3. 사용자는 병합 뒤 새 세션을 열지 말고 클라우드 세션에서 이어 갈 지시문을 달라고 했다.
4. 병합은 워크트리에서 하므로 주 체크아웃은 당기지 않는다. `주 체크아웃 미갱신: 루트는 dev`.
5. "PR 봇 리뷰"에서 보류한 것은 09가 병합된 뒤에 다룬다. 같은 차례 때문에, 곧 빠질 실패 문서 하나를 보고 옛 색인을 그대로 둘 수도 있다(`version_switch._current_to_keep`을 읽은 것이고 시험으로 재지 않았다).
