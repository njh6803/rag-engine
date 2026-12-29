# open-session-folder-checkbox: 새 세션 화면의 폴더가 이 저장소가 아니면 `open_session.ps1`이 폴더를 고르지 못하고 멈춰, 사람이 골라 보내야 한다

**상태:** 닫힘 (.scratch/harness/issues/open-session-folder-checkbox.md, 2026-12-27, `폴더` 하위 메뉴의 체크 상자를 골라 다시 읽는다)
**어디로:** `tools/open_session.ps1`의 `Select-ComposerFolder`(환경 항목을 라디오 버튼으로 찾는데 지금 앱의 항목은 체크 상자다)
**승인:** 자체 승인 2026-12-24, 1회차(도구의 버그라 고침이고 사건 하나로 반영한다), 일지 2026-12-24-1602-final-failure-ticket.md, ADR 불필요

harness 티켓 `open-session-window-title`이 "남은 한계"로 적고 대기열에는 올리지 않은 것이다. 이번에는 앱의 마지막 폴더가 다른 저장소여서 첫째 새 세션이 보내지지 않았고, 사용자가 폴더를 골라 보낼 때까지 10분 남짓 멈췄다. agent-os의 같은 스크립트도 아직 맞추지 않았다(2026-12-24에 그 저장소 주 체크아웃의 `tools/open_session.ps1` 주석을 읽었다).
