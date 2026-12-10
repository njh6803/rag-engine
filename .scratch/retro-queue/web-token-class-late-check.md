# web-token-class-late-check: 화면 코드에 디자인 토큰에 없는 클래스를 써도 린트가 잡지 못하고, 견본 시험과 사진 비교에서야 거부되어 도커 실행이 한 바퀴씩 낭비된다

**상태:** 열림
**어디로:** `web/`의 검사 하나(화면 코드의 `className`을 디자인 판정기가 쓰는 클래스 눈금에 대 보는 것. 린트 규칙이나 `pnpm -C web verify`에 드는 단위 시험으로 둔다. 판정기가 클래스를 어디서 받는지 먼저 읽고 같은 목록을 쓴다)
**승인:** 자체 승인 2026-12-10, 6회차(더하는 것이라 다섯 번째에 반영한다. 5회차에 이르러 chore 배치 조건이다. 앞선 다섯 사건은 일지에만 적히고 대기열에 오르지 않아 이번에 처음 센다), 일지 2026-12-02-1426-admin-document-list-and-upload.md(1회차), 2026-12-02-2000-admin-dashboard.md(2회차), 2026-12-03-0041-admin-token-screen.md(3회차), 2026-12-03-1359-admin-original-tab-pdf-viewer.md(4회차), 2026-12-08-1650-reindex-reasons-and-upgrade-notice.md(5회차), 2026-12-10-1525-backup-upgrade-13-backup-screen-list-and-restore-guide.md(6회차), ADR 불필요

화면 코드가 임의값 클래스(`grid-cols-[...]`, `after:content-[...]`, `flex-[0_1_360px]`)나 닫힌 눈금 밖의 클래스(`w-12`, `min-h-70`, `pt-0.5`, `max-w-prose`, `font-normal`)를 써도 린트와 타입 검사는 초록이다. 거부는 Storybook 견본을 도는 단계에서 나온다. 6회차(backup-upgrade 13)에서는 사진 비교 34건이 "오류 화면이 떴다"로 실패했고, 원인이 클래스라는 것은 화면 스토리를 하나씩 열어 본 뒤에야 알았다. 사진 비교는 도커 이미지와 정적 빌드를 거쳐 한 번에 수 분이 걸리고, 이 세션은 클래스를 고친 뒤 사진을 다시 갱신하며 같은 실행을 여러 번 돌았다. 일지 5회차는 "린트로는 안 잡히고 견본 시험에서만 걸린다"고 이미 적었다. 허용되는 이름은 `max-w-form-max`, `w-label-min`, `font-regular`, `font-medium`, `list-disc`, `list-decimal`, 분수 폭(`w-3/4`)처럼 판정기가 아는 것들이다.
