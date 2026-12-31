# precommit-oom-under-sibling-sessions: 형제 세션들이 함께 돌 때 pre-commit의 검사가 메모리 부족으로 죽어 시험은 한 건도 실패하지 않았는데 커밋이 막히고 70분이 갔다

**상태:** 만료 2026-12-31
**어디로:** `tools/run_checks.py`(검사를 띄우기 전에 남은 메모리와 돌고 있는 다른 pytest·node 프로세스의 수를 읽어, 모자라면 이어질 실패가 기계의 부하 탓일 수 있다는 한 줄을 먼저 찍는다. 막지 않는다. 만료한 `concurrent-checks-exhaust-memory`가 같은 처방을 냈다. 세션 사이에 잠금을 둘지는 반영하는 chore가 그 독스트링이 잠금을 두지 않은 까닭을 읽고 정한다)
**승인:** 자체 승인 2026-12-16, concurrent-checks-exhaust-memory의 4회차(만료한 그 항목의 회차 3에 하나를 더했다. 더하는 것이라 다섯 번째에 반영한다. 커밋이 만들어지지 않았을 뿐 잃은 작업이 없어 손상이 아니다), 일지 2026-12-16-1033-diag-bundle-12-diagnostic-bundle-routes.md, ADR 불필요

`origin/dev`를 합친 병합 커밋의 둘째 시도에서 pre-commit의 검사 셋이 시험 실패가 아니라 환경 때문에 빨갰다. `pyright-linux`는 Node가 `Zone Allocation failed - process out of memory`로 죽었고(22.5초), `run-hooks`는 훅 시험 하나가 윈도 종료 코드 3221225773(가상 메모리 한도 오류 `0xC000012D`)으로 끝났으며(211.9초), `pytest`는 `Windows fatal exception: access violation` 뒤 97%까지 점만 찍다 4200초 한도를 넘겨 러너가 프로세스 트리를 끝냈다(실패한 시험은 없었다). 같은 시각 이 PC는 물리 메모리 여유가 5.7/31.9GB였고 `node.exe` 77개와 다른 워크트리 네 곳의 pytest가 돌고 있었다(손으로 센 값이다). 첫 시도는 26분 12초, 둘째는 70분, 셋째는 같은 변경으로 통과해 커밋이 만들어졌다.

`server-test-readtimeout-under-load`가 세는 것은 시험이 읽기 제한을 넘는 쪽이다. 이 항목은 프로세스가 메모리가 모자라 죽는 쪽만 센다. 다시 돌리면 지나가지만 기다리는 시간이 길다는 점이 다르다.
