# 22: 기록과 기준 맞추기

**What to build:** 출시 전 전체 게이트(`eval-full`)가 "리랭크 기록에 없는 쌍"으로 빨갛다(실행 https://github.com/njh6803/rag-engine/actions/runs/53173715042, 2027-01-02. `feature/09-check-on-air-gapped-aws-server`의 `81893d82`를 수동으로 띄운 것이고 그때의 dev와는 티켓 파일만 다르다). 리랭크 기록(`evals/public-docs/records/rerank.jsonl`, `records.json`)과 전체 기준 보고서(`evals/public-docs/baseline-full.json`)를 지금 dev에 맞춰 출시 PR(dev→main)을 열 수 있게 한다. 절차는 `.claude/skills/next-session/merge.md`의 "기록과 기준 맞추기"다. 앞 티켓은 `.scratch/search-eval/issues/21-match-records-and-baseline.md`다.

**Blocked by:** 없음

**Status:** done

- [x] GPU TEI(임베딩과 리랭커)를 `.scratch/search-eval/probes/tei-gpu/`의 방법으로 띄우고 `index --records write --tei-device gpu`로 조각 임베딩 기록을 먼저 맞춘 뒤, `run --through rerank --records write --tei-device gpu`로 `rerank.jsonl`, 질의 임베딩 기록, `records.json`을 다시 만들어 바뀐 것을 커밋한다.
- [x] 새 DB의 `read` 색인에 임베딩 호출이 없고 리랭커 없이 전체 실행이 끝나는 것을 확인한다.
- [x] 브랜치에서 `ci.yml`을 수동으로 띄워 산출물 `eval-full-report-<시도>`의 `report.json`을 받는다. 기록 해시가 바뀌었으면 이 실행의 `eval-full`은 `compare`에서 빨간 것이 정상이다.
- [x] 옛 `baseline-full.json`과 새 `report.json`의 숫자 표를 사용자에게 보이고 승인을 받는다(`eval-fast`가 빨갰으면 빠른 기준도 함께). 승인한 `report.json`을 고치지 않고 `baseline-full.json`으로 복사하며, 승인 글을 아래 `## Comments`에 그대로 적는다.
- [x] 새 기준으로 `compare --gate full`이 통과한다.
- [x] 검사 넷이 초록이다.

## Comments

- 2027-01-02 1단계 판정은 "기록이 낡음"이다. 실행 53173715042의 `eval-full`은 `run --through rerank --records read` 스텝이 "리랭크 기록에 없는 쌍이 있고 리랭커의 끝점(RAG_EVAL_RERANKER_URL)이 없어 멈췄다"로 끝났다(`gh run view --log-failed`를 손으로 읽었다). 기록을 마지막으로 맞춘 `bd1ecd5c`(search-eval 21) 뒤에 평가의 후보 찾기가 PostgreSQL에서 Qdrant로 바뀌었고(qdrant-search 18, `0c3517a4`), 그 티켓은 전체 기준과 리랭크 기록을 출시 PR 앞에서 맞추도록 남겼다(티켓 파일을 읽었다). 후보가 달라진 것이 가장 그럴듯한 원인이지만 다른 커밋과 따로 가르지는 않았다.
- 2027-01-02 첫 쓰기 실행(03:00 시작)은 18분 만에 "검색에 쓰는 Qdrant에 닿지 못해 검색하지 못했다"로 끝났고 기록은 하나도 남지 않았다(실행 로그와 `git status`를 손으로 봤다). 어댑터가 httpx의 예외를 남기지 않아(`src/rag_engine/adapters/qdrant.py`의 `_send`) 그 실행의 예외는 알 수 없다. 리랭커를 기다리던 Qdrant 요청 간격이 5초 안팎이었던 것으로 보아(Qdrant 컨테이너 로그의 시각을 손으로 봤다) 닫힌 연결을 다시 쓴 것으로 본다.
- 2027-01-02 같은 조건을 프로브로 따로 밟았다. 60회차 실행에서 `keepalive_expiry` 5초(httpx 0.28.1의 기본값)는 `GET /collections` 1,260번 중 2번이 `RemoteProtocolError`로 실패했고(간격 4.990~4.992초), 2초는 0번이었다(`.scratch/qdrant-search/probes/idle-connection-reuse/`의 `expiry_5s_out.txt`, `expiry_2s_out.txt`). Qdrant가 쉬는 연결을 5초 안팎에 닫는 것으로 본다(설정은 확인하지 않았다). 제품의 검색도 같은 클라이언트를 쓰고 `limits`를 적지 않는다(`src/rag_engine/adapters/qdrant.py`의 `__init__`). 제품을 고치는 일은 이 티켓에 섞지 않고 일지 `2027-01-02-0419-match-records-and-baseline.md`의 "다음"에 적는다.
- 2027-01-02 기록을 만든 실행은 저장소의 파일을 바꾸지 않고, 커밋하지 않은 스크립트에서 `httpx.AsyncClient.__init__`의 `limits` 기본값을 `keepalive_expiry=2.0`(나머지는 httpx의 기본값)으로 바꾼 뒤 `runpy`로 `tools/search_eval.py`를 불렀다. 연결을 다시 쓰는 시간만 달라 후보와 점수에는 닿지 않는다고 본다. 제품을 고치기 전의 다음 맞추기도 같은 실패를 만날 수 있다.
- 2027-01-02 개발 PC의 GPU(GTX 1660 Ti)로 기록을 다시 만들었다. 조각 임베딩 기록은 `index --records write`의 임베딩 호출이 0번이고 파일이 바뀌지 않았다. `run --through rerank --records write`는 45분쯤 걸렸고, `rerank.jsonl`은 15,476쌍에서 15,459쌍이 됐다(새 쌍 4,225, 빠진 쌍 4,242, 남은 11,234쌍의 점수는 옛 값 그대로다. 커밋하지 않은 스크립트로 견준 것을 손으로 봤다). `records.json`은 리랭크 쌍의 수만 바뀌었고 질의 임베딩 기록은 바뀌지 않았다.
- 2027-01-02 DB를 지우고 다시 만들어 `--records read`로 색인하고 리랭커 끝점 없이 전체 실행을 돌리니 둘 다 임베딩 호출(`/v1/embeddings`)이 0번이었고 종료 코드가 0이었다. 쓰기 실행의 보고서와 다른 칸은 실행 시각과 `records`의 읽은 수, 새로 계산한 수뿐이었다(커밋하지 않은 산출물을 손으로 견줬다).
- 2027-01-02 브랜치의 수동 실행 https://github.com/njh6803/rag-engine/actions/runs/53194731924 (커밋 `da3627fb`)에서 `eval-full`만 `compare`의 "기록 파일 records/rerank.jsonl의 해시가 다르다"로 빨갰고(그 탓에 `verify`도 빨갰다) `eval-fast`를 포함한 나머지 잡은 초록이었다. 빠른 기준은 바꾸지 않았다. 산출물 `eval-full-report-1`의 `report.json`과 옛 `baseline-full.json`(실행 2026-12-30(한국 시간), 커밋 `756db7bb`)의 숫자를 아래처럼 사용자에게 보였다(커밋하지 않은 스크립트로 견준 것을 손으로 옮겼다).

  | 게이트가 보는 줄(`rerank` 단계) | 상위 5 적중률 | MRR |
  |---|---|---|
  | 사람이 쓴 질문 155개 | 95.48% → 95.48% | 0.8604 → 0.8588 |
  | 키워드형 질문 155개 | 96.13% → 96.13% | 0.8629 → 0.8629 |

  | 게이트가 보지 않는 단계의 상위 5 적중률 | 사람이 쓴 질문 | 키워드형 질문 |
  |---|---|---|
  | 벡터 검색(`vector`) | 89.68% → 89.68% | 82.58% → 82.58% |
  | 키워드 검색(`keyword`) | 49.68% → 81.94% | 58.71% → 89.03% |
  | 둘을 합친 뒤(`fused`) | 83.23% → 91.61% | 80.65% → 92.26% |

  그 밖에 사람이 쓴 `no_context` 표지 질문(32개)의 `rerank` MRR이 0.7590 → 0.7512였고, 상위 3 적중률은 사람이 쓴 질문 전체와 `no_context`에서 한 개씩 빠졌다. 필터를 건 질문 20개의 상위 5 적중률(100%)과 MRR(0.95), 놓친 질문 4개의 목록은 같았고, LLM 판정이 없는 조합의 비율은 42.5%에서 44.8%가 됐다.
- 2027-01-02 사용자 승인. 물은 글과 답을 그대로 옮긴다.

  > 새 report.json을 전체 평가의 기준(baseline-full.json)으로 바꿀까요?

  > 응

- 2027-01-02 승인한 `report.json`을 `evals/public-docs/baseline-full.json`으로 복사했다(`cmp`로 같음을 확인했다). 새 기준과 `compare --gate full`로 견주니, 복사한 산출물과 견줘도(자기 자신과의 비교라 숫자는 당연히 같다), 개발 PC에서 `--records read`로 따로 돌린 보고서와 견줘도 `통과: 게이트 full에서 baseline-full.json보다 하락폭을 넘어 떨어진 숫자가 없다`였다.
- 2027-01-02 승인 뒤 셀프 리뷰가 찾은 것: 보인 표에 없던 작은 하락이 더 있다. 모두 게이트가 보지 않는 칸이다(커밋하지 않은 스크립트로 두 JSON을 견줬다). `rerank` 사람 질문의 nDCG@10 0.8754 → 0.8739와 상위 10의 기대 문서 비율(`expected_document_ratio_at_10`) 0.7006 → 0.6974, 필터 질문의 같은 비율 0.735 → 0.725다. 표지별로는 `multi_document`의 nDCG@10이 0.8593 → 0.8578이고 `no_context`의 nDCG@10이 0.8043 → 0.7981이다. 사용자에게는 승인 뒤의 보고에서 알렸다.
