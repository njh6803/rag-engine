# core 19: DOCX의 감싼 요소 안 글을 읽는다 · 2026-12-27

`next-session` 지시문으로 연 세션이다. 브랜치 `feature/19-docx-wrapped-text`는 `origin/dev`(`9e6e4291`)에서 땄고 워크트리 `.claude/worktrees/19-docx-wrapped-text`에서 했다. 티켓은 `.scratch/core/issues/19-docx-wrapped-text.md`다.

## 구현

- 파서는 글을 읽는 코드를 그대로 두고, 읽기 전에 본문 XML에서 감싸는 요소를 벗겨 안의 내용을 그 자리에 올린다. 그래서 python-docx의 세로 합침 계산이 감싼 경계를 넘어서도 그대로 돈다. 티켓의 "직접 풀어야 한다"와 다른 길이고, 티켓 Comments에 적었다.
- 벗기면 전에는 읽지 않던 깨진 표시가 보이므로, 감싼 요소가 있는 문서에서만 읽다가 실패하게 하는 표시를 먼저 지운다.
- 구현 전 파서 시험은 34 failed, 19 passed였다.
- **규격 확인.** 티켓은 "규격 원문이나 Word가 저장한 파일로" 확인하라고 적었는데 **둘 다 하지 못했다.** 이 PC에는 Word가 없다. 규격은 Microsoft Learn의 Open XML SDK 클래스 페이지(`showingplaceholder`, `docpartgallery`, `sdtcontentdocpartobject`, `movefromrun`)가 ISO/IEC 29500-1을 인용한 것을 WebFetch의 가공본으로 읽었다. 갤러리 값 `Table of Contents`는 그 페이지들에 없어 OpenXmlPowerTools의 `ReferenceAdder.AddToc`가 그 값을 쓰는 것만 봤다. `w:val`의 `false`·`0`·`off`가 꺼짐이라는 것은 §17.17.4의 불리언 정의에서 추론한 것이다.

## 셀프 리뷰

base `9e6e4291`, 고친 파일 5개와 미추적 2개, 커밋 0개. 두 축 모두 pytest를 돌리지 않았다. 두 축 모두 Critical·Major는 0건이다.

### Standards (Minor 6, Nit 3)

| # | 지적 | 판정 |
|---|---|---|
| 1 | `_XmlElement` 독스트링의 "`xpath`는 문서 요소에서만 부른다"는 거짓이다(`w:tbl`에서도 부른다) | 고침. 새 문장: "`w:` 접두를 아는 `xpath`는 python-docx가 등록한 요소에만 있어, 등록하지 않은 요소(`w:sdt` 등)에서는 부르지 않는다." |
| 2 | 자식이 없는 `w:ins` 추적 표시도 감싼 요소로 세어, 감싸는 요소가 없는 문서의 결과가 바뀐다 | 고침(명세 축 3과 같다). `_FIND_WRAPPERS`에 `[*]`를 되돌렸다. 앞서 단순화한다고 뺀 조건이다. 새 주석: "자식이 없는 것은 아무것도 감싸지 않는 추적 표시(행이나 문단 기호의 `w:ins`)라 그대로 둔다." |
| 3 | `w:ruby/w:rubyBase`(덧말의 본말)와 `mc:AlternateContent` 안 글은 전에도 지금도 빠진다. 모듈 독스트링의 "감싸기만 하는 요소는 벗긴다"가 넓다 | 독스트링만 고침("감싸기만 하는 요소(`_WRAPPERS`)는"). 두 요소를 읽는 일은 남긴다: 본말·대체 내용 가운데 무엇을 읽을지 골라야 해서 벗기기만으로 안 되고, 티켓이 잰 목록 밖이다. 아래 "다음"에 적는다 |
| 4 | Nit. `_rows_resolve`의 "칸 수 표시가 깨졌으면"과 달리 `gridSpan` 0·-1은 예외 없이 칸이 사라진다 | 독스트링만 고침. 새 문장: "합침 칸 수에 값이 없거나 숫자가 아니면 낼 수 없다." 0·-1의 동작은 감싸지 않은 표와 같아 바꾸지 않았다 |
| 5 | `_unwrap_body`·`_drop_broken_marks`가 인자를 변형한다(`CODING_STANDARDS.md` "출력 인자를 쓰지 않는다") | 고침. `_unwrap_body(document)`를 바이트를 받아 문서를 돌려주는 `_open_document(data)`로 바꿨다. 안쪽 도우미가 XML 트리를 그 자리에서 고치는 것은 남긴다: 함수가 방금 연 트리이고, 복사본을 만들어도 얻는 것이 없다 |
| 6 | Nit. `_is_hidden`은 Word의 "숨김 글"로 읽힌다 | 고침. `_is_omitted` |
| 7 | 시험 이름이 동작과 다르다(싣는 경우를 담은 "싣지 않는다", 문단 스타일을 담은 "표가 깨졌어도") | 고침 |
| 8 | 목차가 아닌 `docPartGallery` 컨트롤을 싣는 시험이 없다 | 고침. 시험 하나와 변이 하나를 더했다 |
| 9 | 규격 확인 근거가 웹 가공본과 제3자 소스뿐이다. 티켓의 "직접 풀어야 한다"는 구현과 다르다 | 고침. 위 "규격 확인"과 티켓 Comments에 적었다 |

### Spec (Minor 3)

| # | 지적 | 판정 |
|---|---|---|
| 1 | 티켓이 요구한 규격 원문·Word 파일 확인을 하지 못했다 | 적었다(Standards 9와 같다) |
| 2 | "전에는 읽히던 문서가 실패하지 않는다"의 반례: 감싼 문단의 `<w:pStyle w:val="a&quot;b"/>`는 `XPathEvalError`로 문서 전체가 실패하고, 감싼 표의 아주 큰 `gridSpan`은 0.01초가 8초(5천만)가 된다 | 고침. 따옴표가 든 스타일 표시와 1000을 넘는 합침 칸 수를 지운다. 새 주석: "이보다 큰 합침 칸 수는 깨진 것으로 본다. python-docx는 칸 수만큼 칸을 늘어놓는다." "값이 없는 문단 스타일, 따옴표가 든 스타일 이름(python-docx가 XPath에 그대로 끼워 넣는다), 터무니없이 큰 합침 칸 수다." 열린 대기열 `parser-new-structure-broken-input-regression`의 2회차다 |
| 3 | 감싸는 요소가 없는 문서도 `w:ins` 표시가 있으면 결과가 바뀐다 | 고침(Standards 2) |

명세 축은 겹쳐 감싼 것, 숨긴 컨트롤 안에 다시 감싼 것, 안내 글 컨트롤이 감싼 칸의 자리, 감싼 안팎의 `w:del`·`w:moveFrom`이 기대대로임을 같은 입력을 새 파서와 옛 파서에 넣어 확인했다.

### 고친 뒤

- 새 시험 셋(추적 표시만 있는 문서, 따옴표가 든 스타일 이름, 큰 합침 칸 수)은 고치기 전에 3 failed, 56 passed였고 고친 뒤 59 passed(88초)다. 빨강의 까닭은 각각 `'바깥 안쪽' != '바깥'`, `XPathEvalError: Invalid predicate`, 메모리 최고치 41,735,170바이트다.
- `ruff check .`, `ruff format --check src tests`, `pyright` 0 errors, `mutate.py --check`(9개)가 통과했다. `lint-imports`는 2 kept, 0 broken이었다.
- 변이: 리뷰 전의 다섯은 모두 기대대로 빨강이었다(1·2·5번은 표지에 백슬래시가 남아 고친 뒤 다시 돌렸다). 리뷰 뒤에 더한 넷은 아직 돌리지 않았다. 리뷰를 모두 반영해 커밋한 뒤 전체를 한 번 돈다.
- 커밋 `786c971e`의 pre-commit은 모두 통과했다(`ruff`, `pyright`, `lint-imports`, pytest 1428초). 테스트 DB는 55432가 Windows의 예약 범위(55424~55523) 안이라 전용 compose 프로젝트 `rag-engine-test-19`를 45419에 띄웠다.

## PR 직전 리뷰

CodeRabbit CLI(0.7.5, `Seat: not assigned`, `Plan: Free`)가 `--base-commit 9e6e4291`로 커밋 `786c971e`를 끝까지 리뷰했다(`review_completed`, 파일 8개). 지적 1건, 유효 1.

| 지적 | 판정 |
|---|---|
| (CLI 등급 major, 서브에이전트는 Minor) 큰 `w:gridSpan`을 XPath의 수 비교로 걸러서 `+5000000`, `5_000_000`, 전각 숫자를 놓친다. python-docx는 `int()`로 읽어 그 수만큼 칸을 늘어놓는다. 서브에이전트가 `parse`를 불러 메모리 최고치 약 0.85MB(지워짐)와 약 3.3MB(남음)를 쟀다 | 고친다. Word가 쓰는 꼴은 아니지만 티켓의 "전에는 읽히던 문서가 실패하지 않는다"의 반례다 |

감싸지 않은 표의 큰 합침 칸 수는 전부터 늘어놓던 동작이라 그대로 둔다.


고친 뒤: `int()`로 읽어 판정하는 `_is_huge_span`을 더했다. 표기 넷의 시험은 고치기 전에 3 failed, 59 passed였고(평범한 `5000000`만 통과, 나머지 셋은 메모리 최고치 약 41MB) 고친 뒤 62 passed다. `ruff`, `pyright`, `mutate.py --check`가 통과했다.

이 커밋의 첫 시도는 pre-commit의 전체 시험에서 `test_dashboard_backup_closing.py`의 시험 하나가 `httpx.ReadTimeout`으로 빨개 막혔다(1 failed, 9051 passed). 그 파일만 따로 돌리면 3 passed라 한 번 다시 시도했고, 대기열 `server-test-readtimeout-under-load`에 14회차를 적었다.

## 커밋과 PR

- 커밋 `786c971e`(파서와 시험), `bd1d6e1c`(PR 직전 리뷰 반영), `1580903c`(`origin/dev` 병합. 겹친 파일 없음). PR은 njh6803/rag-engine#275다.
- 병합 뒤 `tests/test_plan_status.py`는 13 passed였고, 파서 변이 표 9개는 모두 기대대로 빨강이었다(기준선 62 passed). 앞에서 "아직 돌리지 않았다"고 적은 넷이 여기 든다.

## PR 리뷰

- claude-review(헤드 `1580903c`): 지적 없음. CI 검사는 모두 통과했다.
- CodeRabbit은 PR을 연 때 무료 리뷰 한도에 걸려("Next included review available in 41 minutes", 2026-12-27 08:52Z) 첫 요청에 리뷰가 없었다.

## 회고

후보 7개: 승인(회차) 3, 기각 4, 넘김 0. 만료할 대기열 항목은 없었다.

| 후보 | 판정 | 근거와 간 자리 |
|---|---|---|
| 테스트 DB의 기본 포트 55432가 Windows 예약 범위라 따로 띄웠다 | 승인(회차) | 열린 항목이 처방한 사건. `test-db-port-excluded-by-windows` 13회차 |
| 새로 읽게 한 곳의 깨진 입력에서 문서가 실패했다(따옴표가 든 스타일 이름, 큰 합침 칸 수) | 승인(회차) | 셀프 리뷰 명세 축이 냈다. `parser-new-structure-broken-input-regression` 2회차. 칸 수의 다른 표기를 PR 직전 리뷰가 낸 것은 같은 세션의 같은 일이라 더 세지 않는다 |
| 전체 시험이 서버 시험 하나의 `ReadTimeout`으로 커밋을 막았다 | 승인(회차) | `server-test-readtimeout-under-load` 14회차 |
| 변이 표의 표지에 TOML 이스케이프 때문에 백슬래시가 남았고 `mutate.py --check`는 통과했다 | 기각 | 변이 실행이 "표지 없음" 어긋남으로 그 자리에서 알렸다 |
| 40줄 넘는 heredoc, 게이트 뒤에 파이프와 `$?` | 기각 | 있는 훅이 그 자리에서 막거나 알렸다 |
| 변이를 다시 돌리며 중재 세션에 따로 청하지 않았다 | 기각 | 받은 차례 안이었고 알렸으며 손상이 없다 |
| 추적 표시를 거르는 `[*]`를 단순화한다고 뺐다가 되돌렸다 | 기각 | 셀프 리뷰가 잡았다. 리뷰가 제 몫을 한 것이다 |

이어받은 두 회차(`git-timeout-test-race`, `documents-page-count-test-races-list-fetch`)는 PR 268의 일이고 지시문대로 첫 커밋에 실었다.

덧말의 본말이 빠지는 제품 버그는 일지에만 두지 않고 티켓 22로 썼다(열린 항목 `product-bug-left-in-journal-next`의 처방을 이 사건에서 따랐으므로 회차를 더하지 않는다).

## 다음

- **운영자.** 이 병합 전에 색인한 DOCX는 저절로 다시 읽히지 않는다. 콘텐츠 컨트롤이나 변경 추적이 든 문서는 다시 올려야 빠졌던 글이 검색된다.
- **core 22**(`.scratch/core/issues/22-docx-ruby-alternate-content-text.md`, `ready-for-agent`): 덧말의 본말과 `mc:AlternateContent` 안의 글. core 20이 21번 티켓을 써서 22번이다.
- core 20은 다른 세션이 PR njh6803/rag-engine#273으로 하고 있다.

