# design-screen-script-syntax-check: 화면 그림의 스크립트에 든 구문 오류를 그린 세션의 읽기 점검이 놓쳐 커밋 전 셀프 리뷰가 잡았다

**상태:** 만료 2026-12-29
**어디로:** `tools/run_checks.py`의 `CHECKS`(추적하는 `.scratch/*/design/*.dc.html`에서 `<script>` 안쪽을 뽑아 `node --check`로 판정하는 검사. node가 없는 환경에서 건너뛸지는 환경 부재로 건너뛴 시험은 초록이 아니라는 원칙 I과 함께 반영할 때 정한다)
**승인:** 자체 승인 2026-12-14, 1회차(더하는 것이라 다섯 번째에 반영한다. 커밋 전에 잡혀 손상이 아니다), 일지 2026-12-13-1713-group-kb-screens.md, ADR 불필요

group-kb 화면 세션은 여러 개 고르기 부품 `cmp-multi.dc.html`의 빈 결과 문장을 `''' + query + '''`로 적었다. 그 파일의 스크립트는 `node --check`에서 `SyntaxError: Unexpected string`으로 실패하고, 이 부품을 불러 쓰는 화면 넷(8·11·19·22)의 칸이 값으로 그려지지 않을 수 있었다. 그린 세션은 새 부품의 구멍(`{{ }}`)이 모두 값과 이어지는지 읽어서만 봤고, 커밋 전 셀프 리뷰의 명세 축이 `node --check`를 돌려서야 나왔다. 화면 파일은 ruff, pyright, pytest 어느 것도 보지 않는다.

이웃 항목은 만료한 `scratch-compose-syntax-check`다. 프로브 폴더의 compose 파일 구문을 아무 검사도 보지 않던 일이고, 파일의 종류와 판정 명령이 다르다.
