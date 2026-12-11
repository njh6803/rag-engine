# to-tickets-evidence-file-exception: 티켓에도 코드를 읽은 근거 파일을 적을 자리를 열고, 명세 검토가 그 목록을 열어 둔 결정으로 읽지 않게 한다

**What to build:** 티켓을 쓰는 세션이 "코드를 읽었다"고 적을 때 근거 파일을 적어도 되도록 두 지침의 어긋남을 푼다. 지금은 이렇게 어긋나 있다.

- `docs/agents/issue-tracker.md`의 프로브와 근거 절은 코드를 읽었다고 적은 사실에는 읽은 파일과 버전을 함께 적으라고 한다. 명세 밖의 글에서는 근거 파일을 그 문장 곁에 적는다.
- `.claude/skills/to-tickets/SKILL.md`의 마지막 문단은 명세가 고칠 자리로 정하지 않은 구현 파일의 경로를 티켓에 적지 말라고 한다. 그래서 티켓에 코드를 읽었다는 사실을 적는 세션은 파일을 빼면 근거 규칙을, 적으면 이 문단을 어긴다. `to-spec`은 같은 어긋남을 앞 티켓(`claim-evidence-rule-in-issue-tracker`)에서 풀었고 `to-tickets`만 남았다.
- `.claude/agents/spec-reviewer.md`의 질문 1은 Further Notes를 명세가 정하지 않고 둔 결정의 자리로 읽는다. 앞 티켓 뒤로 명세는 코드를 읽은 근거 파일 목록도 Further Notes에 모으므로, 검토자가 그 목록을 열어 둔 결정으로 읽고 판정하려 들 수 있다. 한 자리에 두 용도가 섞인다.

**고치는 곳 1: `.claude/skills/to-tickets/SKILL.md`.**
- 마지막 문단에 예외 갈래를 하나 더한다. 티켓에서 코드를 읽었다고 적은 사실은 근거가 된 파일을 읽은 커밋과 함께 그 문장 곁에 적는다. 자리는 문단 끝의 대기열 400·30 인용 뒤, 프로토타입 조각 예외 앞이다. 그 앞 문장의 "그 경로"가 가리키는 말을 흐리지 않기 위해서다(`to-spec`의 같은 문장도 이 순서다). 규칙의 원천이 `docs/agents/issue-tracker.md`의 프로브와 근거 절이라고 가리키고, 규칙 원문은 옮겨 쓰지 않는다. 그 절에 없는 허용(예: 명세 Further Notes의 목록을 가리키기만 해도 된다)은 더하지 않는다.
- 첫머리 `프로젝트 사본` 주석에서 템플릿 뒤 문단의 경로 규칙을 저장소 관행에 맞춘 것(대기열 400)이라는 항목에 이 예외와 출처(이 저장소 대기열 `to-tickets-path-rule-vs-evidence-file`)를 한 문장으로 잇는다. 센티널 낱말 `프로젝트 사본`과 "일곱을 더했다"의 수는 그대로 둔다(앞 티켓이 `to-spec`에서 한 것과 같은 방식이다. 한 항목의 두 절이다).

**고치는 곳 2: `.claude/agents/spec-reviewer.md`.**
- 질문 1에서 Further Notes를 열어 둔 결정의 자리로 읽는 문장에, Further Notes에는 명세가 코드를 읽었다고 적은 사실의 근거 파일 목록이 읽은 커밋과 함께 든다는 말을 단다. 그 목록은 열어 둔 결정이 아니므로 이 질문의 판정 대상에서 빼고, 목록의 파일은 적힌 커밋의 내용으로(`git cat-file -e`로 실재를, `git show`로 적힌 사실을 받치는지를, 라이브러리는 설치한 버전의 소스로) 보고, 체크리스트 4는 경로 표기가 지금의 저장소와 맞는지만 본다고 적는다. 이 말은 "박히지 않으면 티켓에 넘겨도 된다"는 판정 문장 뒤에 둔다. 규칙의 원천은 같은 절을 가리킨다.

**이번에 바꾸지 않는 것.**
- `docs/agents/issue-tracker.md`와 `to-spec`. 앞 티켓이 이미 고쳤고 원천이 그 절 한 곳이다.
- `to-tickets` 본문의 다른 문단과 티켓 템플릿. 티켓에 근거 파일을 모으는 새 칸을 만들지 않는다. 티켓에는 Further Notes 같은 자리가 없고, 문장 곁에 적는 것이 이 저장소의 명세 밖 규칙이다.
- 새 훅이나 검사. 이 일은 두 지침의 어긋남을 푸는 고침이라 사건 하나로 반영하고(`CLAUDE.md` 교정 루프), 지침의 자리를 옮기고 넓히는 문서 고침이다.

**대기열:** to-tickets-path-rule-vs-evidence-file

**Status:** done

- [x] `to-tickets` 마지막 문단이 코드를 읽었다고 적은 사실의 근거 파일을 예외로 두고, 그 파일을 읽은 커밋과 함께 문장 곁에 적는다고 말한다. 원천은 `docs/agents/issue-tracker.md`의 프로브와 근거 절이라고 가리키고 규칙 원문을 옮겨 쓰지 않는다
- [x] `to-tickets` 첫머리 `프로젝트 사본` 주석이 새 예외와 출처를 담고, 센티널 낱말과 "일곱을 더했다"는 그대로다
- [x] `spec-reviewer` 질문 1이 Further Notes에 근거 파일 목록도 든다고 말하고, 그 목록을 열어 둔 결정의 판정 대상에서 뺀다
- [x] `uv run python tools/check_instructions.py`가 통과한다. 나머지 검증은 `.claude/` 아래를 고친 커밋이 부르는 pre-commit의 검사 러너가 돈다
- [x] 대기열 항목 `to-tickets-path-rule-vs-evidence-file`의 상태가 닫힘으로 바뀐다(닫힘 꼴은 `.scratch/retro-queue/README.md`)
- [x] 일지가 있고 이 PR의 셀프 리뷰 결과를 담는다
