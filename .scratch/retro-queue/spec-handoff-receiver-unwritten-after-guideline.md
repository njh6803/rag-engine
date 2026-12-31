# spec-handoff-receiver-unwritten-after-guideline: 명세가 다른 기능에 넘긴 일을 받는 기능의 계획에 적지 않아 셀프 리뷰가 잡았다. 받는 쪽에 적으라는 지침이 명세 스킬에 있는 채로 났다

**상태:** 열림
**어디로:** `tools/`의 새 검사(명세가 다른 기능의 이름을 들어 넘긴다고 적은 문장마다, 받는 기능의 계획 `.scratch/<받는 slug>/plan.md`에 넘기는 기능의 이름이 있는지 본다. 만료한 `out-of-scope-receiver-unwritten`이 다섯 번째에 올린다고 적은 검사다. 문장을 가려내는 법과, 거짓 양성이 많으면 경고로 둘지는 반영하는 chore가 재 보고 정한다)
**승인:** 자체 승인 2026-12-28, `out-of-scope-receiver-unwritten`의 5회차(만료한 그 항목이 4회차다. 이미 있는 지침을 어겨 리뷰가 잡은 사건이라 회차를 센다. 더하는 것이고 다섯 번째에 이르러 chore 배치 조건이다), 일지 2026-12-24-2100-hwp-binary-spec.md, 2026-12-31-1210-release-0-1-spec.md(6회차: 뒤로 미룬 일 하나에 받을 기능의 이름이 없었고, 리뷰 봇의 지시문에 더할 말은 같은 때 열리는 네 기능 가운데 하나의 계획에만 적었다), ADR 불필요

명세가 받는 형식을 적은 글(`.txt`를 받는 기능과 함께 고치는 글)을 `db-source`에 넘긴다고 적고 `.scratch/db-source/plan.md`에는 적지 않았다. 셀프 리뷰 명세 축이 잡아 그 계획에 문단을 더했다. 지침은 `.claude/skills/to-spec/SKILL.md`의 "다른 기능에 넘기는 것은 받는 쪽을 이름으로 적고" 문장이다. 같은 일을 구현 단계에서 다루는 항목은 `handoff-receiver-unwritten-at-implement`다.
