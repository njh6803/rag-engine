# implement-skill-journal-pointer: implement 스킬의 일지 포인터에 셀프 리뷰 두 축의 보고가 각각 받은 턴에 옮겨진다는 구절을 더한다

**What to build:** `.claude/skills/implement/SKILL.md`의 "Once done, use /code-review" 줄을 고친다. 지시문은 이 줄에 리뷰를 부르기 전에 일지가 없으면 머리 한 줄 파일로 먼저 만들고 두 리뷰의 보고는 받은 턴에 옮긴다는 문장을 더하라고 했다. 그런데 그 문장은 앞 티켓 `implement-journal-before-review`(2026-11-21)가 이미 이 줄에 넣었고, 일지 파일의 존재 확인법까지 달려 있다. 같은 문장을 한 벌 더 두면 한쪽만 고쳐져 어긋나므로 더하지 않는다.

남은 틈은 대기열 20회차가 보여 준다. 대기열 항목의 서술에 따르면(그 회차의 일지 `docs/journal/2026-12-09-1758-backup-upgrade-15-upgrade-test-and-rc3-sample.md`는 "두 보고를 함께 옮겼다"까지만 적고 일지 파일이 리뷰 전에 있었는지는 말하지 않는다) 그 세션은 일지 파일을 리뷰 전에 만들어 두었고(앞 티켓의 문장 앞 절반은 지켰다), 셀프 리뷰 표준 축의 보고를 받은 턴에 지적을 판정해 코드와 문서를 고치고도 일지에는 옮기지 않았다. 호출을 열 번쯤 한 뒤 명세 축의 보고가 온 턴에 두 보고를 함께 옮겼다. 지금 문장의 "셀프 리뷰와 PR 직전 리뷰의 보고"는 리뷰 단위로 읽혀, 셀프 리뷰의 두 축이 따로 오는 보고라는 사실이 보이지 않는다. 그래서 셀프 리뷰는 두 축의 보고가 따로 오면 먼저 온 축도 다른 축을 기다리지 않고 그 턴에 옮긴다는 구절 하나만 더한다(명세가 없어 축이 하나뿐인 갈래가 있어 "따로 오면"으로 쓴다). 이름 짓기와 옮기는 때의 본문은 이미 가리키는 `merge.md` 3과 `code-review` 6단계 끝에 두고 되풀이하지 않는다.

이 티켓의 몫은 `implement` 스킬 한 자리다. 대기열 `review-report-journal-lag`의 남은 갈래(그 항목의 승인 줄이 아직 남았다고 적은 10회차, 11회차, 14회차. 보고 직후나 판정을 옮기기 전에 컨텍스트 압축이 낀 갈래이고, 그 줄의 목록 자체는 이 티켓이 다시 세지 않았다)는 닿지 않으므로 항목은 닫지 않고 열어 둔다. 같은 파일을 고치는 다른 대기열 항목(`decision-word-residue-after-fix`, `handoff-receiver-unwritten-at-implement`, `surface-tests-after-implementation`)은 이번에 열지 않는다. ADR은 필요 없다(지침 한 구절을 더하는 일이고 계약이나 구조를 바꾸지 않는다).

**대기열:** review-report-journal-lag

**Status:** done

- [x] `.claude/skills/implement/SKILL.md`의 "Once done, use /code-review" 줄이 셀프 리뷰의 두 축 보고가 따로 오면 먼저 온 축의 보고도 다른 축을 기다리지 않고 받은 턴에 옮긴다고 말한다
- [x] 새 구절이 이름 규칙과 옮기는 때의 본문을 되풀이하지 않고, 앞 티켓이 넣은 문장을 한 벌 더 두지 않는다(그 줄의 기존 문장에 이어 붙인다)
- [x] 스킬 머리 주석(센티널)의 "더했다" 목록 가운데 "리뷰 전 일지 파일과 보고 옮기기의 포인터" 항목이 이 구절을 담는다
- [x] 대기열 항목 `review-report-journal-lag`의 승인 줄 일부 반영 문구가 이번에 반영한 몫(`implement`의 두 축 각각 옮기기)을 적고, 남은 것은 압축이 보고 직후나 판정을 옮기기 전에 끼는 갈래라는 기존 말이 그대로다. 상태는 `열림`이다
- [x] 지침 검사(`tools/check_instructions.py`)와 손으로 치는 검사 다섯(테스트, 린트, 포맷 검사, 타입체크, import 경계)이 초록이다(테스트는 커밋의 pre-commit이 갈음한다)
- [x] 회고 반영: 대기열 항목 `review-report-journal-lag`의 어디로 줄에 이미 반영된 자리를 적었다(지시문이 이미 있는 문장을 더하라고 한 까닭이다), `check-quotes-verbatim-paste`에 13회차를 더했다, 일지 `2026-12-11-1018-implement-skill-journal-pointer.md`

## Comments
