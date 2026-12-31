# 2026-12-31 group-kb 19: 그룹 화면의 "문서 목록에서 보기"가 그 그룹으로 거른다

## 셀프 리뷰

고정점은 `af629e22`(`origin/dev`와 갈라진 지점)다.

### 명세 축 보고 (요지)

코드 동작의 결함은 찾지 못했다고 보고했다.

1. 범위: e2e에 일곱 번째 걸음을 더했으나 명세 "브라우저 장면"은 "장면 하나가 여섯 걸음을 차례로 밟는다"고 적었다.
2. 문서: `.scratch/eval-screen/probes/README.md`의 "어디가 근거로 드는지" 칸에 이번에 프로브를 새로 든 세 파일이 없다.

범위 밖 참고(코드만 읽었다): `EvaluationRunQueries.tsx`의 "평가 세트에서 수정하기"는 질의 없는 주소로 가는 `Link`이고, 평가 세트 화면은 첫 그림의 `location.href`를 상태에 담는다. 결과 화면 주소의 `style`, `tag`, `untagged`가 거르기로 따라올 수 있다.

### 판정 (명세 축)

- 1: 맞다. 명세를 고치지 않고, 확인을 삭제 창을 이미 여는 여섯째 걸음으로 옮긴다.
- 2: 맞다. 색인 줄에 세 파일을 더한다.

### 표준 축 보고 (요지)

동작 결함은 보고하지 않았다. 엄격한 위반 셋과 판단 항목 셋이다.

1. 위반: 프로브 색인 `link-address` 줄의 "어디가 근거로 드는지"에 새로 든 세 파일이 없다.
2. 위반: `useCurrentUrl.ts`의 "React가 다시 읽어 다시 그린다"는 코드를 읽은 사실인데 파일과 버전이 없다.
3. 위반: 일지 이름을 컨테이너의 UTC로 지어 앞서 쓴 일지보다 앞에 놓였다(대기열 `journal-name-from-container-utc`).
4. 판단: 프로브 `link-address`는 평가 화면의 증상만 쟀다.
5. 판단: `<a>`와 같은 주석이 네 곳에 겹친다.
6. 판단: 대기열의 린트 규칙 후보는 변수로 넘긴 `href={documentsHref}`를 못 잡을 수 있다.

### 판정과 고친 것 (표준 축)

- 1: 맞다. 색인 줄에 `GroupDetailView.tsx`, `GroupDialogs.tsx`, `useCurrentUrl.ts`를 더했다.
- 2: 맞다. 주석에 "Next 16.3.6 에 든 react-dom 의 `updateStoreInstance` 를 읽었다"를 적었고, 그 함수를 `next/dist/compiled/react-dom/cjs/react-dom-client.production.js`에서 읽었다.
- 3: 맞다. 일지 이름과 티켓 `## Comments`의 날짜를 한국 시각으로 바꿨다.
- 4: 남긴다. 링크에 `<a>`를 쓰는 까닭(첫 그림의 주소)은 그 프로브가 보인 증상 그대로이고, 그룹 링크의 동작은 `group-kb.e2e.ts`가 본다.
- 5: 남긴다. 되풀이를 막는 일은 대기열 `next-link-first-render-reads-old-address`의 린트 규칙이 든다.
- 6: 남긴다. 그 항목을 반영할 때 볼 것으로 회고에 적는다.

명세 축의 두 지적도 위 판정대로 고쳤다.
