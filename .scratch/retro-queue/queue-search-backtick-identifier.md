# queue-search-backtick-identifier: 승인 줄이 `<식별자>의 k회차`를 적으며 식별자만 백틱으로 감싸면, retro 5단계의 `--search <식별자>의`가 그 줄을 찾지 못한다

**상태:** 열림
**어디로:** `tools/queue_open_rows.py`의 `--search`(맞대기 전에 항목 글의 백틱을 뗀다. retro 5단계의 찾는 말은 그대로 둔다)
**승인:** 자체 승인 2026-12-12, 1회차(도구의 결함을 고치는 것이라 사건 하나로 반영한다. 사건이 난 PR은 문서만 싣는 설계 PR이라, 도구를 고치면 테스트 PostgreSQL이 드는 커밋이 되어 싣지 않았다. 대상 파일이 같은 열린 항목이 없어 chore 배치에 묶이지 않는다. 따로 고치는 세션을 제안하려 했으나 모델이 스스로 내는 세션 카드는 `tools/hook_session_card.py`가 막아, 일지 "다음"에 적었다), 일지 2026-12-12-1405-diag-bundle-design.md, 2026-12-14-2017-group-kb-spec.md(2회차), 2026-12-24-1245-query-server-design.md(3회차, 2026-12-27), ADR 불필요

diag-bundle 설계 세션의 회고다. `decision-word-residue`에서 다시 올라온 항목을 찾으려고 `--search decision-word-residue의`를 쳤는데, `decision-word-residue-after-fix`의 승인 줄은 식별자를 백틱으로 감싸 식별자와 조사 사이에 백틱이 끼어 맞지 않았다. 백틱 자리를 아무 글자에나 맞는 `.`으로 바꾼 `--search decision-word-residue.의`로 찾았다. 그 뒤 같은 회고가 `.의` 꼴로 `--search measured-claim-outside-to-spec.의`를 쳤는데, 이번에는 백틱 없이 적은 `probe-round-inherits-prior-state`의 승인 줄(`measured-claim-outside-to-spec의 19회차`)이 `.`에 맞을 글자가 없어 걸리지 않았다. 그래서 새 항목의 회차를 19로 잘못 셌고 셀프 리뷰 명세 축이 잡아 23으로 고쳤다. 어느 한 꼴로는 두 꼴을 다 찾지 못한다. 다시 올라온 열린 항목을 놓치면 회고가 그 항목에 회차를 더하지 않고 새 항목을 써 회차가 갈린다.
