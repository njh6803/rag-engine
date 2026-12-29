# 21: 기록과 기준 맞추기

**What to build:** 출시 전 전체 게이트(`eval-full`)가 "리랭크 기록에 없는 쌍"으로 빨갛다(실행 https://github.com/njh6803/rag-engine/actions/runs/52529237399, 2026-12-29). 리랭크 기록(`evals/public-docs/records/rerank.jsonl`, `records.json`)과 전체 기준 보고서(`evals/public-docs/baseline-full.json`), 그리고 함께 낡아 있던 조각 임베딩 기록(`chunk-embeddings.*`)과 빠른 기준 보고서(`baseline-fast.json`)를 지금 dev에 맞춰 출시 PR(dev→main)을 열 수 있게 한다. 절차는 `.claude/skills/next-session/merge.md`의 "기록과 기준 맞추기"다. 앞 티켓은 `.scratch/search-eval/issues/14-gpu-rerank-records.md`(기록을 처음 만듦)와 `15-full-gate-ci.md`(전체 게이트와 맞추기 절차)다.

**Blocked by:** 없음

**Status:** done

- [x] GPU TEI(임베딩과 리랭커)를 `.scratch/search-eval/probes/tei-gpu/`의 방법으로 띄우고 `run --through rerank --records write --tei-device gpu`로 `rerank.jsonl`과 `records.json`을 다시 만들어 커밋한다.
- [x] `chunk-embeddings` 기록을 `index --records write --tei-device gpu`로 다시 만들고, 새 DB의 `read` 색인에 임베딩 호출이 없고 리랭커 없이 전체 실행이 끝나는 것을 확인한다.
- [x] 빠른 게이트의 옛 `baseline-fast.json`과 새 보고서의 숫자 표를 사용자에게 보이고 승인을 받아 바꾼다. `compare --gate fast`가 통과한다.
- [x] 브랜치에서 `ci.yml`을 수동으로 띄워 산출물 `eval-full-report-<시도>`의 `report.json`을 받는다. 이 실행의 `eval-full`은 기록 해시가 바뀌어 빨간 것이 정상이다.
- [x] 옛 `baseline-full.json`과 새 `report.json`의 숫자 표를 사용자에게 보이고 승인을 받는다. 승인한 `report.json`을 고치지 않고 `baseline-full.json`으로 복사하며, 승인 글을 아래 `## Comments`에 그대로 적는다.
- [x] 새 기준으로 `compare --gate full`이 통과한다.
- [x] 검사 넷이 초록이다.
- [x] 회고 반영: `next-session` `merge.md` "기록과 기준 맞추기"에 조각 임베딩 기록과 빠른 기준을 더했다, 일지 `docs/journal/2026-12-30-0246-match-records-and-baseline.md`

## Comments

- 2026-12-29 1단계 판정은 "기록이 낡음"이다. 실행 52529237399의 `eval-full`은 `run --through rerank --records read` 스텝이 "리랭크 기록에 없는 쌍이 있고 리랭커의 끝점(RAG_EVAL_RERANKER_URL)이 없어 멈췄다"로 끝났다(`gh run view --job ... --log`를 손으로 읽었다). 그날의 main과 dev(`40b4a881`) 사이에 평가 묶음(`evals/`)은 바뀌지 않았고 평가 코드, 검색 코드, 파서, `compose.eval.yml`은 바뀌었다(`git diff --stat`을 손으로 봤다). 기록은 `a59aea46`(search-eval 14), 기준 보고서는 `a372cd61`(search-eval 15) 뒤로 갱신되지 않았다.
- 2026-12-30 dev `7bb9fc79` 위에서 GPU(GTX 1660 Ti)로 기록을 다시 만들었다. `rerank.jsonl`은 15,476줄 그대로이고 새 쌍 151개가 들어오고 쓰지 않게 된 151개가 빠졌으며 남은 15,325개의 점수는 옛 값 그대로다(옛 파일과 새 파일의 열쇠와 줄을 커밋하지 않은 스크립트로 견준 것을 손으로 봤다). `records.json`은 바뀌지 않았다(`git diff`를 손으로 봤다). 리랭커 끝점 없이 `--records read`로 다시 돈 전체 실행은 종료 코드 0이었고, 쓰기 실행의 보고서와 다른 칸은 실행 시각과 `records`의 읽은 수·새로 계산한 수뿐이었다(커밋하지 않은 산출물을 손으로 봤다).
- 2026-12-30 성공한 시도는 컨테이너를 띄운 때부터 11분이 걸렸고, 그중 `run` 명령(질의 임베딩, 검색, 리랭크)은 2분이었다(실행 로그의 시각을 손으로 봤다). 새 쌍만 계산하기 때문이다. 그 앞의 두 시도는 계산 전에 멈췄다. 첫째는 `compose-gpu.yml`의 PostgreSQL 포트 55433이 이 PC의 Windows 예약 범위(55424~55523, `netsh`를 손으로 봤다)에 들어 뜨지 않았고(덮어쓰기 파일로 45433에 띄웠다. 커밋하지 않았다), 둘째는 임베딩 TEI를 띄우지 않아 색인이 실패했다.
- 2026-12-30 색인의 조각 수가 기준 보고서의 2193에서 2195로 늘었고, 색인 중에 임베딩 TEI를 세 번 불렀다(실행 로그를 손으로 봤다). 곧 `chunk-embeddings` 기록에 없는 조각이 있다. 기준 보고서를 만든 커밋 뒤에 DOCX·HWPX 파서가 빠뜨리던 글을 넣는 고침(core 18, 19, 22)이 들어온 것이 가장 그럴듯한 원인이지만 따로 가르지는 않았다. `read` 모드는 기록에 없는 임베딩을 100개까지 알리지 않고 계산하므로 CI는 그 조각을 CPU로 계산한다. 이 티켓에서는 `chunk-embeddings`를 다시 만들지 않는다. 다시 만들면 빠른 게이트의 기록 해시가 바뀌어 `baseline-fast.json`의 승인까지 따라오기 때문이다. CI의 전체 게이트가 리랭크 쌍이 모자라다고 하면 그때 다시 만든다.
- 2026-12-30 브랜치의 CI 실행 https://github.com/njh6803/rag-engine/actions/runs/52584905225(커밋 `a24e9290`)의 `eval-full`은 다시 `run --through rerank --records read` 스텝에서 "리랭크 기록에 없는 쌍"으로 끝났다. 그 잡의 색인 단계도 임베딩 TEI를 세 번 불렀다(잡 로그를 REST로 받아 손으로 봤다). 기록에 없는 조각의 벡터를 CI는 CPU로, 리랭크 기록을 만든 실행은 GPU로 계산해 후보가 갈린 것으로 본다. 그래서 `chunk-embeddings`를 다시 만들고 `baseline-fast.json`도 승인을 받아 바꾼다.
- 2026-12-30 조각 임베딩 기록을 GPU로 다시 만들었다. 2,178개에서 15개가 빠지고 17개가 들어와 2,180개다(열쇠를 커밋하지 않은 명령으로 견준 것을 손으로 봤다). 같은 실행에서 `rerank.jsonl`은 바뀌지 않았다. 그 뒤 DB를 새로 만들어 `read`로 색인하니 임베딩 호출(`/v1/embeddings`)이 0번이었고, 리랭커 끝점 없는 전체 실행과 빠른 실행이 끝났다. 전체 실행의 숫자는 기록을 다시 만들기 전의 GPU 실행과 같다(실행 로그와 보고서를 손으로 견줬다).
- 2026-12-30 브랜치의 CI 실행 https://github.com/njh6803/rag-engine/actions/runs/52599172978(커밋 `756db7bb`)에서 `eval-full`과 `eval-fast`가 `run` 스텝을 지났고, `compare` 스텝에서 기록 해시가 달라 멈췄다. 두 잡의 로그에 임베딩 호출(`/v1/embeddings`)은 없었다. 산출물의 보고서는 개발 PC의 확인 보고서와 실행 시각과 커밋 말고 모두 같았다(로그와 산출물을 손으로 견줬다).
- 2026-12-30 두 보고서의 앞뒤 숫자 표(게이트가 보는 줄의 상위 5 적중률과 MRR)를 보이고 `baseline-full.json`과 `baseline-fast.json`을 바꾸는 승인을 받았다. 전체 게이트가 보는 줄에서 상위 5 적중률이 내려간 것은 사람이 쓴 질문의 리랭크 뒤(96.13% → 95.48%, 155개 중 1개)이고 그 줄의 MRR은 0.8606 → 0.8604다. 태그별 줄에서는 사람이 쓴 표 질문의 리랭크 뒤 상위 5 적중률이 85.29% → 82.35%(34개 중 1개)로 내려갔고, 이것도 함께 보였다. 빠른 게이트의 상위 5 적중률은 그대로다. 승인 글은 아래 두 줄이다.
  > 승인합니다
  > 두 보고서를 그대로 기준에 복사하고 커밋, PR, dev 병합, 출시까지 진행합니다
- 2026-12-30 승인한 두 `report.json`을 고치지 않고 복사했고(`cmp`로 원본과 같은 것을 손으로 봤다), 새 기준으로 `compare --gate full`과 `--gate fast`가 종료 코드 0이었다(산출물 폴더에 돌린 것을 손으로 봤다).
- 2026-12-30 평가의 벡터 검색은 아직 PostgreSQL이 한다(Qdrant로 바꾸는 것은 qdrant-search 18). `compose-gpu.yml`에 Qdrant를 더한 것은 평가 도구가 `RAG_EVAL_QDRANT_URL`과 키를 반드시 받기 때문이다.
