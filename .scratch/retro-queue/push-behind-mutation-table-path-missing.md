# push-behind-mutation-table-path-missing: 푸시 훅의 설명 글과 하네스 규칙이 이 저장소에 없는 변이 표를 근거로 가리킨다

**상태:** 열림
**어디로:** `tools/hook_push_behind_main.py`의 `quiet_git` 독스트링, `.claude/rules/tools.md`의 외부 명령 시간 제한 항목(없는 `.scratch/harness/probes/push_behind_hook_mutations.toml`을 가리키는 두 문장. agent-os에서 잰 기록이라고 밝히거나 표를 이 저장소에 새로 짓는다. 그때 `tests/tools/test_hook_push_behind_main.py`의 `test_origin에_dev가_있으면_작업_브랜치는_dev에_견준다` 안의 "변이 표" 주석도 함께 본다)
**승인:** 자체 승인 2026-12-30, 1회차(고침이라 사건 하나로 반영한다. 시험 하나를 고치는 티켓의 범위 밖이라 그 세션에서 반영하지 않았다), 일지 2026-12-30-1534-git-timeout-test-race.md, ADR 불필요

`git-timeout-test-race` 세션이 그 표에서 이 시험을 겨누는 변이를 찾으려다 파일이 없었고, 셀프 리뷰의 명세 축도 같은 것을 알렸다. `git log --all --oneline -- .scratch/harness/probes/push_behind_hook_mutations.toml`이 아무것도 내지 않았다(2026-12-30에 손으로 봤다). agent-os의 것을 가리키는 비슷한 일은 열린 `adr-rule-cites-agent-os-adr-number`(ADR 번호)와 만료한 `tools-md-agent-os-refs`(훅과 티켓 번호)가 있다.
