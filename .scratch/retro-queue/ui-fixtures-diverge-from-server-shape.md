# ui-fixtures-diverge-from-server-shape: 화면 시험과 견본이 서버가 그 상태에서 실제로 내는 모양과 거꾸로여서, 시험이 거짓 모양을 굳혔다

**상태:** 만료 2026-12-25
**어디로:** `CODING_STANDARDS.md`(다섯 번째 반복에서 retro가 더할 때. 줄 후보: "화면 시험과 견본이 쓰는 상태 값은 서버가 그 상태에서 실제로 내는 모양을 서버 시험이나 코드에서 확인해 쓴다")
**승인:** 자체 승인 2026-12-02, 3회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-02-1230-admin-source-list-and-sync-screen.md, 2026-12-02-2008-admin-document-chunks-and-parsed-content.md(2회차), 2026-12-10-1525-backup-upgrade-13-backup-screen-list-and-restore-guide.md(3회차), ADR 불필요

admin 19 세션에서 원천의 지우는 중과 복구하는 중을 그리는 시험과 견본(`SourcePage.test`, `SourcesPage.test`, `format/sources.test`, `SourceDetail`·`SourcesView` 견본)을 지우기 요청에서 `deleted_at`이 비어 있고 복구 요청에서 채워져 있는 모양으로 지었다. 서버는 반대다(`delete_source.py`가 요청 자리에서 지운 표시를 붙이고 `restore_source.py`가 걷는다). 시험이 모두 초록이라 어긋남이 보이지 않았고, 셀프 리뷰 명세 축이 서버 코드를 읽고서야 짚었다. 그 모양 위에서 지우는 중에도 "지금 동기화"가 누를 수 있게 보이는 화면과 단언까지 굳어 있었다. 잃은 것은 시간이고 데이터는 아니다. 화면 값을 지을 때 서버의 실제 모양을 한 번 대 보라는 지침 말고는 검사로 옮길 길을 찾지 못했다(서버 시험이 같은 모양을 단언하게 한 것이 이번의 고침이다).
