# glossary-avoided-word-in-spec: 용어집이 쓰지 않는다고 적은 말 "낡음"이 명세에 "낡은"으로 들어 셀프 리뷰 표준 축이 잡았다

**상태:** 열림
**어디로:** `tools/check_glossary_avoid.py`(새 검사. `GLOSSARY.md`의 `_Avoid_:` 줄을 읽어 `.scratch/*/spec.md`와 `docs/adr/`의 산문에서 그 낱말을 찾아 경고한다. 처방의 자세한 꼴은 만료된 `glossary-avoid-check`에 있다. 거짓 양성이 있을 수 있어 처음은 경고만 한다), `.pre-commit-config.yaml`
**승인:** 자체 승인 2026-12-23, `glossary-avoid-check`의 5회차(만료한 그 항목이 4회차다. 더하는 것이고 다섯 번째라 chore 배치 조건이다), 일지 2026-12-23-1453-doc-freshness-spec.md, 2026-12-28-1130-query-server-tickets.md(6회차), 2026-12-28-2053-hwp-binary-tickets.md(7회차), 2026-12-29-2033-doc-permission-spec.md(8회차), ADR 불필요

용어집은 이름씨 "낡음"을 적었고 명세에 든 것은 꾸미는 꼴 "낡은"이었다. 낱말을 글자 그대로 찾는 검사는 이 사건을 놓치므로, 반영할 때 끝이 바뀐 꼴까지 찾을지를 함께 본다.
