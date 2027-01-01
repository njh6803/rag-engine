# search-eval 티켓 22: 기록과 기준 맞추기 · 2027-01-02

## 한 일

- 출시 전 전체 게이트(실행 53173715042)가 "리랭크 기록에 없는 쌍"으로 빨간 것을 맞추기 시작했다. 개발 PC의 GPU로 리랭크 기록을 다시 만들었다. 수치는 티켓 `## Comments`에 있다.
- 첫 쓰기 실행이 Qdrant에 닿지 못해 끝났다. 쉬었던 keep-alive 연결을 다시 쓴 것으로 보고 프로브(`.scratch/qdrant-search/probes/idle-connection-reuse/`)로 같은 조건을 밟았다.
- 제품 결함 후보를 세션 카드로 올리려다 저장소의 훅이 막아(ADR 0037), 아래 "다음"에 적는다.

## 셀프 리뷰

범위는 base `dd48a63e`, 추적 파일 3개, 커밋 0개, 미추적 4개(프로브 셋과 티켓)였다.

- 표준 축: 문서화된 위반 넷, 판단 항목 둘.
  - 고침: 티켓이 첫 실행의 실패 원인을 잰 사실처럼 적은 것. "본다"로 낮추고 프로브가 보인 조건(간격, 요청, 버전)을 붙였다.
  - 고침: 프로브 README의 "같은 연결로 보낸"을 "다시 보낸"으로 바꿨다.
  - 고침: "제품의 검색도 같은 클라이언트를 쓴다"에 근거 파일을 붙였다.
  - 고침: 프로브의 `probe()`가 출력 인자를 바꾸며 값도 돌려주던 것. 고친 스크립트로 두 조건을 다시 돌렸다.
  - 고침: 커밋하지 않은 실행 스크립트가 무엇을 바꿨는지 티켓에 적었다.
  - 고침: 후속 일이 잊히지 않게 아래 "다음"에 적었다.
- 명세 축: 커밋을 막을 결함 없음, 지적 셋과 작은 것 하나.
  - 고침: 체크박스 1·2의 결과를 티켓에 적었다.
  - 고침: 첫 실행의 추정(표준 축과 같은 지적).
  - 고침: 2초 조건은 새 연결을 맺는다고 README에 적었다.
  - 고침: 실패한 CI 실행이 `feature/09-check-on-air-gapped-aws-server`의 수동 실행이라고 티켓에 적었다.
- 남긴 것: 없음.

## 회고

후보 아홉 개였다. 승인 3, 기각 6, 넘김 0이다.

- 승인(회차로 센다): 첫 실행의 실패 원인을 남은 출력 없이 사실로 티켓에 적어 셀프 리뷰 두 축이 잡았다. `measured-claim-conditions-after-guideline`의 63회차다.
- 승인(대기열, 더하는 것 1회차): 평가의 기록 쓰기 실행이 실패하면 계산한 점수를 모두 잃고 진행 표시가 없다. 새 항목 `eval-write-run-loses-all-on-failure`다.
- 승인(회차로 센다): 평가 DB의 55433이 Windows 예약 범위에 들었다. `test-db-port-excluded-by-windows`의 22회차다.
- 기각(이미 있는 훅이 그 자리에서 알리거나 막음) 여섯: 워크트리 밖으로 `cd`, 게이트 명령의 파이프, `rev:path`의 MSYS 변환, 프로브 출력의 CRLF, 독스트링 줄 길이, 스스로 낸 세션 카드.
- 일지에만: 제품 버그(Qdrant 연결 재사용)는 일지 "다음"에만 두지 않고 티켓 `.scratch/qdrant-search/issues/28-retry-after-idle-connection-closed.md`를 썼다(`product-bug-left-in-journal-next`의 처방을 따른 것이라 회차를 더하지 않는다).

## 다음

1. **qdrant-search 티켓 28을 한다(새 출시 후보 앞에서).** `.scratch/qdrant-search/issues/28-retry-after-idle-connection-closed.md`.
2. release-0-1 티켓 09를 `feature/09-check-on-air-gapped-aws-server`에서 잇는다. `origin/dev`를 합치고 전체 게이트를 다시 본 뒤 초록이면 출시 PR을 연다.
