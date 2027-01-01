# cloud-root-pnpm-web-check-version: 클라우드 컨테이너에서 커밋의 web 검사가 저장소 루트의 pnpm 판을 써 `ERR_PNPM_BAD_PM_VERSION`으로 실패한다

**상태:** 열림
**어디로:** `tools/run_checks.py`(`WEB_CHECK`)나 `tools/hook_session_cloud_setup.py`(web 검사가 `web/package.json`이 요구하는 판의 pnpm을 쓰게 한다)
**승인:** 자체 승인 2027-01-01, 1회차(고침이라 사건 하나로 반영한다. 만난 PR의 범위 밖이라 그 PR에서는 고치지 않았다), 일지 2027-01-01-0310-eval-26-browser-scene.md, ADR 불필요 2회차 2027-01-01, 일지 2027-01-01-1727-24-scenes-remeasure-and-feature-note.md.

첫 커밋이 다른 검사를 모두 지난 뒤(pytest 2194.8초) web 검사에서 실패해 커밋 한 바퀴를 버렸다. 2027-01-01에 이 컨테이너에서 `pnpm --version`을 치니 저장소 루트에서는 12.31.0, `web/`에서는 11.24.0이었고, `web/package.json`의 `packageManager`는 `pnpm@11.24.0`이다. 검사 러너는 루트에서 `pnpm -C web verify`를 친다. 그때는 `corepack pnpm@11.24.0`을 부르는 `pnpm` 덮개를 `PATH` 앞에 두고 커밋했다. 다른 기계에서도 나는지는 보지 않았다.
