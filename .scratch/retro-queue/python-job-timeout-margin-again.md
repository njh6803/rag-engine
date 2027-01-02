# python-job-timeout-margin-again: CI `python` 잡의 25분 상한에 여유가 거의 없어, 시험이 통과한 실행이 뒤 단계에서 취소됐다

**상태:** 닫힘 (`.scratch/harness/issues/ci-python-job-timeout-over-25m.md`, 2026-12-30, `python` 잡의 상한을 40분으로 올렸다. PR 337이 먼저 35분으로 올렸고 사용자가 40분으로 다시 정했다. 잡을 나누는 일은 하지 않았다)
**어디로:** `.github/workflows/ci.yml`(`python` 잡의 상한을 다시 재서 올리거나 잡을 나눈다. 앞의 값과 근거는 `.scratch/harness/issues/ci-python-job-timeout-margin.md`다)
**승인:** 자체 승인 2026-12-30, 1회차(틀어진 값을 고치는 것이라 사건 하나로 반영한다. 설정 변경이라 기능 PR에는 싣지 않았다), 일지 2026-12-30-0231-16-eval-tool-fills-qdrant.md, 2026-12-30-0723-eval-18-evaluation-schedule-api.md(2회차: PR 344의 머리 `cbbadd16`에서 pytest가 1423초를 돌아 77%일 때 취소됐다. 닫힌 `python-job-timeout-thin-margin`의 일이 다시 난 것이다), ADR 불필요

PR 339의 다시 돌린 실행(52704828925의 둘째 시도)은 pytest 단계가 23분 33초에 통과한 뒤 `tools/check_instructions.py`에서 25분에 걸려 취소됐다. 같은 날 티켓 15 브랜치의 실행 52699167184도 같은 상한에 걸렸다.
