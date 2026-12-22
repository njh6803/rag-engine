# default-models-5-6: 지시문의 모델 값을 Sonnet 5.6과 Opus 5.6으로 고친다

**What to build:** `next-session`의 결정표와 `directive.md`(잇는 지시문, 사다리)가 지시문의 "모델" 줄에 적는 `Sonnet 5.5`와 `Opus 5.5`를 `Sonnet 5.6`과 `Opus 5.6`으로 고친다. `open-session` 4의 모델 이름 바꾸기 예시와 `tools/open_session.ps1`에서 결정표의 칸을 예로 든 주석 한 줄도 같이 고친다. `Fable 5.2`와 노력 값은 그대로다. 값을 정한 것은 사용자다(2026-12-22, "이제 소넷5.6이랑 opus5.6이랑 fable5.2가 기본이야").

`evals/`, 프로브 결과, ADR 0019의 판정 모델 `claude-opus-5-5`와 그 모델을 적은 `src/`·`tests/`의 자리는 고치지 않는다. 세션 모델이 아니라 제품과 평가가 기록한 값이고, 바꾸면 판정 기록과 어긋난다. `tools/open_session.ps1`의 나머지 `Sonnet 5.5`·`Opus 5.5`는 그 앱 버전에서 본 메뉴 이름의 관찰 기록이라 둔다.

**대기열:** `next-session-old-model-names`

**Status:** done

- [x] 결정표, `directive.md`, `open-session`이 `Sonnet 5.6`·`Opus 5.6`을 적는다
- [x] 옛 버전의 값을 이어받은 지시문은 결정표의 버전으로 바꿔 적는다는 문장이 `directive.md`의 잇는 지시문에 있다(셀프 리뷰가 낸 갈래다. 옛 값이 그대로 이어지면 사다리에 없어 막혀도 올라가지 않았다)
- [x] `.claude/`에 옛 이름이 남지 않는다(`git grep -n -E "(Sonnet|Opus)[ -]5\.5|claude-(sonnet|opus)-5-5" -- .claude`가 비었다)

## Comments

- 2026-12-22 셀프 리뷰(두 축). 고친 것은 이 티켓에 틀리게 적었던 판정 모델 이름, 옛 값을 이어받는 갈래, `directive.md`의 조사와 ADR 설명 문장이다. 남긴 것은 같은 모델 이름이 세 스킬 파일에 흩어진 구조다. 이름이 다시 바뀔 때의 비용이고 대기열 `model-menu-name-drift`(2026-11-28에 만료)가 짚은 것이다.
- 병합 뒤에도 주 체크아웃과 먼저 딴 워크트리의 스킬 사본은 당기거나 합치기 전까지 옛 값을 낸다.
- 2026-12-22: 스크립트가 앱의 모델 메뉴에서 `Sonnet 5.6`·`Opus 5.6`을 찾아 고르는지는 확인하지 않았다. 같은 날 `tools/open_session.ps1`이 앱 창을 찾지 못해 돌릴 수 없었다. 티켓 10 세션은 앱의 세션 시작 도구로 `claude-sonnet-5-6`을 지정해 열렸다.
