# python-job-timeout-margin-after-raise: CI의 `python` 잡이 25분 제한에 걸려 취소됐다(PR 344의 첫 실행)

**상태:** 열림
**어디로:** `.github/workflows/ci.yml`(`python` 잡의 `timeout-minutes`를 늘릴지, pytest를 더 나눠 시간을 줄일지, 가장 긴 시험을 줄일지는 반영하는 chore가 가른다)
**승인:** 자체 승인 2026-12-30, `python-job-timeout-thin-margin`의 4회차(고침이라 사건 하나로 반영한다. 제품 티켓의 범위 밖이라 그 세션에서 반영하지 않았다), 일지 2026-12-30-0723-eval-18-evaluation-schedule-api.md, ADR 불필요

PR 344의 머리 `cbbadd16`에서 pytest가 1423초를 돌아 77%일 때 취소됐다. 다음 머리의 pytest는 1343초에 통과했고, 같은 날
`dev` 푸시의 pytest는 940초와 1035초였다. 제한을 올린 `.scratch/harness/issues/ci-python-job-timeout-margin.md`가
잰 통과 실행의 pytest는 551~797초였다.
