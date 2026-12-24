# open-session-sidebar-row-renamed: 앱이 사이드바 행의 이름을 바꿔 `open_session.ps1`의 `split`과 `focus`가 세션의 행을 찾지 못한다

**상태:** 열림
**어디로:** `tools/open_session.ps1`(사이드바 행과 그 옵션 버튼을 찾는 길)
**승인:** 자체 승인 2026-12-24, 2회차(만료된 `open-session-focus-row-not-found`의 2회차다. 도구의 버그라 고침이고 사건 하나로 반영한다), 일지 2026-12-24-1602-final-failure-ticket.md, ADR 불필요

새 세션은 열리지만 화면은 사람이 배치해야 한다. 앱 19.39161.7에서 `split`은 30초 안에 행의 옵션 버튼을, `focus`는 15초 안에 행을 찾지 못했다. agent-os의 harness 티켓 `open-session-finds-renamed-sidebar-rows`가 같은 고장을 고치는 중이고, 까닭을 이렇게 적었다. 지금 앱의 사이드바는 세션마다 이름 없는 묶음 하나이고, 그 안에 링크(`<제목> <상태>`)와 버튼(`<제목> 추가 옵션`)이 따로 있다. 그 고침이 병합되면 옮긴다. 여기서 앱의 화면을 다시 재지는 않았다.
