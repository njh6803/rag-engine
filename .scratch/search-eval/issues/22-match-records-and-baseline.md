# 22: 기록과 기준 맞추기

**What to build:** 출시 전 전체 게이트(`eval-full`)가 "리랭크 기록에 없는 쌍"으로 빨갛다(실행 https://github.com/njh6803/rag-engine/actions/runs/53173715042, 2027-01-02. `feature/09-check-on-air-gapped-aws-server`의 `81893d82`를 수동으로 띄운 것이고 그때의 dev와는 티켓 파일만 다르다). 리랭크 기록(`evals/public-docs/records/rerank.jsonl`, `records.json`)과 전체 기준 보고서(`evals/public-docs/baseline-full.json`)를 지금 dev에 맞춰 출시 PR(dev→main)을 열 수 있게 한다. 절차는 `.claude/skills/next-session/merge.md`의 "기록과 기준 맞추기"다. 앞 티켓은 `.scratch/search-eval/issues/21-match-records-and-baseline.md`다.

**Blocked by:** 없음

**Status:** in-progress

- [x] GPU TEI(임베딩과 리랭커)를 `.scratch/search-eval/probes/tei-gpu/`의 방법으로 띄우고 `index --records write --tei-device gpu`로 조각 임베딩 기록을 먼저 맞춘 뒤, `run --through rerank --records write --tei-device gpu`로 `rerank.jsonl`, 질의 임베딩 기록, `records.json`을 다시 만들어 바뀐 것을 커밋한다.
- [x] 새 DB의 `read` 색인에 임베딩 호출이 없고 리랭커 없이 전체 실행이 끝나는 것을 확인한다.
- [ ] 브랜치에서 `ci.yml`을 수동으로 띄워 산출물 `eval-full-report-<시도>`의 `report.json`을 받는다. 기록 해시가 바뀌었으면 이 실행의 `eval-full`은 `compare`에서 빨간 것이 정상이다.
- [ ] 옛 `baseline-full.json`과 새 `report.json`의 숫자 표를 사용자에게 보이고 승인을 받는다(`eval-fast`가 빨갰으면 빠른 기준도 함께). 승인한 `report.json`을 고치지 않고 `baseline-full.json`으로 복사하며, 승인 글을 아래 `## Comments`에 그대로 적는다.
- [ ] 새 기준으로 `compare --gate full`이 통과한다.
- [ ] 검사 넷이 초록이다.

## Comments

- 2027-01-02 1단계 판정은 "기록이 낡음"이다. 실행 53173715042의 `eval-full`은 `run --through rerank --records read` 스텝이 "리랭크 기록에 없는 쌍이 있고 리랭커의 끝점(RAG_EVAL_RERANKER_URL)이 없어 멈췄다"로 끝났다(`gh run view --log-failed`를 손으로 읽었다). 기록을 마지막으로 맞춘 `bd1ecd5c`(search-eval 21) 뒤에 평가의 후보 찾기가 PostgreSQL에서 Qdrant로 바뀌었고(qdrant-search 18, `0c3517a4`), 그 티켓은 전체 기준과 리랭크 기록을 출시 PR 앞에서 맞추도록 남겼다(티켓 파일을 읽었다). 후보가 달라진 것이 가장 그럴듯한 원인이지만 다른 커밋과 따로 가르지는 않았다.
- 2027-01-02 첫 쓰기 실행(03:00 시작)은 18분 만에 "검색에 쓰는 Qdrant에 닿지 못해 검색하지 못했다"로 끝났고 기록은 하나도 남지 않았다(실행 로그와 `git status`를 손으로 봤다). 어댑터가 httpx의 예외를 남기지 않아(`src/rag_engine/adapters/qdrant.py`의 `_send`) 그 실행의 예외는 알 수 없다. 리랭커를 기다리던 Qdrant 요청 간격이 5초 안팎이었던 것으로 보아(Qdrant 컨테이너 로그의 시각을 손으로 봤다) 닫힌 연결을 다시 쓴 것으로 본다.
- 2027-01-02 같은 조건을 프로브로 따로 밟았다. 60회차 실행에서 `keepalive_expiry` 5초(httpx 0.28.1의 기본값)는 `GET /collections` 1,260번 중 2번이 `RemoteProtocolError`로 실패했고(간격 4.990~4.992초), 2초는 0번이었다(`.scratch/qdrant-search/probes/idle-connection-reuse/`의 `expiry_5s_out.txt`, `expiry_2s_out.txt`). Qdrant가 쉬는 연결을 5초 안팎에 닫는 것으로 본다(설정은 확인하지 않았다). 제품의 검색도 같은 클라이언트를 쓰고 `limits`를 적지 않는다(`src/rag_engine/adapters/qdrant.py`의 `__init__`). 제품을 고치는 일은 이 티켓에 섞지 않고 일지 `2027-01-02-0419-match-records-and-baseline.md`의 "다음"에 적는다.
- 2027-01-02 기록을 만든 실행은 저장소의 파일을 바꾸지 않고, 커밋하지 않은 스크립트에서 `httpx.AsyncClient.__init__`의 `limits` 기본값을 `keepalive_expiry=2.0`(나머지는 httpx의 기본값)으로 바꾼 뒤 `runpy`로 `tools/search_eval.py`를 불렀다. 연결을 다시 쓰는 시간만 달라 후보와 점수에는 닿지 않는다고 본다. 제품을 고치기 전의 다음 맞추기도 같은 실패를 만날 수 있다.
- 2027-01-02 개발 PC의 GPU(GTX 1660 Ti)로 기록을 다시 만들었다. 조각 임베딩 기록은 `index --records write`의 임베딩 호출이 0번이고 파일이 바뀌지 않았다. `run --through rerank --records write`는 45분쯤 걸렸고, `rerank.jsonl`은 15,476쌍에서 15,459쌍이 됐다(새 쌍 4,225, 빠진 쌍 4,242, 남은 11,234쌍의 점수는 옛 값 그대로다. 커밋하지 않은 스크립트로 견준 것을 손으로 봤다). `records.json`은 리랭크 쌍의 수만 바뀌었고 질의 임베딩 기록은 바뀌지 않았다.
- 2027-01-02 DB를 지우고 다시 만들어 `--records read`로 색인하고 리랭커 끝점 없이 전체 실행을 돌리니 둘 다 임베딩 호출(`/v1/embeddings`)이 0번이었고 종료 코드가 0이었다. 쓰기 실행의 보고서와 다른 칸은 실행 시각과 `records`의 읽은 수, 새로 계산한 수뿐이었다(커밋하지 않은 산출물을 손으로 견줬다).
