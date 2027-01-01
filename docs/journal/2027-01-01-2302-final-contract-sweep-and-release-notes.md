# release-0-1 티켓 08: 연동 형식의 둘째 훑기와 0.1.0의 릴리스 노트 원고 · 2027-01-01

## 셀프 리뷰 (커밋 전)

범위: 기준점 `52a67d6b`, 커밋 0개, 고친 파일 6개와 추적하지 않는 새 파일 3개.

### 티켓·명세 축 보고

1. Major. `EvaluationDropResponse.threshold`는 일정의 요청·응답에서는 `drop_threshold`다.
2. Major. `baseline_stages`가 이름은 같고 형식이 다르다(`EvaluationPairSummaryResponse`는 객체, `BaselineComparisonResponse`는 배열). 한 응답에 둘 다 실린다.
3. Major. 설치 안내의 "노트에는 앞 릴리스 뒤에 바뀐 것만"에 "정식"이 빠졌다.
4. Major. 소개 글의 "폴더에서 지운 문서는 다음 동기화 뒤 검색되지 않습니다"는 파일을 모두 지우면 틀리다.
5. Major. 소개 글의 보증 환경에 Engine·Compose의 최소 버전과 `userns-remap` 제외가 빠졌다.
6. Minor. 기능 단락의 "두 번 오면 422"는 JSON 본문에는 해당하지 않고, "상한을 넘는 파일은 다 받기 전에"도 여유 1MiB 안에서는 틀리다.
7. Nit. qdrant-search 명세는 `status`, `state`가 아니라 "상태", "모습"으로 적었다.

그 밖(작은 것): 새 `EvaluationDropResponse.stage`는 글자 칸이고 새 `EvaluationCandidateResponse.stage`는 정해진 값이다.

### 저장소 표준 축 보고

Critical·Major 없음. 냄새 기준선에 걸리는 것 없음.

1. Minor. 설치 안내의 "노트에는 앞 릴리스 뒤에 바뀐 것만"은 정식 릴리스에서 틀리다(명세 축 3과 같다).
2. Minor. 소개 글의 "그 앞의 출시 후보도 같은 소개를 싣습니다". rc.1, rc.6, rc.7의 소개는 옛 글이다.
3. Minor. "폴더에서 지운 문서는 다음 동기화 뒤"(명세 축 4와 같다).
4. Minor. 보증 환경의 최소 버전과 `userns-remap`(명세 축 5와 같다).
5. Minor. 기능 단락의 "상한을 넘는 파일은 다 받기 전에"(명세 축 6과 같다).
6. Nit. "6만 5천 건쯤부터"는 앞 색인의 조각이 남지 않은 때의 값이다.
7. Nit. 티켓의 `release.py notes` 명령에 필수 인자 `--contract-versions`가 빠졌다.
8. Nit. `operations.md`의 "(core와 search-eval을 설명한다)"가 새 소개 글과 어긋난다. 고치려면 승인이 필요하다.

### 반영

고친 것:

- 명세 1, 2: `threshold`를 `drop_threshold`로, 비교 응답의 `baseline_stages`를 `baseline_measured_stages`로 바꿨다. 서버 시험 둘의 빨강을 먼저 봤고, 고친 뒤 네 파일 68개와 `pnpm -C web verify`가 통과했다. 새로 쓴 주장: 두 칸은 `0.1.0-rc.7`의 `openapi.json`에 없어 느낌표와 업그레이드 원고를 싣지 않는다.
- 명세 3, 표준 1: 설치 안내를 "정식 릴리스의 노트에는 바로 앞 정식 릴리스 뒤에 바뀐 것만 실립니다."로 고쳤다.
- 명세 4, 표준 3: 소개 글에 "다만 폴더가 비어 보이거나 받는 파일이 하나도 없으면 동기화는 아무것도 지우지 않고 실패로 끝납니다"를 더했다.
- 명세 5, 표준 4: 보증 환경에 Engine 28.3.3, Compose 2.20.2 "이상"과 `userns-remap` 제외를 적었다.
- 명세 6, 표준 5: 기능 단락을 "폼이나 주소 뒤에서"와 "상한보다 1MiB 넘게 큰 파일"로 좁혔다.
- 명세 7: 티켓의 까닭에서 코드 이름 인용을 빼고 "상태", "모습"만 남겼다.
- 표준 2: "그 앞의 출시 후보도 같은 소개를 싣습니다"를 빼고 출시 후보가 무엇인지만 적었다.
- 표준 6: 재색인 문장에 "앞 재색인이 남긴 것을 치우는 때에는 그보다 적어도 보일 수 있습니다"를 더했다.
- 표준 7: 티켓의 명령에 `--head`와 `--contract-versions`를 적었다.

남긴 것:

- 표준 8: `operations.md`의 괄호는 release-image의 티켓이 무엇을 썼는지 적은 문장이고 헌법 문서라 고치지 않았다.
- 명세의 작은 것: `stage` 칸의 글자 꼴은 먼저 있던 글자 칸 둘과 같아 둔다(티켓 `## Comments`).

## PR 직전 리뷰

CodeRabbit CLI가 이 컨테이너에 없어(`which coderabbit`, 손으로 봤다) 내장 `/security-review`와 `bug-perf-review`를 돌린다.

### 보안 리뷰 보고

범위 `27d77851...HEAD`. 보고할 취약점 없음. 라우터의 권한 검사(`check_permission`)는 바뀌지 않았고, 바뀐 것은 응답 칸의 이름이라 새로 드러나는 값이 없다. 새 프로브 출력과 문서에 비밀 값은 없다. 거짓 양성을 거를 지적이 없어 둘째 단계의 하위 작업은 띄우지 않았다.

### 버그·성능 리뷰 보고

범위 `27d77851...HEAD`. Critical·Major 없음.

1. Minor. 소개 글의 "동기화는 아무것도 지우지 않고 실패로 끝납니다"는 "빈 목록도 반영"을 켠 동기화에서는 틀리다(`_guard_empty_list`를 불러 봤다).

### PR 직전 리뷰의 반영

- 버그·성능 1: 고쳤다. "빈 목록도 반영"을 켜지 않은 동기화라는 조건을 문장에 넣었다.
