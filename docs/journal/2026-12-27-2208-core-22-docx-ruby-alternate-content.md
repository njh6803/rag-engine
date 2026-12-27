# core 22: DOCX의 덧말 본말과 호환 대체 블록 안 글을 읽는다 · 2026-12-27

`next-session` 지시문으로 연 세션이다. 브랜치 `feature/22-docx-ruby-alternate-content-text`는 `origin/dev`(`0043cd2c`)에서 땄고 워크트리 `.claude/worktrees/22-docx-ruby-alternate-content-text`에서 했다. 티켓은 `.scratch/core/issues/22-docx-ruby-alternate-content-text.md`다.

## 시험

- 구현 전 빨강: `tests/adapters/test_docx_parser.py`에서 20개 실패, 69개 통과. 리뷰를 반영하며 더한 "그림만 올리는 대체 블록" 시험도 고치기 전에 1개 실패, 87개 통과였다.
- 고친 뒤 초록: 같은 파일 88개 통과. `ruff check`, `ruff format --check`, `pyright`(오류 0), `lint-imports`(2개 지킴, 0개 깨짐), `check_type_escapes.py`(종료 코드 0)도 초록이다.
- 처음에는 `w:br`의 `w:type`이 잘못된 값이면 python-docx가 예외를 낸다고 짐작하고 막는 코드를 넣었는데, 시험을 돌리니 빈 문자열을 돌려줄 뿐이었다. 그 코드와 시험은 지웠다.

## 셀프 리뷰

base `0043cd2c`, 고친 파일 3개와 미추적 1개(일지), 커밋 0개. 두 축 모두 pytest를 돌리지 않았다.

### Standards (Critical 0, Major 0, Minor 3, Nit 4)

| # | 지적 | 판정 |
|---|---|---|
| 1 | `_choose_branch` 독스트링과 시험의 `_emoji`가 확인한 근거 없는 Word의 이모지 저장 꼴을 사실로 적었다 | 고침. 독스트링에서 Word 이야기를 빼고, 근거를 `mc:Fallback`의 역할(새 갈래를 모르는 읽기 프로그램 몫)로 적었다. 이모지 꼴은 확인하지 않은 일반 지식이라 아래 "규격 확인"에 적었다 |
| 2 | `_lift_base` 독스트링의 "낱말 가운데에 덧말이 끼면 본말로 찾을 수 없다"가 지금 코드의 한계로 읽힌다 | 고침. 덧말을 함께 실으면 본말 사이에 끼기 때문이라고 적었다 |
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
- `mc:Choice`의 `Requires`와 "앞의 `Choice`가 하나도 맞지 않을 때 읽는 것이 `Fallback`"은 OpenOffice 위키(`OOXML/Markup_Compatibility_and_Extensibility`)의 가공본이다. ISO/IEC 29500-3 원문은 403으로 읽지 못했다.
- Word가 이모지를 새 갈래에 글자 코드(`w16se:symEx`), 옛 갈래에 글자로 적는다는 것은 일반 지식이고 확인하지 않았다. 결정은 이것에 기대지 않는다.
