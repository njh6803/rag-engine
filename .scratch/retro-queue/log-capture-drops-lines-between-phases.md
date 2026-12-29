# log-capture-drops-lines-between-phases: 시험의 로그 도우미 `LogCapture`가 pytest의 준비 단계와 실행 단계 사이에 찍힌 서버 로그 줄을 읽지 못한다

**상태:** 열림
**어디로:** `tests/harness.py`의 `LogCapture`와 `tests/conftest.py`의 `log_capture`(단계 사이에 찍힌 줄도 읽게 하거나, 줄의 수 대신 요청 ID로 기다리는 메서드를 두어 시험마다 대기 루프를 손으로 짜지 않게 한다)
**승인:** 자체 승인 2026-12-29, 1회차(고침이라 문턱 없이 반영한다. 이 PR은 시험 하나의 고침이라 도우미는 손대지 않는다), 일지 2026-12-29-1828-evidence-check-log-test-flake.md, ADR 불필요

pytest는 단계가 끝날 때 `capsys`를 닫고 다음 단계에서 다시 연다. 준비 픽스처의 마지막 요청 로그가 그 틈에 찍히면, 그 줄까지 세는 시험이 가끔 실패한다. 이 PR은 그 시험 하나가 거절한 요청의 줄을 기다리게 고쳤고 도우미의 성질은 남아 있다. 재현은 `.scratch/harness/probes/capsys_phase_gap/gap_plugin.py`다. 닫힌 `admin-release-test-log-line-race`는 늦게 찍힌 줄이 명령 출력에 섞인 일이라 원인이 다르다.
