# measured-claim-conditions-after-guideline: 프로브와 근거 절에 잰 조건과 범위를 붙이라는 지침이 든 뒤에도, 명세와 ADR 이력이 근거 없는 규모 수치를 사실로 적고 잰 값을 잰 조건 없이 적어 셀프 리뷰가 잡았다

**상태:** 열림
**어디로:** `tools/hook_measure_word.py`(새 계기 훅. `docs/`와 `.scratch/` 아래 `.md`의 편집이 "쟀다"나 "실측"을 새로 더하면 `docs/agents/issue-tracker.md` 프로브와 근거 절의 확인 셋을 알린다. 값을 출력 파일에서 글자로 찾았는가, 잰 조건을 문장에 붙였는가, 출력이 덮는 범위를 넘기지 않았는가다. 닫힌 `measured-claim-outside-to-spec`과 `probe-round-inherits-prior-state`가 지침 뒤에도 어겨지면 훅 후보로 올린다고 적었다. 훅의 모양과 알림이 잦아 묻히지 않게 하는 조건은 반영하는 chore가 정한다)
**승인:** 자체 승인 2026-12-14, probe-round-inherits-prior-state의 23회차(닫힌 그 항목이 22회차다. 이미 있는 지침을 어겨 리뷰가 잡은 사건이라 회차를 센다. 더하는 것이고 다섯 번째를 넘어 chore 배치 조건이다), 일지 2026-12-14-2017-group-kb-spec.md, 2026-12-22-2330-doc-permission-design.md(24회차), ADR 불필요

검사로 옮길 길은 닫힌 두 항목이 보았고 없다고 판단했다. 이 세션도 찾지 못했다. 이 세션의 사건 넷 가운데 계기 훅이 닿는 것은 "쟀다"가 든 문장 둘(ADR 이력의 잰 조건, 명세의 13.498초에 든 단서)이다. 표시 없이 적은 수치 문장과 근거의 종류가 없는 문장은 그 훅이 보지 못하고, 셀프 리뷰 두 브리프의 주장 검증 목록(근거의 종류)이 계속 맡는다.

`.claude/rules/tools.md`는 이 저장소에 없는 `hook_measure_word`를 있는 것처럼 적는다(대기열 tools-md-agent-os-refs). 이 항목을 반영해 그 이름의 훅을 지으면 그 문장도 함께 맞춘다.
