# background-wait-without-deadline: 커밋 차례를 기다리는 백그라운드 대기를 마감 없이 걸어, 조건이 여덟 시간 넘게 맞지 않는 동안 사용자에게 아무것도 알리지 않았다

**상태:** 열림
**어디로:** `.claude/skills/implement/SKILL.md`의 커밋하는 자리에 한 줄(밖의 조건을 기다리는 백그라운드 명령에는 마감을 두고, 걸 때와 마감에 닿을 때 무엇을 기다리는지 사용자에게 알린다)
**승인:** 자체 승인 2027-01-01, 1회차(더하는 것이라 다섯 번째에 반영한다. 시간만 잃어 손상이 아니다), 일지 2027-01-01-0058-release-0-1-07-backup-test-compares-every-table.md, ADR 불필요

기다린 조건은 "다른 pytest·vitest가 3분 동안 없음"이었다. 같은 일을 다른 길로 고치는 항목은 `full-checks-overlap-hits-time-limit`이다(검사 러너가 스스로 기다리면 세션이 대기를 손으로 걸 일이 줄어든다).
