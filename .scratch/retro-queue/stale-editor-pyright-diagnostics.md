# stale-editor-pyright-diagnostics: 편집 직후 붙는 편집기의 pyright 진단이 낡아 "Unknown" 오류를 수십 줄 내고, 세션이 그 진단을 읽고 따지느라 시간을 쓴다

**상태:** 열림
**어디로:** `CLAUDE.md`의 환경 함정(한 줄. 편집기가 붙이는 `new-diagnostics`의 pyright 오류, 특히 `Type of "<이름>" is unknown`은 새로 만든 모듈을 아직 읽지 못한 낡은 진단일 수 있고 판정은 `uv run pyright`가 한다. 지침 문장은 더하는 것이라 다섯 번째에 반영한다)
**승인:** 자체 승인 2026-12-16, 3회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-16-0556-diag-bundle-05-diag-create-and-database-check.md, 2026-12-16-0900-diag-bundle-06-migration-check-and-database-read-limit.md(2회차. 새 모듈 `diag_database_read.py`를 쓰는 파일들을 고칠 때마다 편집기가 `could not be resolved`와 `is not defined` 오류를 붙였다. 편집 도중의 낡은 진단이었고 `uv run pyright`는 0 errors였다), 2026-12-16-1033-diag-bundle-12-diagnostic-bundle-routes.md(3회차. 한 파일을 고칠 때마다, 그리고 `origin/dev`를 합친 뒤에 편집기가 `reportUnknown*` 수십 줄과 `Attribute "MIGRATION" is unknown`, `is not defined`를 붙였다. 합치기로 들어온 모듈과 새로 쓴 `import`를 아직 읽지 못한 낡은 진단이었고 `uv run pyright`는 매번 0 errors였다)

diag-bundle 05 구현 세션에서 새 모듈(`diag_checks.py`, `create_diag_bundle.py`)을 만든 뒤 그 모듈을 쓰는 파일을 고칠 때마다 편집기의 진단이 `reportUnknownVariableType`·`reportUnknownMemberType` 오류를 열 개씩 붙였다. 실제 `uv run pyright`는 0 errors였다. 진단은 막지도 알리지도 못하는 소음이라 검사로 옮길 수 없고, 읽는 쪽이 판정자를 알면 줄어든다. 잃은 것은 없고 읽는 시간만 들었다.
