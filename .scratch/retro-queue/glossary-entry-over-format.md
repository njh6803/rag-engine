# glossary-entry-over-format: 설계 세션이 쓴 용어집 항목이 무엇인지에 더해 동작과 까닭까지 적어 셀프 리뷰가 잡았다

**상태:** 열림
**어디로:** `tools/`(용어집을 고치는 편집에 붙는 계기 훅. `GLOSSARY.md`를 Write·Edit할 때 항목에는 무엇인지와 다른 말과 가르는 문장만 한두 문장으로 두고, 동작과 까닭은 ADR에 둔다는 한 줄을 넣는다. 지침은 `.claude/skills/domain-modeling/SKILL.md`와 `.claude/skills/domain-modeling/GLOSSARY-FORMAT.md`에 이미 있다)
**승인:** 자체 승인 2026-12-23, 2회차(이미 있는 지침을 어긴 사건이라 회차를 센다. 더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-23-0034-doc-freshness-design.md, 2026-12-22-2330-doc-permission-design.md(2회차), 2026-12-23-1610-db-source-design.md(3회차), ADR 불필요

doc-freshness 설계 세션이다. 용어집에 더한 네 항목 가운데 확인한 날이 가르는 문장을 빼고도 세 문장이었고 동작과 까닭까지 적었다. 셀프 리뷰 표준 축이 Minor로 냈고(용어집 서식은 한두 문장으로 무엇인지만 적게 한다) 명세 축도 그 항목이 관리자 페이지로 좁게 적혔다고 냈다. 커밋 전에 무엇인지 한 문장과 가르는 문장 하나로 줄였다. 같은 일을 다룬 항목은 찾지 못했다(`GLOSSARY.md`, `용어집.*동작`으로 찾았다. 닫힌 `glossary-avoid-check`는 _Avoid_의 낱말이 명세에 든 일이라 다른 일이다).
