# form-error-not-announced-to-screen-reader: 제출을 막는 오류 글이 화면에만 보이고 화면 읽기 프로그램에는 알려지지 않았다

**상태:** 열림
**어디로:** `CODING_STANDARDS.md`(다섯 번째 반복에서 retro가 더할 때)
**승인:** 자체 승인 2026-12-29, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-29-1847-eval-08-csv-screens.md, ADR 불필요

eval-screen 08의 올리는 창에서 파일을 고르지 않고 올리기를 누른 때의 글에 `role="alert"`가 없었고 PR 봇 CodeRabbit이 잡았다. 초점은 단추에 남고 오류는 Tab으로 가지 못하는 파일 입력에만 이어져 있었다.
