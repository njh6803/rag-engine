# core 22: DOCX의 덧말 본말과 호환 대체 블록 안 글을 읽는다 · 2026-12-27

`next-session` 지시문으로 연 세션이다. 브랜치 `feature/22-docx-ruby-alternate-content-text`는 `origin/dev`(`0043cd2c`)에서 땄고 워크트리 `.claude/worktrees/22-docx-ruby-alternate-content-text`에서 했다. 티켓은 `.scratch/core/issues/22-docx-ruby-alternate-content-text.md`다.

## 시험

- 구현 전 빨강: `tests/adapters/test_docx_parser.py`에서 20개 실패, 69개 통과. 리뷰를 반영하며 더한 "그림만 올리는 대체 블록" 시험도 고치기 전에 1개 실패, 87개 통과였다.
- 고친 뒤 초록: 같은 파일 88개 통과. `ruff check`, `ruff format --check`, `pyright`(오류 0), `lint-imports`(2개 지킴, 0개 깨짐), `check_type_escapes.py`(종료 코드 0)도 초록이다.
- 처음에는 `w:br`의 `w:type`이 잘못된 값이면 python-docx가 예외를 낸다고 짐작하고 막는 코드를 넣었는데, 시험을 돌리니 빈 문자열을 돌려줄 뿐이었다. 그 코드와 시험은 지웠다.
- PR 직전 리뷰의 두 지적을 고치기 전에 더한 시험 3개가 실패했고(`'바깥 안쪽' != '바깥'`), 고친 뒤 같은 파일 91개가 통과했다.
- 첫 변이 표(`7438e655`) 실행은 5개 모두 빨강이었다. 1번은 core 19의 시험이 먼저 실패해 적어 둔 표지가 나오지 않았고, `-k`로 겨눈 시험만 돌리게 표를 고쳤다.
- 고친 표의 1·3·6·7번을 `941ce677`에서 다시 돌려 4개 모두 기대대로 빨강이었다.
- `origin/dev`를 두 번 합쳤다(`6911c545`, `9967cf7d`. 충돌 없음). 합칠 때마다 `tests/test_plan_status.py` 13개가 통과했다.
- 커밋 `7438e655`의 pre-commit에서 pytest를 포함한 검사가 모두 통과했다(20분 12초).

## 셀프 리뷰

base `0043cd2c`, 고친 파일 3개와 미추적 1개(일지), 커밋 0개. 두 축 모두 pytest를 돌리지 않았다.

### Standards (Critical 0, Major 0, Minor 3, Nit 4)

| # | 지적 | 판정 |
|---|---|---|
| 1 | `_choose_branch` 독스트링과 시험의 `_emoji`가 확인한 근거 없는 Word의 이모지 저장 꼴을 사실로 적었다 | 고침. 독스트링에서 Word 이야기를 빼고, 근거를 `mc:Fallback`의 역할(새 갈래를 모르는 읽기 프로그램 몫)로 적었다. 이모지 꼴은 확인하지 않은 일반 지식이라 아래 "규격 확인"에 적었다 |
| 2 | `_lift_base` 독스트링에 적은, 낱말 가운데에 덧말이 끼면 본말로 찾을 수 없다는 문장이 지금 코드의 한계로 읽힌다 | 고침. 덧말을 함께 실으면 본말 사이에 끼기 때문이라고 적었다 |
| 3 | 덧말만 있는 문서도 깨진 표시를 지우는 단계를 타서 결과가 바뀐다(덧말은 글 안의 것만 옮겨 깨진 것을 드러내지 않는다) | 고침. 조건에서 `rubies`를 뺐다 |
| 4 | Nit. 시험의 "새 쪽/옛 쪽"이 소스의 "갈래"와 다르고 `_BROKEN_HIDDEN_BEFORE`가 `_HIDDEN`과 뜻이 다르다 | 고침. "새 갈래/옛 갈래", `_BROKEN_NEWLY_READ` |
| 5 | Nit. 찾고 바꾸는 루프가 셋 반복된다 | 남김. 질의와 함수가 서로 달라 표로 접으면 읽기 어렵다 |
| 6 | Nit. 주석만 든 `mc:Fallback`은 비었다고 보지 않는다 | 남김. Word가 그렇게 쓸 것 같지 않고, 손상은 그 블록 글이 안 실리는 것(전과 같음)이다 |
| 7 | 티켓 Comments에 두 결정과 규격 확인이 없다 | 고침 |

### Spec (Critical 0, Major 1, Minor 2, Nit 2)

| # | 지적 | 판정 |
|---|---|---|
| 1 | Major. 규격 확인을 하지 못한 사실과 티켓이 "정하는 것"으로 남긴 두 결정의 까닭이 어디에도 없다 | 고침. 아래 "규격 확인"과 티켓 Comments에 적었다 |
| 2 | 확인하지 않은 Word의 이모지 꼴을 사실로 적었다(Standards 1과 같다) | 고침 |
| 3 | 그림뿐인 대체 블록이 있어도 표를 모두 훑는다. 리뷰어가 한 번씩 잰 값으로 세로 합침 200행 표가 1.8초에서 3.9초, 글상자 안 400행 표가 0.01초에서 12.4초였다 | 고침. 대체 블록이 그림만 올렸으면 깨진 표시를 지우는 단계를 타지 않는다. 감싼 요소와 글상자 표가 함께 있는 문서는 core 19부터 훑던 것이라 그대로 둔다 |
| 4 | Nit. `mc:Fallback`에 빈 `w:r`이나 주석만 있으면 비었다고 보지 않는다 | 남김. Standards 6과 같다 |
| 5 | Nit. 덧말이나 도형이 있는 문서에서 합침이 깨진 안쪽 표의 글이 늘어난다 | 고침. Standards 3과 위 3의 반영으로 덧말만 있거나 그림만 올린 문서는 전과 같이 읽는다. 시험 둘을 더했다 |

## 규격 확인

티켓은 "규격 원문이나 Word가 저장한 파일로" 확인하라고 적었는데 **원문과 Word 파일 둘 다 보지 못했다.** 이 PC에는 Word가 없다.

- `w:ruby`가 `w:r`의 자식이고 `rubyPr`, `rt`, `rubyBase`를 두며 `rubyBase`가 `w:r`, `w:ins`, `w:del` 등을 담는다는 것은 Microsoft Learn의 Open XML SDK 클래스 페이지(`wordprocessing.ruby`, `rubybase`)를 WebFetch의 가공본으로 읽었다.
- `mc:Choice`의 `Requires`와, 앞의 `Choice`가 하나도 맞지 않을 때 `Fallback`을 읽는다는 규칙은 OpenOffice 위키(`OOXML/Markup_Compatibility_and_Extensibility`)의 가공본이다. ISO/IEC 29500-3 원문은 403으로 읽지 못했다.
- Word가 이모지를 새 갈래에 글자 코드(`w16se:symEx`), 옛 갈래에 글자로 적는다는 것은 일반 지식이고 확인하지 않았다. 결정은 이것에 기대지 않는다.

## PR 직전 리뷰

`coderabbit-review`가 CodeRabbit CLI 0.7.5로 `0043cd2c` 뒤의 변경을 보았다(`review_completed`, 파일 5개). `coderabbit auth status`는 `Plan: Free`, `Seat: not assigned`였고 리뷰는 끝까지 돌았다. 지적 2건은 둘 다 Minor이고 유효하다고 판정해 고쳤다. Critical과 Major는 없다. 고친 방법은 읽는 자리(본문에 닿고 그림 안이 아닌 자리)에 올린 것만 세고, 그림만 든 `w:r`은 그림으로 보는 것이다. 보고의 재현은 변이 표 실행과 겹쳤을 수 있어 본 세션의 시험으로 다시 확인했다.

| # | 지적 | 판정 |
|---|---|---|
| 1 | 버리는 `mc:Choice` 안이나 읽지 않는 글상자 안에 겹친 `mc:AlternateContent`도 글을 드러냈다고 센다. 그러면 깨진 표시를 지우는 단계를 타서, 깨진 안쪽 표의 글이 전보다 늘고 표를 모두 훑는다 | 고침 |
| 2 | 대체 블록이 문단 바로 아래에서 그림만 든 `w:r`을 감싸면 그림이 아닌 것을 올렸다고 판정한다. Word가 이 꼴로 저장하는지는 확인하지 않았다 | 고침 |

## 회고

후보 8개: 승인 3개, 기각 5개, 사용자에게 넘긴 것 0개. 만료할 대기열 항목은 없었다(작업 폴더와 `origin/dev` 기준 둘 다).

| 후보 | 판정 | 근거 |
|---|---|---|
| 커밋 뒤 세션이 멈춰, 따로 치려던 DB 내림이 안 돌아 컨테이너가 다음 날까지 떠 있었다(중재 세션이 알렸다) | 승인 | 새 항목 `test-db-left-up-after-session-stop` 1회차 |
| 리뷰 서브에이전트가 재현을 돌리는 때와 변이 표 실행이 겹쳤을 수 있다 | 승인 | 새 항목 `review-reads-tree-during-mutate`. 만료한 `pytest-during-mutate`의 2회차 |
| 티켓을 `in-progress`로 바꾸기 전에 시험과 파서를 고쳤다(리뷰 전에 스스로 알았다) | 승인 | 새 항목 `ticket-status-set-after-coding` 1회차 |
| 판정 명령을 파이프와 체인 뒤에 두고, 뒤처진 채 푸시하려 했다 | 기각 | 이미 있는 훅이 그 자리에서 알리고 막았다 |
| 확인하지 않은 Word의 이모지 꼴을 사실로 적고 규격 확인을 적지 않았다 | 기각 | 셀프 리뷰가 제 몫을 했다 |
| 드러난 글의 판정에 빈틈 둘이 남았다 | 기각 | PR 직전 리뷰가 제 몫을 했다 |
| 잘못된 `w:br` 값이 예외를 낸다고 짐작했다 | 기각 | 시험을 먼저 써서 바로 드러났다 |
| 변이 1번의 표지가 어긋났다 | 기각 | 변이 도구가 알렸다 |

## 다음

- 이 티켓은 [PR 281](https://github.com/njh6803/rag-engine/pull/281)이다.
- 이미 색인한 DOCX는 **다시 올려야** 빠졌던 글이 들어간다. 파서 판이 그대로라 재색인은 저장해 둔 파싱 결과를 다시 쓴다.
- 규격 원문이나 Word가 저장한 파일을 구하게 되면 덧말과 `mc:AlternateContent`의 XML 꼴을 대 본다. 덧말의 음으로는 검색되지 않는 것은 정한 것이다.
- 같은 기능의 core 21(`.scratch/core/issues/21-reschedule-meets-reconcile-insert.md`)은 나란히 연 다른 세션이 맡고 있다.
