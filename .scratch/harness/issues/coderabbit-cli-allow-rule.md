# coderabbit-cli-allow-rule: PR 직전 리뷰의 CodeRabbit CLI 실행을 권한 분류기가 막지 않게 허용 규칙을 더한다

**What to build:** admin 03 구현 세션이 PR 직전에 `coderabbit review --agent --include-untracked --base origin/dev`를 돌리자 Claude Code 권한 분류기가 `Sensitive Information Leakage`(코드를 외부 서비스로 보내는 일)로 막았고, 대체 리뷰 둘(`bug-perf-review`, `/security-review`)로 갔다. `.claude/settings.json`의 `permissions.allow`에는 `coderabbit`을 다루는 규칙이 없었다. 사용자가 2026-12-01에 허용 규칙을 더하자고 답했다(대기열 항목 `coderabbit-cli-allow-rule-missing`의 판정).

**고치는 곳.** `.claude/settings.json`의 `permissions.allow`에 `Bash(coderabbit review --agent --include-untracked)`와 `Bash(coderabbit review findings)` 두 줄을 더한다. 처음에는 `Bash(coderabbit review:*)` 한 줄(`coderabbit review` 뒤의 모든 옵션 허용)을 더하려 했으나, 그 규칙은 `-c/--config <파일>`(임의 파일을 추가 지시로 외부 서비스에 보낸다), `--api-key`, `--use-credits`까지 묻지 않고 허용한다는 지적을 자동 보안 리뷰와 `bug-perf-review`가 냈고, 사용자에게 다시 물어 "정확히 쓰는 명령만 허용"을 골랐다. 두 줄은 `.claude/agents/coderabbit-review.md` 3단계가 부르는 `coderabbit review --agent --include-untracked`와 그 파일 23행의 `coderabbit review findings`와 글자가 같은 명령만 맞는다(정확히 같은 명령만 맞는 규칙으로 쓴 것이고, 이 설치에서 그렇게 맞는지는 재지 않았다). `--dir`, `--base`, `-c` 같은 옵션이 더 붙은 실행과 같은 파일의 `coderabbit --version`, `coderabbit auth status`, `coderabbit --usage`는 이 규칙에 들지 않으므로 그때마다 묻는다.

**이번에 바꾸지 않는 것.**
- `deny` 규칙과 다른 허용 규칙, 훅 등록.
- `.claude/agents/coderabbit-review.md` 11행이 나열한 CLI가 findings를 내지 못하고 끝나는 모든 길(미설치, 로그인 없음, 좌석 거절, 한도 초과, 인증 오류, 비정상 종료). 분류기 거부는 그 나열에 들지 않는다. 허용 규칙으로 막힘이 사라지는지를 먼저 보고, 다시 막히면 그 나열에 분류기 거부를 더할지를 그때 정한다.

**알려진 한계.** 허용 규칙이 분류기의 이 거부까지 풀어 주는지는 이 PR에서 재지 못했다. 이 규칙이 주 체크아웃에 닿은 뒤 처음 도는 PR 직전 리뷰가 그 시험이고, 거기서도 막히면 이 항목을 다시 연다. 같은 리뷰에서 둘을 더 본다. 첫째, 에이전트의 1·2단계 명령(`coderabbit --version`, `coderabbit auth status`, `coderabbit --usage`)은 이 규칙 밖이라 막히면 "미설치/로그인 없음"으로 잘못 보고될 수 있으니, 그렇게 보고되면 11행의 나열에 분류기 거부를 함께 넣는다. 둘째, 두 줄이 글자 그대로 같은 명령에만 맞는지와 이 설치에서 실제로 먹는지 본다. 셋째, 폴더를 좁혀 도는 `--dir <폴더>` 실행(150개 한도에 걸릴 때)은 규칙 밖이라 그때마다 묻는다. 그 불편이 잦으면 `--dir` 한 꼴을 더할지를 그때 정한다.

**대기열:** coderabbit-cli-allow-rule-missing

**Status:** done

- [x] `.claude/settings.json`의 `permissions.allow`에 `Bash(coderabbit review --agent --include-untracked)`와 `Bash(coderabbit review findings)`가 들고, 다른 줄은 그대로다(`Bash(coderabbit review:*)`는 들지 않는다)
- [x] 대기열 항목 `coderabbit-cli-allow-rule-missing`의 상태가 닫힘으로 바뀌고, 사용자의 답이 승인 줄에 있다
- [x] 일지가 있고 이 PR의 셀프 리뷰 결과를 담는다
