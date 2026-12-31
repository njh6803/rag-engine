# human-file-parse-exception-gaps: 사람이 폴더에 둔 파일을 읽는 코드가 JSON 오류만 잡고 재귀 한도 초과와 짝 없는 서로게이트를 빠뜨려, 읽는 쪽이 죽거나 응답이 500이 되는 것을 리뷰가 잡았다

**상태:** 만료 2026-12-31
**어디로:** `CODING_STANDARDS.md`(판단 기준 한 줄 후보. 사람이 폴더에 둘 수 있는 파일을 읽는 코드는 그 파일이 어떤 바이트여도 죽지 않고 "읽지 못함"으로 센다. 깊게 겹친 JSON의 `RecursionError`와 짝 없는 서로게이트 글이 그 예이고, 응답과 로그로 내는 값은 UTF-8로 쓸 수 있는지까지 본다. 다섯 번째 반복에서 retro가 더할 때)
**승인:** 자체 승인 2026-12-16, 3회차(더하는 것이라 다섯 번째에 반영한다. 앞의 둘은 이 대기열에 항목이 없어 저장소의 시험과 일지에서 세었다. 커밋 전에 리뷰가 잡았고 잃은 것이 없어 손상이 아니다), 일지 2026-12-16-1033-diag-bundle-12-diagnostic-bundle-routes.md, ADR 불필요

사건 셋이다. 첫째, backup-upgrade 05의 셀프 리뷰가 백업 폴더에 둔 사람의 파일이 너무 깊게 겹친 JSON이면 `RecursionError`로 죽는 것을 잡아 `tests/adapters/test_backup_folder_deep_json.py`를 더했다(그 파일 독스트링). 둘째, diag-bundle 12에서 `read_checks`가 같은 `RecursionError`를 빠뜨려 셀프 리뷰 두 축이 잡았다. 셋째, 같은 `read_checks`가 `\ud800` 같은 짝 없는 서로게이트를 글로 받아 목록 응답이 500이 되고 그 묶음을 화면에서 지울 수도 없게 되는 것을 PR 직전 `bug-perf-review`가 잡았다(`encode("utf-8")`로 시험해 읽지 못한 것으로 센다).

요청의 글 칸 쪽의 같은 뿌리는 `request-text-surrogate-500`이다.

검사로 옮기기 어렵다. `json.loads`가 사람이 둔 파일의 바이트를 받는지 기계가 알지 못해 모든 호출을 겨누면 거짓 양성이 많다. 그래서 판단 기준 후보로 둔다.
