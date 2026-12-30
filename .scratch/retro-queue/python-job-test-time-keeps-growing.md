# python-job-test-time-keeps-growing: 시험이 늘 때마다 CI `python` 잡이 제한 시간에 닿아 제한만 거듭 올렸다(15분, 25분, 35분, 40분)

**상태:** 열림
**어디로:** `.github/workflows/ci.yml`(`python` 잡을 잡 여럿으로 나누거나 느린 시험을 줄여 시간을 줄인다. 잰 표와 늘어난 속도는 `.scratch/harness/issues/ci-python-job-timeout-over-25m.md`에 있다)
**승인:** 자체 승인 2026-12-30, 4회차(python-job-timeout-thin-margin의 4회차를 잇는다. 같은 취소를 PR 337의 세션도 그 4회차로 셌다. 제한을 올리는 것은 사례의 고침이라 시간을 줄이는 고침을 따로 둔다), 일지 2026-12-30-0913-ci-python-job-timeout-over-25m.md, ADR 불필요
