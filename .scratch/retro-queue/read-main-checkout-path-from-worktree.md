# read-main-checkout-path-from-worktree: 워크트리 세션이 티켓을 주 체크아웃의 절대 경로로 읽어 낡은 파일(`Status: ready-for-agent`)을 본다

**상태:** 만료 2026-12-17
**어디로:** `tools/`의 PreToolUse 훅(워크트리 세션에서 Read·Edit·Write의 대상이 주 체크아웃의 같은 저장소 경로이면 알린다. 층은 훅이다)
**승인:** 자체 승인 2026-12-02, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-02-2000-admin-dashboard.md, ADR 불필요

admin 13 세션에서 티켓 `.scratch/admin/issues/13-dashboard.md`를 `C:\project\rag-engine\.scratch\...`(주 체크아웃)로 읽었다. 작업 사본에는 `Status: done`과 체크박스가 이미 고쳐져 있었고 주 체크아웃의 파일은 `ready-for-agent`였다. 이 세션은 Edit 전에 `git status`의 ` M` 표시와 내용이 다른 것으로 알아차려 작업 사본의 경로로 다시 읽었다. 손상은 없다. 그 읽기를 믿고 Edit까지 갔다면 주 체크아웃의 파일이 바뀌어 `tidy-checkouts`가 당기지 못했을 것이다. Bash의 `cd`는 `tools/hook_bash_cd_outside.py`가 막지만 이 훅은 리다이렉트로 쓰는 길은 판정하지 않는다. 그 길을 다룬 대기열 항목 `redirect-outside-worktree`는 2026-11-30에 만료했고, 이 항목은 파일을 읽는 길만 다룬다.
