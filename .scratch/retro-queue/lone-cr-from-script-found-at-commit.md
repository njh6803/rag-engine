# lone-cr-from-script-found-at-commit: 프로브 스크립트가 쓴 출력 파일의 홀로 선 CR이 28분짜리 pre-commit pytest의 끝에서야 보였고, 같은 검사를 손으로 치면 몇 초에 끝난다

**상태:** 열림
**어디로:** `tools/hook_line_separators.py`(Bash·PowerShell 뒤의 갈래가 CRLF만이 아니라 검사 `tools/check_line_separators.py`가 막는 문자도 바뀐 파일과 새 파일에서 알리게 한다. 지금 그 갈래는 CRLF만 보고, 홀로 선 CR 같은 날것 줄 구분 문자는 Write·Edit 뒤의 갈래만 본다고 그 훅의 독스트링 못 보는 것이 적는다)
**승인:** 자체 승인 2026-12-14, `crlf-found-only-by-full-pytest`의 16회차(더하는 것이고 다섯 번째를 넘어 chore 배치 조건이다), 일지 2026-12-14-1135-diag-bundle-spec.md, ADR 불필요

diag-bundle 명세 세션이다. 프로브 스크립트(`.scratch/diag-bundle/probes/other-service-logs/run.py`)를 Bash로 돌려 출력 파일 `run_out.txt`를 받았다. 프록시(nginx)가 낸 오류 페이지 본문은 줄을 CRLF로 나누는데 스크립트가 LF만 공백으로 바꿔 찍어, 출력의 세 줄에 홀로 선 CR이 일곱 개씩 남았다. 닫힌 `crlf-found-only-by-full-pytest`가 더한 Bash 뒤의 계기는 CRLF만 보아 이 파일을 알리지 않았다. 커밋 전에 손으로 친 전체 pytest(71분)는 추적하는 파일만 보는 시험이라 아직 스테이징하지 않은 이 파일을 보지 못했고, 첫 커밋 시도의 pre-commit이 28분 29초 걸린 pytest의 끝에서 줄 구분 문자 시험 하나로 알렸다. 같은 검사를 그 파일에 손으로 치면 몇 초다. 손상은 없다(CR 21개만 지웠고 줄 수는 그대로다).
