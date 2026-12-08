# mutate-check-new-table-marker-quality: 베이스에 없던 새 변이 표를 이름 없이 `--check`하면 표지의 품질 검사를 건너뛰어 단언 풀이 줄 표지가 커밋에서야 거부된다

**상태:** 열림
**어디로:** `tools/mutate.py`(베이스에 없던 새 표나 새 변이는 이름·번호·`--since` 없이 돌린 `--check`도 표지의 품질을 보게 한다. 옛 표 전체에 걸면 멈춘다는 독스트링의 까닭(옛 변이 3613개 가운데 표지 없는 빨강 1883개, 단언 풀이 줄 표지 176개)은 그대로 지킨다)
**승인:** 자체 승인 2026-11-25, `mutate-marker-discovery`의 12회차(이미 있는 지침을 어긴 사건이라 회차를 센다. 더하는 것이라 다섯 번째에 반영한다. 닫힌 항목의 도구는 어긋난 변이의 출력을 남기게 했지만 이름 없는 `--check`는 그대로다), 일지 2026-11-25-1712-session-asks-extractor.md, 2026-12-02-2008-admin-document-chunks-and-parsed-content.md(13회차), 2026-12-03-0100-admin-search-test.md(14회차: 새 변이 표를 이름 없는 `--check`로 점검해 "원문이 한 번씩 있다"를 받았는데, 변이를 돌리자 표지 하나가 "시험의 원문에 글자 그대로 있다"며 거부되어 표를 다시 고쳤다. 앞서 표지 둘이 pytest 단언 풀이 줄이라는 이유로 거부된 적도 있다. 이번에는 커밋 전에 변이 실행에서 드러나 잃은 것은 시간이다), 2026-12-08-1653-backup-upgrade-01-backup-volume-and-schedule-table.md(15회차: 변이 표 전체 실행(`tools/mutate.py` 이름 없이)은 호출 한 토막 표지 `run_in_selector_loop(run_worker(settings))`를 받았고 커밋의 `--staged`만 거부했다), ADR 불필요

session-asks-extractor 세션이 새 변이 표(그때 변이 13개)를 이름 없는 `--check`로 커밋 전에 두 번 돌려 원문이 한 번씩 있다는 말을 들었지만, 첫 커밋 시도에서 pre-commit의 `check-mutations`(`--staged`)가 표지 여럿(예: `assert 2 == 1`, `assert ['t1', 't2'] == ['t1']`)을 단언 풀이 줄이라며 거부했다. 거부는 `parallel-checks`가 pytest의 4200초 제한까지 돈 뒤에 왔다. 세션은 시험 단언에 실행 때 만든 메시지를 달고 그 메시지를 표지로 바꾼 뒤 커밋을 다시 시도했다. 잃은 것은 시간이고 데이터는 아니다.

`mutate-marker-discovery`의 8회차("07 세션은 `--check`만 돌리고 `--staged`는 돌리지 않았다")와 11회차("앞의 두 바퀴는 이름 없는 `--check`만 돌려 거부가 커밋 때까지 드러나지 않았다")가 같은 갈래다. 그 항목을 닫은 고침은 어긋난 변이의 실패 출력을 남기는 것이었고, 이름 없는 `--check`가 품질 검사를 건너뛰는 것은 그대로였다. 품질 검사를 이름 없는 실행에 걸지 않은 까닭은 옛 표를 다시 돌릴 때마다 멈추기 때문이다(`tools/mutate.py` 독스트링의 "표지의 품질"). 새 표에는 그 까닭이 닿지 않는다. 같은 사건을 훅 순서로 푸는 길은 `precommit-mutations-after-tests`(7회차)에 있다. 순서가 바뀌어도 이 항목은 거부가 `--check` 단계에서 일찍 드러나게 한다.
