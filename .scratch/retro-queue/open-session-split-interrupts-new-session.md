# open-session-split-interrupts-new-session: `open_session.ps1`의 split이 실패하면 앞 창에 Esc를 보내, 방금 연 세션의 도는 턴을 끊은 것으로 추정한다

**상태:** 닫힘 (.scratch/harness/issues/open-session-folder-checkbox.md, 2026-12-27, split이 실패해도 키를 보내지 않고 펼쳐진 메뉴만 접는다)
**어디로:** `tools/open_session.ps1`의 `Split-Session`
**승인:** 자체 승인 2026-12-27, 1회차(고침이라 사건 하나로 반영한다. 다른 세션의 턴을 끊은 손상이다), 일지 2026-12-27-1956-open-session-folder-checkbox.md, ADR 불필요

2026-12-27 05:41 UTC에 방금 연 core 20 구현 세션이 "사용자가 중단함"으로 멈췄고, 시각이 분할 실패와 맞았다. 키가 그 창에 닿는 것을 직접 보지는 못했고 코드와 시각으로 추정했다. agent-os는 같은 것을 먼저 고쳤다(`c419dda3`).
