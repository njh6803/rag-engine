# restore-scene-tie-order: 단독 compose의 복원 시험은 글이 같은 조각이 있으면 순위의 차례가 바뀌어 빨갈 수 있다

**상태:** 열림
**어디로:** `tests/standalone/test_standalone_compose.py`(복원 시험이 조각을 견주는 `indexed_chunks`와 그 앞 시험들이 올리는 표본)
**승인:** 자체 승인 2026-12-29. 1회차. 일지 `2026-12-29-1759-real-install-scene-and-feature-note.md`. ADR 불필요.

한 번은 통과하고 다음 실행에서 셋째 순위의 조각 식별자만 달랐다. 글이 같은 조각의 점수가 같아 복원 뒤에 차례가 바뀐 것으로 읽었고 재지는 않았다. 먼저 원인을 재현해 확인한다. 고치는 길은 표본에 글이 같은 조각이 생기지 않게 하는 쪽을 먼저 본다. 견주는 방식을 느슨하게 해야만 풀리면 사용자에게 넘긴다. 이 시험은 main으로 가는 PR의 `standalone` 잡이 돈다.
