# mutate-marker-where-line-fragment: 변이 표의 표지로 pytest 단언 풀이 줄의 가운데 토막을 골라도 표지의 품질 검사를 지나, 셀프 리뷰가 잡았다

**상태:** 열림
**어디로:** `tools/mutate.py`(표지의 품질. 단언 풀이 줄의 가운데 토막도 거르게 한다. 변이를 돌린 실패 출력에서 표지가 단언 풀이 줄에만 나오면 알리는 길이 있다)
**승인:** 자체 승인 2026-12-23, `mutate-check-new-table-marker-quality`의 19회차(이미 있는 지침을 어긴 사건이라 회차를 센다. 닫힌 항목의 검사는 표지의 줄 머리가 풀이 줄이거나 호출 한 토막일 때만 알린다), 일지 2026-12-23-0055-rewrap-write-failure-test-as-root.md, 2026-12-30-0302-17-documents-waiting-for-qdrant.md(20회차), ADR 불필요

rewrap-write-failure-test-as-root 세션은 변이 하나의 표지를 `other.py').read_bytes`로 골랐다. pytest가 `assert other.read_bytes() != data`를 풀어 쓴 `where` 줄의 가운데 토막이다. `tools/mutate.py --check`의 표지 점검(메아리, 품질)은 지났고, 셀프 리뷰 두 축이 그 도구 독스트링의 표지의 품질 절(단언에 싣는 메시지나 원인 문구로 고른다)을 들어 Nit으로 냈다. 단언에 메시지를 싣고 그 문구를 표지로 바꿨다. 잃은 것은 고치는 몇 분이다.
