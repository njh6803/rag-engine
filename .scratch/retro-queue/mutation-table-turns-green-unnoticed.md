# mutation-table-turns-green-unnoticed: 코드가 바뀌어 변이를 넣어도 시험이 빨개지지 않게 된 변이 표를 커밋의 검사가 알아차리지 못한다

**상태:** 열림
**어디로:** `tools/run_checks.py`(바뀐 소스를 가리키는 변이 표는 원문 대조에 그치지 않고 실제로 돌릴지 chore가 본다. 도는 시간이 커밋에 더해지므로 값을 먼저 잰다)
**승인:** 자체 승인 2026-12-29, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-29-1902-eval-11-store-and-erase-result-texts.md, ADR 불필요, 2026-12-30, 일지 2026-12-30-0231-16-eval-tool-fills-qdrant.md(2회차), 2026-12-31-0842-14-switch-waits-for-copy.md(3회차), 2026-12-31, 일지 2026-12-31-1055-eval-16-pair-and-comparison-screens.md(4회차)
