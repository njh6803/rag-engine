# standalone-browser-shell-proxy: 셸에 `HTTPS_PROXY`가 있으면 단독 compose의 브라우저 시험이 `rag.example.test`를 프록시로 보내 끊긴다

**상태:** 열림
**어디로:** `tests/standalone/test_standalone_compose.py`(브라우저 시험이 pnpm에 넘기는 환경)
**승인:** 자체 승인 2026-12-29. 1회차. 일지 `2026-12-29-1759-real-install-scene-and-feature-note.md`. ADR 불필요. 2회차 2027-01-01, 일지 2027-01-01-1727-24-scenes-remeasure-and-feature-note.md.

클라우드 컨테이너에서 `net::ERR_CONNECTION_RESET at https://rag.example.test:8443/documents`로 실패했고, `NO_PROXY`에 그 이름을 더한 실행에서는 통과했다. 시험이 그 자식 프로세스의 `NO_PROXY`에 이름을 더하면 손으로 넣지 않아도 된다.
