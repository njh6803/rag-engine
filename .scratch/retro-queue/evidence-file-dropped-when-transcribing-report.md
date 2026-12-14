# evidence-file-dropped-when-transcribing-report: 서브에이전트 보고가 사실마다 붙여 온 파일과 행을 일지와 ADR로 옮기며 빼서, 파일 없는 코드 근거가 셀프 리뷰에 걸렸다

**상태:** 열림
**어디로:** `.claude/skills/grilling/SKILL.md`의 사실 찾기 문단에 한 줄(보고를 일지, ADR, 명세로 옮길 때 사실마다 붙어 온 파일과 행을 함께 옮기고, 이 세션이 직접 연 것은 그렇다고 적고 파일을 붙인다. 검사로는 두지 않는다. 표준 축이 짚은 ADR 0032의 문장(작업을 세는 코드가 없다, 로그가 표준 출력으로만 나간다 등)은 코드의 사실을 평서문으로 적어 정해진 표지가 없고, 그런 문장을 기계로 가를 규칙이 없다. 근거 규칙의 원천은 `docs/agents/issue-tracker.md`의 프로브와 근거 절이다)
**승인:** 자체 승인 2026-12-12, `to-tickets-path-rule-vs-evidence-file`의 23회차(찾기에 걸린 닫힌 항목 가운데 가장 큰 회차는 `measured-claim-outside-to-spec`에서 다시 올라온 `probe-round-inherits-prior-state`의 22회차다. 이미 있는 지침을 어긴 사건이라 회차를 센다. 더하는 것이고 5회차를 넘어 chore 배치 조건이다), 일지 2026-12-12-1405-diag-bundle-design.md, 2026-12-12-2340-group-kb-design.md(24회차), 2026-12-14-1135-diag-bundle-spec.md(25회차: 셀프 리뷰의 표준 축이 명세의 근거에서 넷을 잡았다. 프로브 출력의 줄 번호가 두 줄 어긋난 인용, 간추림에 없는 세 서비스의 0을 간추림에서 봤다고 적은 것, 근거 파일 목록에 없는 코드 근거 여럿, 측정으로 세지 않은 갈래 둘을 밝히지 않은 것이다), ADR 불필요

diag-bundle 설계 세션이다. 첫 조사 서브에이전트의 보고는 사실마다 파일과 행을 붙여 왔는데, 이 세션이 그 사실을 일지의 "확인한 것"과 ADR 0032로 옮기며 파일을 빼고 괄호에 코드라고만 적거나 근거를 적지 않았다. 셀프 리뷰 표준 축이 `docs/agents/issue-tracker.md` 31행을 들어 하드 위반으로 냈고, 커밋 전에 파일과 행을 되붙였다. 앞 회차들(`to-spec-path-rule-vs-evidence-citation`, `to-tickets-path-rule-vs-evidence-file`)은 두 지침이 어긋나 근거 파일을 적을 자리가 없던 것이었고, 이번은 적을 자리가 있는데 옮기며 잃은 것이다.
