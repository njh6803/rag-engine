# 2026-12-24 core 19 티켓: DOCX에서 감싼 요소 안의 글이 빠지는 버그

## 한 일

core 18의 일지 "다음"에 남긴 문제를 사용자가 티켓으로 쓰라고 했다. 쓰기 전에 프로브 `.scratch/core/probes/parsers/docx_wrapped_text.py`로 쟀고, 콘텐츠 컨트롤만이 아니라 변경 추적으로 넣은 글 등도 빠졌다. 원인이 같아 한 티켓(`.scratch/core/issues/19-docx-wrapped-text.md`)에 넣고 사용자에게 알렸다. 이 PR은 티켓을 쓰는 PR이라 `docs/` 브랜치다. 제품 코드는 고치지 않았다.

## 셀프 리뷰

고정점 `aac3d5dc`, 고친 파일 1개와 미추적 3개, 커밋 0개. 표준 축은 Critical 0, Major 1, Minor 3, Nit 1. 명세 축은 Critical 0, Major 2, Minor 3, Nit 2.

고친 것(지적은 모두 반영했다):

- Major(두 축): 감싼 행과 세로 합침이 겹치는 경우가 티켓에 없었다. 프로브에 두 경우를 더해 재니 하나는 `ValueError`로 문서 전체가 실패했고 하나는 윗행의 글이 되풀이됐다. "지금은 오류나 경고 없이 빠진다"가 틀린 문장이었다. 재현, 정하는 것, 수용 기준에 넣었다.
- Major(명세 축): 안내 글을 싣지 않는다는 결정만으로는 칸을 감싼 컨트롤에서 칸이 사라져 열이 밀릴 수 있었다. 칸은 남기고 글만 비운다고 적었다.
- 까닭의 "우리 파서는 이 셋에 기댄다"를 고쳤다. 안쪽 표가 없는 칸은 `cell.text`를 타서 `_nested_cell_text`만 고치면 놓친다.
- 읽는 것의 목록에 `w:dir`, `w:bdo`, 하이퍼링크 안을 더하고 "감싸기만 하는 요소는 벗긴다"를 앞에 세웠다.
- 목차의 수용 기준을 "콘텐츠 컨트롤로 감싼 목차"로 좁혔고, 목차 표지의 자리를 `w:sdtPr/w:docPartObj/w:docPartGallery`로 적었다(확인하지 않았다고 함께 적었다).
- 복합 필드의 결과는 지금도 읽힌다는 것을 프로브에 더해 적었다.

남긴 것: 없다.

## PR 직전 리뷰

커밋 시험 차례를 기다리는 동안 stage한 변경을 `coderabbit-review`에 넘겼다(커밋 전에 돌린 것은 지적을 같은 커밋에 실어 전체 시험을 한 번만 돌리기 위해서다). CodeRabbit CLI 0.7.5는 지적 0건이다. 리뷰어가 주장을 확인하다 2건(Major 1, Minor 1)을 냈고 둘 다 반영했다.

고친 것:

- Major: 감싼 행만이 아니라 감싼 칸도 세로 합침을 깨뜨린다. python-docx는 열 번호를 앞의 형제 `w:tc`만 세어 정하기 때문이다. 프로브에 세 경우를 더해 재니 옆 열의 글이 실리거나 `ValueError`로 문서 전체가 실패했다. 티켓의 재현, 까닭, 정하는 것, 수용 기준에 넣었다.
- Minor: 감싼 행에서 시작한 합침이 실패한다는 재현 줄에 첫 행이 감싼 행이라는 조건이 빠져 있었고 다음 줄과 어긋났다.

남긴 것: 없다.

## 커밋

시험 차례를 받아 커밋했다(`84cd950f`, pytest 1180.6초). 커밋 훅의 인용 대조가 두 곳을 경고해 다음 커밋에서 따옴표를 뺐다. `dev`에 들어온 두 커밋(db-source 티켓, 문서만의 PR은 CI 시험을 좁히는 chore)은 첫째를 fast-forward로, 둘째를 병합 커밋으로 반영했다. PR은 `njh6803/rag-engine#267`이다.

## 봇 리뷰와 CI

첫 머리 `11ead5ca`에서 claude-review는 지적 없음이고, CodeRabbit은 무료 리뷰 한도에 걸려 리뷰하지 않았다. `web` 검사는 위 회고의 첫 항목대로 빨갰다.

## 회고

후보 3건. 승인(회차만 더함) 2, 기각 1, 넘김 0.

- 승인: PR의 `web` 검사가 `DocumentsPage.test.tsx`의 시험 하나로 빨갰다. 이 PR은 `web/`을 바꾸지 않았다. 열린 항목 `documents-page-count-test-races-list-fetch`가 같은 일을 처방해 회차만 더했다(15회차).
- 승인: 티켓만 쓰는 PR이 프로브 스크립트 하나 때문에 전체 시험 차례를 2시간 30분쯤 기다렸다. 열린 항목 `probe-script-commit-full-pytest`가 같은 일을 처방해 회차만 더했다(23회차).
- 기각: 티켓 초안의 "오류나 경고 없이 빠진다"가 틀렸다(셀프 리뷰가 잡았다). 리뷰의 주장 검증이 제 몫을 한 것이라 4단계의 셈에서 뺀다.

## 다음

- `core` 19(`.scratch/core/issues/19-docx-wrapped-text.md`)를 구현한다. `ready-for-agent`다. 시작할 때 `w:docPartGallery`, `w:showingPlcHdr`의 자리를 규격 원문이나 Word가 저장한 파일로 먼저 확인한다.
- `core` 17은 따로 세션(`feature/17-lock-queued-documents-batch-deadlock`)을 열어 두었고, 이 일지를 쓰는 때에 그 브랜치의 PR은 없다.
