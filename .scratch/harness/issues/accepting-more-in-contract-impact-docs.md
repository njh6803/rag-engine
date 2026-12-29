# accepting-more-in-contract-impact-docs: 계약 버전을 가리는 문서 셋에 "받던 결과를 바꾼 것으로 보지 않는" 변경 셋을 옮긴다

**What to build:** ADR 0031의 이력 2026-12-24가 계약 버전을 올리지 않아도 되는 변경 셋을 더 정했다. 전에 거절하거나 건너뛰던 것을 받게 되는 변경(예: `.txt` 파일 올리기), 칸의 뜻은 그대로이고 값이 그 뜻에 더 맞게 되는 변경, 서버를 지키려고 두는 상한이면서 운영자가 설정으로 늘려 전처럼 쓸 수 있는 것이다. 같은 규칙을 옮겨 적은 문서가 셋이라, 고치지 않으면 PR을 쓰는 세션과 명세를 검토하는 에이전트가 옛 기준으로 `/api/v2`를 요구한다.

**대기열:** 없음

**Status:** done

**근거:** ADR 0031 이력 2026-12-24, 일지 `docs/journal/2026-12-24-1743-db-source-tickets.md`의 "물은 것과 답" 2.

**이번에 바꾸지 않는 것.** 리뷰 봇의 지시문(`.github/workflows/claude-code-review.yml`)이다. 그 파일을 바꾼 PR에는 다른 파일을 함께 실을 수 없어(그 워크플로의 `Fail when Claude left no comment` 단계) 티켓 `review-bot-accepting-more-is-not-a-break`가 따로 고친다. 그 티켓의 초안은 위 일지의 "하네스 티켓 초안"에 있다.

- [x] `.github/PULL_REQUEST_TEMPLATE.md`의 "계약 영향" 둘째 물음, `.claude/skills/implement/SKILL.md`의 둘째 물음, `.claude/agents/spec-reviewer.md` "계약 영향" 항목의 둘째 물음에 셋이 들었고, 셋 모두 업그레이드 안내에 적는다는 말이 붙었다.
- [x] 세 문서의 문장을 ADR 0031 이력 2026-12-24의 세 항목과 한 줄씩 맞대 본 결과가 일지에 있다. 상한에는 "서버를 지키려고 두는"과 "운영자가 설정으로 늘려 전처럼 쓸 수 있는"이라는 두 조건이 모두 있다.
- [x] 세 문서의 다른 글자는 그대로다.
