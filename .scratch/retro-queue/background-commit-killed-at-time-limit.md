# background-commit-killed-at-time-limit: 백그라운드로 띄운 커밋이 30분 제한에 걸려, 전체 pytest가 끝나기 전에 중단됐다

**상태:** 열림
**어디로:** `.claude/skills/implement/SKILL.md`(커밋과 러너를 백그라운드로 돌리라는 문장에 시간 제한을 늘려 띄운다는 값)
**승인:** 자체 승인 2026-12-31, 1회차(고침이라 사건 하나로 반영한다. 화면 고침 티켓의 범위 밖이고 `.claude/`를 고치면 전체 검사를 한 번 더 돌아 이 세션에서 반영하지 않았다), 일지 2026-12-31-0846-group-19-group-filter-lost-on-link.md, ADR 불필요

`implement`는 커밋이 10분을 넘길 수 있으니 백그라운드로 돌리라고 적는데, 백그라운드의 제한(30분을 주었다)은 말하지 않는다. 논리 CPU 4개인 클라우드 컨테이너에서 첫 커밋이 그 제한에 끊겼고, 제한을 2시간으로 늘려 다시 한 커밋은 약 33분, 병합 커밋은 약 35분 걸렸다(손으로 봤다). CI의 `python` 잡이 늘어나는 것은 `python-job-test-time-keeps-growing`, 문서와 프로브 PR이 전체 pytest를 도는 것은 `probe-script-commit-full-pytest`가 든다.
