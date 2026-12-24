# decision-table-drops-measured-alternative: 앞선 답에서 재어 알린 대안을, 사용자가 고르기 직전에 보인 표와 설계 인터뷰의 선택지에 넣지 않았다

**상태:** 열림
**어디로:** `.claude/skills/grilling/SKILL.md`의 올리기 전 항목에 한 줄(부품을 바꿀지 묻는 질문에는, 지금 것을 두고 손볼 수 있는 안 가운데 이미 재어 본 것을 모두 같은 조건으로 재어 함께 올린다)
**승인:** 자체 승인 2026-12-24, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-24-1039-qdrant-search-design.md, ADR 불필요

qdrant-search 설계 세션이다. 흔한 낱말을 찾는 조건에서 빼면 키워드 검색이 크게 빨라진다는 것을 전날의 답에서 말해 놓고, Qdrant로 바꿀지 정하는 표에는 지금 제품, 점수 함수만 바꾼 것, Qdrant의 셋만 넣었다. 사용자는 그 표를 보고 Qdrant를 골랐다. PR의 리뷰를 고치며 다시 재니, 손볼 수 있는 것을 모두 손본 PostgreSQL은 조각 102,193개에서 검색 하나에 144밀리초로, 표에 있던 안(점수 함수만 바꾼 것)의 782밀리초보다 훨씬 빨랐다(`.scratch/qdrant-search/probes/speed/search_100k_out.txt`).
