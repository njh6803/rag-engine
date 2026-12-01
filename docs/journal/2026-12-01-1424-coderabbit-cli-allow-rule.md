# harness coderabbit-cli-allow-rule: CodeRabbit CLI 허용 규칙 · 2026-12-01

admin 03을 병합한 같은 세션에서 이어 했다(Sonnet 5.5 / high). 앞 일지 `2026-12-01-1226-admin-operator-account-schema.md`의 회고가 넘긴 항목 `coderabbit-cli-allow-rule-missing`을 사용자가 "네, 더해 주세요"로 승인해서 연 harness 티켓이다. 티켓은 `.scratch/harness/issues/coderabbit-cli-allow-rule.md`, 브랜치는 `chore/coderabbit-cli-allow-rule`이다.

## 한 것

- `.claude/settings.json`의 `permissions.allow`에 `Bash(coderabbit review:*)`를 더했다. `coderabbit review`로 시작하는 Bash 명령만 허용한다. 다른 줄은 그대로다.
- 대기열 항목 `coderabbit-cli-allow-rule-missing`을 닫고 승인 줄에 사용자의 답을 적었다.
- 티켓의 "이번에 바꾸지 않는 것"에 `.claude/agents/coderabbit-review.md` 11행을 적을 때, `coderabbit-review.md`에 막혔을 때의 갈래가 이름으로 따로 있다고 잘못 적었다가 파일을 grep해 고쳤다(그 나열은 미설치, 로그인 없음, 좌석 거절, 한도 초과, 인증 오류, 비정상 종료이고 분류기 거부는 없다).

## 남은 위험

- 허용 규칙이 권한 분류기의 `Sensitive Information Leakage` 거부까지 푸는지는 재지 못했다. 이 규칙이 주 체크아웃에 닿은 뒤 처음 도는 PR 직전 리뷰가 시험이다. 다시 막히면 항목을 다시 열고, `coderabbit-review.md` 11행의 나열에 분류기 거부를 더할지 정한다.
- 이 PR이 `.claude/settings.json`을 고치므로 병합 직후 주 체크아웃을 당기기 전까지 새 세션이 옛 규칙으로 돌 수 있다. 훅 등록은 주 체크아웃의 사본을 따르는 것이 `.claude/rules/tools.md`에 있으나(`CLAUDE_PROJECT_DIR` 항목), 허용 규칙도 같은지는 그 문서에 없고 재지 않았다. 훅과 같은 모양일 것으로 어림한다.
- 이전 PR들(admin 명세 등)에서는 같은 `.claude/settings.json`에 규칙이 없을 때도 CLI가 돌았다. 그러니 규칙의 부재만으로 이번 거부를 설명하지는 못한다. 위 한계와 같은 이야기이고, 규칙이 닿은 뒤의 첫 리뷰가 시험이다.

## 셀프 리뷰(`/code-review`, 기준 136a328, 수정 2개·미추적 2개·커밋 0개)

### 표준 축 보고(Critical·Major 없음)

- Minor, 티켓의 셋째 수용 기준(일지가 이 PR의 셀프 리뷰 결과를 담는다)이 `[x]`인데 일지에 그 절이 없었다.
- Minor, 티켓 "고치는 곳"의 "`coderabbit-review.md`가 부르는 명령이 이 앞부분을 쓴다"는 보편 주장인데 같은 파일이 `coderabbit --version`, `coderabbit auth status`, `coderabbit --usage`도 부른다. 리뷰를 도는 명령으로 좁힌다.
- Nit, 일지 "남은 위험"이 허용 규칙도 주 체크아웃을 따른다는 것을 `.claude/rules/tools.md`의 훅 항목에 기댔다. 그 문서에는 허용 규칙 이야기가 없다.
- 냄새는 찾지 못했다. 사건 문장의 `--base origin/dev`는 에이전트 정의에 없는 옵션이고 본 세션이 붙인 것이라 모순이 아니다. 사용자 수준 설정(`~/.claude/settings.json`)은 보지 못했다.

### 명세 축 보고(Critical 없음)

- (a) 일지에 셀프 리뷰 절이 없는데 셋째 칸이 `[x]`다. 표준 축과 같은 지적이다.
- (c) 티켓이 `coderabbit-review.md` 11행을 따옴표로 인용하면서 "모든"이 빠졌다(원문: "CLI가 findings를 내지 못하고 끝나는 모든 길").
- (c) 위 Minor의 "부르는 명령" 문장과 같은 지적(15행 `coderabbit --version`·`coderabbit auth status`, 16행 `coderabbit --usage`).
- (c) 일지의 `CLAUDE_PROJECT_DIR` 인용이 허용 규칙을 받치지 않는다. 표준 축과 같은 지적이다.
- (b) 범위 넘침 없음. 대기열 닫힘 줄은 `.scratch/retro-queue/README.md`의 모양을 따르고 `tools/queue_open_rows.py`가 열린 목록에서 뺀다. `.scratch/plan.md`에 harness 티켓이 오르지 않아 재생성은 필요 없다.

### 판정과 반영

**고친 것**

- 티켓의 인용을 원문대로 "CLI가 findings를 내지 못하고 끝나는 모든 길"로 고쳤다(따옴표 없이 풀어 적었다).
- 티켓의 "고치는 곳"을 "`.claude/agents/coderabbit-review.md`에서 리뷰를 도는 명령(3단계의 `coderabbit review --agent --include-untracked`와 `coderabbit review findings`)이 이 앞부분을 쓰고, 같은 파일이 부르는 `coderabbit --version`, `coderabbit auth status`, `coderabbit --usage`는 이 규칙에 들지 않는다"로 좁혔다. 줄 번호는 `coderabbit-review.md`를 Grep해 15·16·17·23행의 낱말로 대 보고 적었다.
- 일지 "남은 위험"의 둘째 항목을 "훅과 같은 모양일 것으로 어림한다. 허용 규칙도 같은지는 그 문서에 없고 재지 않았다"로 낮췄다.
- 일지의 "그 파일"을 `coderabbit-review.md`로 풀어 적었다. 이전 PR들에서 규칙 없이 CLI가 돌았다는 긴장을 "남은 위험"에 한 줄 적었다.
- 이 절을 더해 셋째 칸의 `[x]`를 사실로 만들었다.

**남긴 것과 이유**

- 없다. 위 지적은 모두 고쳤다.

**다시 돌린 것**

- 커밋이 부르는 pre-commit은 `.claude/settings.json`이 든 커밋이라 전체 검사 러너가 돈다. 첫 시도는 6141개 가운데 둘(`test_admin_pull_source_stuck_calls.py`의 두 시험)이 부하 아래에서 빨갰고, 그 파일만 홀로 돌리면 13개가 모두 초록(109초)이라 같은 커밋을 다시 쳤다. 이 변경이 닿지 않는 파일이고, 이 종류(부하 아래의 시간 단언)는 닫힌 채 두기로 한 것이라 새 사례는 일지에만 적는다. 재시도의 결과는 PR 본문에 적는다.

**PR 직전 리뷰에 밀 주장(이번에 새로 쓴 사실 문장)**

- 티켓: "`.claude/agents/coderabbit-review.md`에서 리뷰를 도는 명령(3단계의 `coderabbit review --agent --include-untracked`와 `coderabbit review findings`)이 이 앞부분을 쓰고, 같은 파일이 부르는 `coderabbit --version`, `coderabbit auth status`, `coderabbit --usage`는 이 규칙에 들지 않는다."
- 일지: "허용 규칙도 같은지는 그 문서(`.claude/rules/tools.md`)에 없고 재지 않았다."
