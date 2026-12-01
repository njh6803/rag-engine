# coderabbit-cli-allow-rule: PR 직전 리뷰의 CodeRabbit CLI 실행을 권한 분류기가 막지 않게 허용 규칙을 더한다

**What to build:** admin 03 구현 세션이 PR 직전에 `coderabbit review --agent --include-untracked --base origin/dev`를 돌리자 Claude Code 권한 분류기가 `Sensitive Information Leakage`(코드를 외부 서비스로 보내는 일)로 막았고, 대체 리뷰 둘(`bug-perf-review`, `/security-review`)로 갔다. `.claude/settings.json`의 `permissions.allow`에는 `coderabbit`을 다루는 규칙이 없었다. 사용자가 2026-12-01에 허용 규칙을 더하자고 답했다(대기열 항목 `coderabbit-cli-allow-rule-missing`의 판정).

**고치는 곳.** `.claude/settings.json`의 `permissions.allow`에 `Bash(coderabbit review:*)` 한 줄을 더한다. `coderabbit review`로 시작하는 Bash 명령만 허용한다. `.claude/agents/coderabbit-review.md`에서 리뷰를 도는 명령(3단계의 `coderabbit review --agent --include-untracked`와 `coderabbit review findings`)이 이 앞부분을 쓰고, 같은 파일이 부르는 `coderabbit --version`, `coderabbit auth status`, `coderabbit --usage`는 이 규칙에 들지 않는다.

**이번에 바꾸지 않는 것.**
- `deny` 규칙과 다른 허용 규칙, 훅 등록.
- `.claude/agents/coderabbit-review.md` 11행이 나열한 CLI가 findings를 내지 못하고 끝나는 모든 길(미설치, 로그인 없음, 좌석 거절, 한도 초과, 인증 오류, 비정상 종료). 분류기 거부는 그 나열에 들지 않는다. 허용 규칙으로 막힘이 사라지는지를 먼저 보고, 다시 막히면 그 나열에 분류기 거부를 더할지를 그때 정한다.

**알려진 한계.** 허용 규칙이 분류기의 이 거부까지 풀어 주는지는 이 PR에서 재지 못했다. 이 규칙이 주 체크아웃에 닿은 뒤 처음 도는 PR 직전 리뷰가 그 시험이고, 거기서도 막히면 이 항목을 다시 연다. 같은 리뷰에서 둘을 더 본다. 첫째, 에이전트의 1·2단계 명령(`coderabbit --version`, `coderabbit auth status`, `coderabbit --usage`)은 이 규칙 밖이라 막히면 "미설치/로그인 없음"으로 잘못 보고될 수 있으니, 그렇게 보고되면 11행의 나열에 분류기 거부를 함께 넣는다. 둘째, `:*` 접미가 이 설치에서 먹는지 본다. 안 먹으면 `Bash(coderabbit review *)`로 바꾼다.

**대기열:** coderabbit-cli-allow-rule-missing

**Status:** done

- [x] `.claude/settings.json`의 `permissions.allow`에 `Bash(coderabbit review:*)`가 들고, 다른 줄은 그대로다
- [x] 대기열 항목 `coderabbit-cli-allow-rule-missing`의 상태가 닫힘으로 바뀌고, 사용자의 답이 승인 줄에 있다
- [x] 일지가 있고 이 PR의 셀프 리뷰 결과를 담는다
