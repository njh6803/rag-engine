# main-only-test-rots-unseen-on-dev: `main`으로 가는 PR에서만 도는 단독 compose 장면이 제품 변경 뒤에 실패하게 된 것을 dev에서는 아무 검사도 알리지 않았다

**상태:** 열림
**어디로:** `.github/workflows/ci.yml`(복원·업그레이드나 검색을 바꾸는 dev PR에서 `standalone` 잡을 돌릴지 가르는 조건)
**승인:** 자체 승인 2027-01-01, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2027-01-01-1456-align-list-names-and-drop-access-groups.md, ADR 불필요

qdrant-search 18이 검색을 Qdrant로 옮긴 뒤 새 서버 복원 장면이 사본 채우기를 기다리지 않아 실패한다. 손으로 돌려 알았다. 장면 자체는 qdrant-search 티켓 24가 고친다.
