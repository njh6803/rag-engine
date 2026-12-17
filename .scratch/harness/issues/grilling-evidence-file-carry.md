# grilling-evidence-file-carry: 조사 보고를 일지, ADR, 명세로 옮길 때 사실마다 붙어 온 파일과 행을 함께 옮기게 한다

**What to build:** `.claude/skills/grilling/SKILL.md`의 사실 찾기 문단(조사 서브에이전트에게 보고를 근거의 종류로 갈라 달라고 하는 문단)에 문장 몇 개를 더한다. 서브에이전트의 보고는 사실마다 파일과 행을 붙여 오는데, 설계 인터뷰를 하는 세션이 그 사실을 일지의 "확인한 것"이나 ADR로 옮기며 파일을 빼고 괄호에 "코드"라고만 적거나 근거를 적지 않은 일이 있었다. 셀프 리뷰의 표준 축이 `docs/agents/issue-tracker.md`의 "명세에서 코드를 읽은 근거는 Further Notes에 모은다" 문단과 근거를 적는 규칙을 들어 하드 위반으로 냈고, 커밋 전에 파일과 행을 되붙였다. 앞서 같은 모양으로 걸린 일(`to-spec-path-rule-vs-evidence-citation`, `to-tickets-path-rule-vs-evidence-file`)은 두 지침이 어긋나 근거 파일을 적을 자리가 없던 것이었다. 이번은 적을 자리가 있는데 옮기다 잃은 것이라 옮기는 순간의 문장이 필요하다.

**더하는 문장의 뜻.**
- 보고를 일지, ADR, 명세로 옮길 때는 사실마다 붙어 온 파일과 행을 함께 옮긴다. 코드를 읽은 사실이면 읽은 커밋을, 설치한 라이브러리의 소스면 설치한 버전도 함께 옮긴다. 명세에서 코드를 읽은 근거 파일은 본문이 아니라 Further Notes에 모으고, 프로브 파일은 근거를 드는 자리에서 파일 이름으로 가리킨다.
- 이 세션이 직접 연 파일에서 얻은 사실은 이 세션이 읽었다고 적고 그 파일과 읽은 커밋(라이브러리 소스면 설치한 버전)을 붙인다. 파일 없이 "코드를 읽었다"만 적지 않는다.
- 컨텍스트 압축으로 보고가 요약되어 옮길 파일이 없으면 `tools/extract_asks.py agents`로 보고를 되살리거나 그 서브에이전트에게 다시 묻고, 파일을 다시 열어 붙이며, 그러지 못하면 어림이라고 적는다.
- 명세에서 이 파일들이 어디에 모이는지는 `docs/agents/issue-tracker.md`의 프로브와 근거 절이 정한다. 이 문장들은 그 절의 규칙을 되풀이하지 않고, 같은 문단의 바로 앞 문장이 그 절을 이미 가리키므로 그 문장 뒤에 잇는다.

**고치는 곳.** `.claude/skills/grilling/SKILL.md`의 사실 찾기 문단 끝(문장 몇 개), 같은 파일 머리의 프로젝트 사본 주석(더한 문단을 적는 자리. 이 주석이 `tools/check_instructions.py`의 센티널이라 지우지 않고 한 문장만 더한다).

**이번에 바꾸지 않는 것.**
- 검사를 두는 일. 표준 축이 짚은 ADR 0032의 문장(작업을 세는 코드가 없다, 로그가 표준 출력으로만 나간다 등)은 코드의 사실을 평서문으로 적어 정해진 표지가 없고, 그런 문장을 기계로 가를 규칙이 없다.
- 근거 규칙의 원천(`docs/agents/issue-tracker.md`의 프로브와 근거 절)의 고침.
- `to-spec`, `to-tickets`, `grill-with-docs` 스킬의 고침. 앞 회차들이 이미 그 스킬들에서 다뤘다.

**대기열:** evidence-file-dropped-when-transcribing-report

**Status:** done

- [x] `.claude/skills/grilling/SKILL.md`의 사실 찾기 문단 끝에 위 뜻의 문장들이 있고, 그 문장들은 `docs/agents/issue-tracker.md`의 프로브와 근거 절을 가리키는 문장 바로 뒤에 이어진다
- [x] 같은 파일 머리의 프로젝트 사본 주석에 이 문단을 더했다는 문장이 있고 센티널(`프로젝트 사본`)은 그대로다
- [x] `uv run python tools/check_instructions.py`와 `uv run pytest tests/tools/test_check_instructions.py`가 초록이다
- [x] 이 변경과 같은 뜻의 옛 말이 남은 곳이 없다(`CLAUDE.md` 작업 규약 4의 명령으로 "파일과 행" 낱말을 대 본다)
- [x] 대기열 항목 `evidence-file-dropped-when-transcribing-report`의 상태가 닫힘으로 바뀌고 이 티켓 경로가 적힌다
- [x] 일지가 있고 이 PR의 셀프 리뷰 결과를 담는다
