# crlf-found-only-by-full-pytest: 작업 사본의 CRLF 줄 끝이 59분짜리 전체 pytest의 끝에서야 보였고, 같은 검사를 손으로 치면 몇 초에 끝난다

**상태:** 열림
**어디로:** `tools/hook_line_separators.py`(Write·Edit 뒤의 계기 훅이 그 파일의 CRLF를 알린다. 닫힌 `crlf-from-script-edits`의 "안 닿은 자리"가 편집 도구에서 같은 사건이 나면 훅 후보로 올리라고 적은 자리다). 훅이 막지 않고 알리기만 하는 계기 훅이라 `.claude/rules/tools.md`의 계기 훅·막는 훅 가름을 따른다
**승인:** 자체 승인 2026-12-09, `crlf-from-script-edits`의 12회차(더하는 것이라 다섯 번째에 반영한다. 이미 그 항목이 11회차이므로 chore 배치 조건이다), 일지 2026-12-09-0655-backup-upgrade-06-backup-create-command.md, 2026-12-09-1656-backup-upgrade-10-backup-schedule-api.md(13회차), ADR 불필요

`src/rag_engine/app/close_interrupted_backups.py`의 작업 사본이 326줄 모두 CRLF였다(인덱스는 LF이고 `git ls-files --eol`이 `i/lf w/crlf`로 보였다). 이 세션은 그 파일을 고쳤는데(공유 함수를 `app/backup_stems.py`로 옮겼다), 편집 도구가 만들었는지 다른 단계가 만들었는지는 가리지 못했다. 손으로 친 린트·서식·타입·경계 검사는 모두 초록이었고, 59분 17초 걸린 전체 pytest의 마지막 실패 하나(`tests/tools/test_check_line_separators.py::test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다`)가 알렸다. 같은 검사 `uv run python tools/check_line_separators.py`는 몇 초에 끝난다. `LF`로 바꾼 뒤 그 검사가 0으로 끝났다. 같은 세션에서 `.scratch/backup-upgrade/probes/backup_create_mutations.toml`도 Edit 도구로 고친 뒤 CRLF였고 `git add`의 `CRLF will be replaced by LF` 경고로 알았다. 이 파일은 Edit와 Write 도구로만 다뤘으므로 편집 도구가 원인일 수 있다(재지는 않았다). 손상은 없다(커밋은 git이 LF로 정규화한다).

13회차(backup-upgrade 10)의 원인은 Bash 스크립트였다. 티켓 파일 둘을 Bash의 `uv run python`에서 `Path.write_text`로 고쳐(Windows가 LF를 CRLF로 바꿨다) 두 파일이 CRLF가 됐고, 변이 표를 같은 길로 고쳐 셋째도 그랬다. 이 세션에서 24분 25초 걸린 전체 `run_checks`의 끝에서야 같은 시험이 알렸다. 같은 검사 `uv run python tools/check_line_separators.py`를 손으로 치면 몇 초다. 편집 도구가 아니라 Bash 스크립트가 만든 사건이라 Write·Edit 뒤의 훅만으로는 닿지 않는다. 반영할 때 Bash 뒤의 계기나 pre-commit의 앞 단계 같은 다른 자리도 함께 본다. 손상은 없다(바이트로 LF로 되돌렸다).
