# chosen-option-text-paraphrased-in-journal: 일지의 "물은 것과 답"에 고른 선택지의 설명을 글자 그대로 옮기지 않고 풀어 적어 셀프 리뷰가 잡았다

**상태:** 열림
**어디로:** `tools/`의 새 계기 훅(`AskUserQuestion`이 답을 받은 직후에, 답을 일지로 옮길 때는 `tools/extract_asks.py asks`의 출력에서 라벨과 설명을 그대로 붙이라고 알린다. 이미 있는 지침은 `.claude/skills/grilling/SKILL.md`의 "옮길 때" 문단인데, 티켓이나 명세 단계의 세션에는 그 스킬이 실리지 않는다)
**승인:** 자체 승인 2026-12-28, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-28-2028-api-port-and-reader-token-tickets.md, ADR 불필요

티켓 세션이 두 물음의 답을 일지에 요약으로만 적었고, 명세의 머리 문단은 질문과 선택지의 글이 일지에 있다고 적었다. 셀프 리뷰 표준 축이 냈다. 고치면서도 있는 도구를 모르고 뽑는 스크립트를 스크래치에 다시 썼다. 설명의 조건이 요약과 ADR에서 빠지는 일은 `summary-drops-chosen-option-condition`이 다룬다.
