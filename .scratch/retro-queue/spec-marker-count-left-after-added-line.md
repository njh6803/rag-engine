# spec-marker-count-left-after-added-line: 티켓을 지으며 명세에 `[정함]` 하나를 더하고 서두에 적힌 표시 수를 고치지 않아 셀프 리뷰가 잡았다

**상태:** 열림
**어디로:** `tools/check_spec_markers.py`(새 검사. 명세 서두에 적힌 표시 수와 본문의 표시 수를 대 보고 다르면 막는다) + pre-commit
**승인:** 자체 승인 2026-12-29, spec-marker-count-check의 3회차(만료한 그 항목이 2회차다. 더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-29-2010-26-uncompressed-qdrant-answers.md, ADR 불필요

같은 날 다른 명세를 임시 스크립트로 세니 서두에 적힌 `[정함]`의 수가 본문과 다른 것이 셋 더 있었다(admin 219와 220, db-source 293과 295, group-kb 202와 203. 손으로 봤다). 검사를 지을 때 함께 고친다.
