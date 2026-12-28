# ticket-screen-text-differs-from-design: 티켓이 화면을 풀어 쓴 문장이 확정한 그림과 달랐고, 그림과 다른 곳으로 밝히지 않아 셀프 리뷰가 잡았다

**상태:** 열림
**어디로:** `.claude/skills/to-tickets/SKILL.md`(화면이 있는 티켓이면 그 티켓이 든 그림 파일을 열어, 보이는 글과 숫자와 단추를 수용 기준과 하나씩 대 보고, 명세가 그림과 다르게 정한 글은 그 글을 티켓에 그대로 적는다는 확인을 더한다)와 `.claude/skills/to-spec/SKILL.md`(앞 항목 `spec-component-differs-from-design`의 처방 그대로다)
**승인:** 자체 승인 2026-12-23, 3회차(만료한 `spec-component-differs-from-design`의 3회차다. 더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-23-2035-doc-freshness-tickets.md, 2026-12-24-1743-db-source-tickets.md(4회차: 18이 원천 만들기 화면에 종류를 고르는 칸이 이미 있는 것처럼 적었다. 지금 화면에는 없고, 그림에는 수집 API까지 셋이 있는데 둘만 짓는다는 것을 밝히지 않았다. 셀프 리뷰 명세 축이 잡았다), 2026-12-27-2052-change-log-spec.md(5회차), 2026-12-28-1130-query-server-tickets.md(6회차), ADR 불필요

doc-freshness 티켓 세션이다. 셋이 났다. 티켓 13은 확인 주기를 정한 그룹이 없을 때 "숫자 대신" 안내가 보인다고 적었는데 그림 `dash-none.dc.html`은 숫자 0과 안내를 함께 보인다(명세도 0을 적지 않았다). 티켓 12는 좁은 화면의 카드가 표와 같은 글을 보인다고 적었는데 그림 `doc-list-m.dc.html`은 조각 수와 갱신일 앞에 낱말을 붙이고 서버 폴더의 카드에서 한 줄을 뺀다. 티켓 10은 명세가 그림과 다르게 바꾼 알림의 제목을 적지 않아, 그림만 보고 지으면 옛 제목이 된다. 앞의 둘은 셀프 리뷰 표준 축이, 뒤의 하나는 명세 축이 잡았다. 따옴표 없이 풀어 쓴 문장이라 대기열 check-quotes-html-corpus의 도구로는 잡히지 않는다.
