# tools-md-lists-uncopied-session-hook: `.claude/rules/tools.md`가 이 저장소에 없는 세션 시작 훅이 클라우드 세션에서 커밋 훅을 깐다고 적는데, 클라우드 세션의 첫 커밋은 검사 없이 만들어졌다

**상태:** 닫힘 (.scratch/harness/issues/cloud-session-setup-hook.md, 2026-12-29, `.claude/rules/tools.md`의 훅 목록 전체를 등록과 대 보고 `tools/`에 없는 훅의 줄을 걷었다. SessionStart 항목은 새로 들인 `hook_session_cloud_setup`의 사실로 바꿨다)
**어디로:** `.claude/rules/tools.md`(훅 목록의 SessionStart 항목에서 이 저장소에 없는 `hook_session_web_deps`와 `hook_session_usage`의 줄을 걷는다. 클라우드 세션에서 커밋 훅을 까는 일을 세션 시작 훅으로 옮길지는 대기열 `cloud-session-manual-setup`을 반영하는 chore가 가른다. 만료한 `tools-md-agent-os-refs`의 처방이 훅 목록 전체를 `tools/`와 다시 대 보게 했으므로 반영할 때 목록 전체를 함께 본다)
**승인:** 자체 승인 2026-12-23, tools-md-agent-os-refs의 3회차(고침이라 사건 하나로 반영한다. 문서만 든 설계 PR의 클라우드 세션이라 그 세션에서 반영하지 않았고, 까닭은 본문에 있다), 일지 2026-12-23-0034-doc-freshness-design.md, ADR 불필요

doc-freshness 설계 세션이다. 클라우드 컨테이너의 새 클론에 커밋 훅이 없어 첫 커밋이 검사 없이 만들어졌다(대기열 `cloud-session-manual-setup`의 2회차). 회고에서 까닭을 찾다가 `.claude/rules/tools.md` 83행을 봤다. 그 줄은 SessionStart에 `hook_session_web_deps`가 붙어 클라우드 세션에서 `uv run pre-commit install`을 돈다고 적는다. 이 저장소의 `tools/`에는 그 파일이 없고 `.claude/settings.json`에는 SessionStart 등록이 없다(손으로 봤다: `ls tools/`에 `hook_session_card.py`만 나왔고 `grep -c SessionStart .claude/settings.json`이 0을 냈다). `tests/tools/test_run_hooks.py` 518행의 독스트링도 rag-engine은 그 훅을 복사하지 않았다고 적는다. 84행의 `hook_session_usage`도 `tools/`에 없다. 83행을 믿으면 클라우드 세션은 커밋 훅이 이미 깔렸다고 읽는다.

만료한 `tools-md-agent-os-refs`가 같은 목록의 같은 결함(이 저장소에 없는 훅을 사실처럼 적었다)을 다뤘고 SessionStart 항목을 예로 들었다. 그 항목은 반영되지 않은 채 2026-12-15에 만료했다.

이 세션에서 반영하지 않은 까닭은 이렇다. `.claude/rules/tools.md`는 검사 러너가 문서로 읽는 경로가 아니라서, 그 파일이 든 커밋은 전체 시험과 테스트 PostgreSQL이 필요하다. 앞 클라우드 세션의 일지 `2026-12-22-2301-group-kb-15-group-screen-text-matches-behavior.md`는 root로 도는 컨테이너에서 시험 하나가 실패해 첫 커밋이 훅에서 막혔고 전체 시험을 한 번 더 도는 데 27분쯤 걸렸다고 적었다. 이 세션은 그 커밋을 시도하지 않았다.
