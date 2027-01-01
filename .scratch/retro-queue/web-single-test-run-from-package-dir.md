# web-single-test-run-from-package-dir: 웹 시험 파일 하나만 돌리려고 `web/apps/admin`에서 vitest를 쳤더니 설정이 실리지 않아 그 파일의 시험 34개가 모두 실패했다

**상태:** 열림
**어디로:** `CLAUDE.md` 검증 명령 절(웹 시험 하나만 돌리는 꼴 `pnpm -C web exec vitest run <web 기준 경로>`를 적는다. 다섯 번째 반복에서)
**승인:** 자체 승인 2026-12-29, 1회차(더하는 것이라 다섯 번째에 반영한다. 다시 돌려 해결했고 잃은 것이 없어 손상이 아니다), 일지 2026-12-29-1555-say-tokens-are-gone-after-restore.md, 2026-12-29-0613-remaining-misses-and-kept-index-notice.md(2회차: `pnpm -C web --filter ./apps/admin exec vitest`로 치자 맞는 프로젝트가 없어 시험이 하나도 돌지 않고 종료 코드가 0이었다), 2026-12-31-1916-21-search-test-error-causes.md(3회차: `web/apps/admin`으로 옮겨 vitest를 쳐 설정이 실리지 않았고, `web`에서 `--project admin-pages`를 주어 다시 돌렸다), ADR 불필요
