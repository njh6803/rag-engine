# group-kb 화면: 그룹과 지식베이스를 관리자 페이지에서 생성·수정·삭제하는 화면을 명세 전에 그린다 · 2026-12-13

`group-kb` 설계(PR 188)를 병합한 세션이 `next-session`으로 낸 지시문으로 연 세션의 기록이다(Opus 5.5 / xhigh). 시작 프롬프트는 `/ui-design group-kb`이고, 브랜치는 `docs/group-kb-screens`, 작업은 워크트리 `group-kb-screens`에서 했다. 준비, 사용자가 넘긴 것, 앞 세션에서 이어받은 사례, 조사, 방향, 그리기, 고르기, 옮기기를 차례로 두고, 그 뒤의 절은 일이 일어난 차례대로 덧붙인다.

## 준비

- 주 체크아웃(dev)에서 시작해 세션 제목을 브랜치 이름으로 바꾸고 지시문대로 `tidy-checkouts`를 먼저 돌렸다. 루트의 dev를 `f25c793`에서 `b0ded0a`까지 당겼다. 이 스킬 파일은 당긴 커밋에서 바뀌지 않았다.
- 병합된 워크트리 `diag-bundle`과 그 브랜치 `docs/diag-bundle`을 지웠다. 쉬는 세션(`docs/diag-bundle`, 마지막 활동 2026-12-12 15:55 UTC)의 `claude.exe`와 `cmd.exe`가 그 폴더를 쥐고 있어 `end-holders`로 끈 뒤 `judge`를 다시 쳐서 지웠다.
- 도구가 남긴 것과 까닭: `01-backup-volume-image-and-schedule-table`, `02-reindex-reasons-and-upgrade-notice`, `13-backup-screen-list-and-restore-guide`, `14-backup-screen-schedules`, `18-original-tab-and-pdf-viewer`, `23-acceptance-scenes`, `install-guide-and-restore-scene`(다시 만들 수 없는 무시된 항목 `web/apps/admin/public/pdfjs/`나 `web/apps/admin/test-results-installed/`), `10-public-docs-questions`(바뀐 파일), `16-search-latency-probe-f30c20`과 `relaxed-grothendieck-e892b9`(앱의 표지가 있어 앱의 정리에 맡긴다), `diag-bundle-screens`·`glossary-release-number-names`·`release-search-eval`(병합된 PR이 없다), `group-kb-design`(그 브랜치의 세션이 돌고 있었다), `mutate-check-new-table-markers`(쉬는 세션의 `claude.exe`·`bash.exe`와 세션을 알 수 없는 `sleep.exe`가 쥐고 있었다). `14-reindex-version-switch`는 병합된 PR의 머리와 브랜치 끝이 달라 사람에게 넘긴다고 나왔다. 지시문대로 보고만 하고 답을 기다리지 않았다.
- `EnterWorktree`(name `group-kb-screens`)로 들어가 `git switch -c docs/group-kb-screens origin/dev`로 브랜치를 바꿨다. 그때 `HEAD`는 `origin/dev`와 같은 `b0ded0a`였다. 새 브랜치가 `origin/dev`를 추적하게 잡혀 `git branch --unset-upstream`으로 풀었다.
- Docker는 29.9.2로 떠 있었다(`docker version`. 커밋의 검사 러너가 테스트 PostgreSQL을 띄운다).
- 스킬 1단계: `claude plugin list`에서 `frontend-design@claude-plugins-official` 1.1.1이 `enabled`였다.
- 스킬 2단계: 디자인 시스템 아티팩트를 `paths` 없이 읽은 머리가 지금 계정을 주인("owned by you")으로 적었다. 판은 `1797090884-e55f`다. backup-upgrade 화면을 그린 판(`1796607971-85eb`)보다 새 판이다. 이어 `project/README.md`, `project/tokens.json`, `project/guidelines/web-design.md`를 읽었다.
- 근거 문서: 지시문이 가리킨 앞 일지의 "다음", `.scratch/group-kb/plan.md`, ADR 0029·0030·0031, `docs/agents/issue-tracker.md`의 화면 디자인 절, `GLOSSARY.md`, admin과 backup-upgrade의 `design/` 표를 읽었다. 지금 화면이 그룹과 지식베이스를 보이는 자리는 서브에이전트 하나가 `web/apps/admin/`과 두 기능의 화면 파일을 읽어 보고했다(아래 "지금 화면의 사실").

## 사용자가 넘긴 것

세션의 첫 메시지는 앞 세션이 `next-session`으로 낸 지시문이다. 글자 그대로 옮긴다.

```
.claude/skills/ui-design/SKILL.md 를 읽어 그대로 따른다. 이 세션을 연 저장소는 `C:\project\rag-engine`이고 작업 폴더가 그곳이 아니면 따르지 말고 알린다. 스킬의 인자는 이 줄의 '인자:' 뒤부터 메시지 끝까지다. 인자: group-kb

다음 작업: 기능 group-kb. 그룹과 지식베이스를 관리자 페이지에서 생성·수정·삭제하는 화면을 그린다(.scratch/group-kb/plan.md)
다음 단계: 화면 디자인
어디서: 새 세션. 주 체크아웃 미갱신이라 Skill 도구로 tidy-checkouts를 먼저 돌고(그 스킬이 사람에게 넘기는 것은 보고만 하고 답을 기다리지 않는다) 그 뒤 주 체크아웃에서 브랜치를 따지 않고 EnterWorktree(name은 브랜치의 마지막 토막)로 새 워크트리에 먼저 들어가 거기서 브랜치를 바꾼다. Docker가 켜진 로컬에서 연다(옮긴 화면 파일 .dc.html은 문서가 아니라 그 커밋에 테스트 PostgreSQL이 든다)
시작 프롬프트: /ui-design group-kb
브랜치: docs/group-kb-screens
모델: Opus 5.5 / xhigh
읽을 것: docs/journal/2026-12-12-2340-group-kb-design.md의 "다음", ADR 0029·0030·0031, .scratch/group-kb/plan.md
이어받을 상태: PR 188의 CI에서 시간에 기대는 시험 tests/tools/test_hook_push_behind_main.py::test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다가 한 번 빨갰고 실패한 잡만 다시 돌려 통과했다(PR 188의 코멘트에 경위가 있다). 설계 일지에 싣지 못했으니 이 세션의 일지에 사례로 적고, 닫아 둔 부하 시간 시험 종류에 드는지는 회고가 가른다. PR 봇 둘째 회차의 Minor 하나를 보류했다. 대기열 항목 triage-handoff-skips-finding-case 본문의 빈 결과 문장을 검색의 그룹 거르기로 한정하는 일이고, 그 항목을 반영하는 chore가 고친다(이 세션의 일은 아니다)
확인할 선행 조건: 주 체크아웃 미갱신: 루트는 dev. 병합은 이 워크트리 사본의 next-session merge.md(없으면 SKILL.md)의 "워크트리에서 병합할 때"를 Read로 열어 따른다. Docker가 켜져 있는지는 확인하지 못했다
이번 요청 범위: PR과 병합까지
```

## 앞 세션에서 이어받은 사례

- **PR 188의 CI에서 시간에 기대는 시험이 한 번 빨갰다.** PR 188(group-kb 설계)의 헤드 `40c37a8`에서 `python` 잡이 한 번 실패했고, 실패한 잡만 다시 돌린 실행에서 통과했다. 실패한 시험은 `tests/tools/test_hook_push_behind_main.py::test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다` 하나이고, 출력의 끝 줄은 `1 failed, 7531 passed, 1 warning in 581.49s`였다. 그 시험은 git 조회의 시간 제한을 0.0001초로 줄여 조회가 반드시 시간을 넘긴다고 가정하는데, 그 실행에서는 조회가 그 안에 끝나 기준 브랜치로 `dev`를 돌려받았다. PR은 문서만 바꿨고 앞 헤드 `54bc87b`에서는 같은 코드로 통과했다. 경위는 PR 188의 코멘트에 있다(이 세션이 `gh pr view 188 --comments`로 읽었다). 닫아 둔 부하 시간 시험 종류에 드는지는 이 세션의 회고가 가른다.
- **PR 봇 둘째 회차에서 보류한 Minor 하나.** 대기열 항목 `triage-handoff-skips-finding-case` 본문의 빈 결과 문장을 검색의 그룹 거르기로 한정하는 일이다. 그 항목을 반영하는 chore가 고치고, 이 세션의 일은 아니다.

## 지금 화면의 사실

서브에이전트 하나가 이 워크트리(`b0ded0a`)에서 `web/apps/admin/`, `src/rag_engine/server/`, admin과 backup-upgrade의 화면 파일을 읽고 보고한 것이다. 시작 프롬프트가 이 사실 위에 그린다.

- **옆 탐색.** 차례는 대시보드, 원천, 문서, 검색 시험, 토큰, 백업, 계정이고 백업과 계정은 시스템 관리자에게만 보인다(`web/apps/admin/components/organisms/AdminNav.tsx`, `web/apps/admin/components/pages/AdminScreen.tsx`). 그룹이나 지식베이스 항목은 없다.
- **대시보드.** 색인 카드가 지식베이스마다 "지식베이스", "현재 색인 버전", "조각" 세 줄을 이름과 값으로 보인다(`DashboardIndex.tsx`). 숫자 카드의 "조각"은 지식베이스마다의 현재 판에 든 조각의 합이다(`src/rag_engine/server/admin_dashboard_api.py`). 재색인 단추는 "확인 필요" 상자에 있다(`DashboardAttention.tsx`).
- **문서 목록.** 그룹 열과 그룹 거르기가 없다. 상태 거르기는 모든 상태, 대기, 수집 중, 성공, 건너뜀, 실패다(`DocumentFilters.tsx`).
- **문서 하나.** 조각 목록에 지식베이스를 고르는 자리가 없고 화면은 조각 조회에 `knowledge_base`를 보내지 않는다. 서버는 비우면 그 문서의 그룹이 든 지식베이스 가운데 이름순 첫째를 쓴다(`src/rag_engine/server/admin_document_api.py`). 문서 정보 칸은 형식, 크기, 갱신, 지식베이스이고 그룹 칸이 없다. 지식베이스 칸에는 이미 "어느 지식베이스에도 들지 않아 검색되지 않습니다"라는 글자가 있다(`DocumentHeader.tsx`).
- **파일 올리기 창.** 칸이 없고 안내는 "올린 문서는 원천 upload에 들어갑니다."다(`UploadDialog.tsx`).
- **검색 시험.** 지식베이스는 하나만 고르는 드롭다운이고 그룹 거르기가 없다(`SearchForm.tsx`).
- **토큰.** 발급 창의 지식베이스는 첫 값이 "전부"인 하나만 고르는 드롭다운이고, 목록의 지식베이스 열은 범위가 비면 "전부"다(`TokenDialogs.tsx`, `web/apps/admin/format/tokens.ts`).
- **원천.** 만들기의 그룹 칸은 고르기이고, 설정의 그룹 칸은 꺼진 글 칸에 도움말 "만든 뒤에는 바꿀 수 없습니다."다(`SourceCreateForm.tsx`, `SourceSettingsForm.tsx`).
- **관리 API.** 지식베이스 응답에 최소 점수와 "기본" 표시가 없다(`src/rag_engine/server/admin_knowledge_base_models.py`. 엔티티에는 있다). 청킹 전략의 값은 `structure_first` 하나이고 크기와 겹침의 단위는 토큰, 기본값은 512와 64다(`src/rag_engine/adapters/chunking.py`, `src/rag_engine/adapters/settings.py`). 그룹 목록은 이름과 설명만 낸다(`src/rag_engine/server/admin_models.py`).
- **화면 부품 패키지.** `web/packages/ui`가 내보내는 컴포넌트는 `AccountStatusBadge`, `Button`, `Card`, `Icon`, `IconButton`, `Progress`, `StatusBadge`, `Alert`, `Markdown`, `MarkdownText`, `Switch`, `TextField`다. 고르기 칸과 창은 앱 안(`web/apps/admin/components/molecules/`)에 있다.

## 조사

사용자는 참고할 디자인이 없다고 했다("없음, 웹에서 찾아 줘 (Recommended)"). 그래서 서브에이전트 둘에게 나눠 맡겼고, 둘 다 원문을 내려받아 화면 문구를 대 보고 보고했다. 그림은 직접 보지 못하고 대체 글과 실린 위치로만 판단했다. 아래는 두 보고의 요지이고, 이 세션은 원문을 다시 열지 않았다. 내려받은 원문은 이 세션의 스크래치패드(`dl`, `web`)에 있었다.

- **지식베이스 화면.** Dify(공식 문서 3쪽 `docs.dify.ai/en/use-dify/knowledge/create-knowledge/`, 저장소 `langgenius/dify`의 `web/app/components/datasets/`와 문구 파일 19개), RAGFlow(저장소 `infiniflow/ragflow`의 `docs/guides/dataset/` 2쪽과 `web/src/` 13개. ragflow.io 문서는 404였다), Open WebUI(`docs.openwebui.com/features/knowledge/knowledge-bases.md`, 저장소 `open-webui/open-webui`의 `src/lib/components/workspace/Knowledge*.svelte` 등 7개), Onyx(`docs.onyx.app/admins/managing_features/document_sets.md`, 저장소 `onyx-dot-app/onyx`의 `web/src/app/admin/documents/sets/` 등 9개), Pinecone 콘솔(`docs.pinecone.io/guides/` 4쪽, 소스 비공개).
- **그룹 관리와 패턴.** GitLab Pajamas(`design.gitlab.com`의 destructive-actions, empty-states, dropdown-combobox, token, button, settings-management 등 8쪽과 `clipboard_button.vue`), GitHub Primer(`primer.style/product/`의 delete·copy·create·edit 시나리오, select-panel, empty-states, confirmation-dialog 등 10쪽), Grafana(저장소 `grafana/grafana`의 `public/app/features/teams/`와 `browse-dashboards/components/` 11개, 문서 2쪽), Supabase(저장소 `supabase/supabase`의 `apps/studio/components/interfaces/Settings/General/` 등 9개), Open WebUI의 그룹(`src/lib/components/admin/Users/Groups*` 등 8개, 문서 1쪽).
- **셋 이상이 함께 쓴 규칙.** 시작 프롬프트의 "참고 디자인" 1~10에 옮겼다. 기본(default) 표시는 열 곳 모두에서 찾지 못했다. 삭제 확인 창에 지워질 양을 숫자로 보이는 지식베이스 제품도 없었다(그룹 쪽에서는 Pajamas와 Grafana v12가 갈래별 수를 보였다).
- **갈린 자리.** 지식베이스 하나 화면의 왼쪽 세로 메뉴(Dify, RAGFlow)와 한 쪽 절(Open WebUI, Onyx), 목록의 카드 격자(Dify, RAGFlow)와 표(Open WebUI, Onyx), 비어 있지 않은 묶음의 삭제를 거부하는 곳(Grafana 하나, 창을 연 뒤 확인 단추를 끈다)과 함께 지우는 곳, 고른 것을 칩으로 보이는 곳(Open WebUI, Onyx)과 쉼표로 잇는 곳(Primer), ID 복사의 모양(Supabase의 칸 끝 "Copy", GitLab의 짧게 자른 값과 아이콘, Primer의 아이콘과 툴팁).

## 방향

조사를 보인 뒤 선택 화면 하나에 질문 넷을 물었다. 질문과 고른 답은 다음과 같다(답은 모두 추천안이었다).

1. 그리는 차례: "틀만 세 안으로 그려 고르기 (Recommended)". 고르지 않은 것은 "와이어프레임으로 틀부터", "틀을 지금 말로 고르고 모두 한 안"이다.
2. 비어 있지 않은 그룹의 삭제 거부: "누르면 창에서 세어 보이기 (Recommended)". 고르지 않은 것은 "목록에서 미리 막기"다.
3. 여러 개 고르기: "체크 목록 판 + 고른 것은 칩 (Recommended)". 고르지 않은 것은 "체크 목록 판 + 쉼표로 잇기", "판 없이 늘 펼친 체크 목록"이다.
4. 새 문서 상태의 이름: "지식베이스 없음 (Recommended)". 고르지 않은 것은 "검색 안 됨", "색인 안 됨"이다.

이 답으로 시작 프롬프트 `.scratch/group-kb/design/screens-prompt.md`를 썼다. 참고와 저장소 규칙이 부딪친 자리 하나(처음 만들 때 짧게 묻는 규칙과 청킹을 나중에 고치면 재색인이 드는 이 제품)는 생성 창에 청킹과 검색 설정을 기본값으로 접어 두는 쪽으로 풀고 프롬프트에 적었다.

## 그리기

- Design 아티팩트(https://claude.ai/artifact/4KcfDGK7RQVTvrygUZkEpv)를 만들고 디자인 시스템 판 `1797090884-e55f`를 붙였다. `frontend-design` 스킬은 저장소 규칙을 브리프로 줘서 불렀고, 부딪친 자리 넷을 `.scratch/group-kb/design/frontend-design-conflicts.md`에 적었다(모두 저장소 규칙을 따랐다).
- **차례 1(2026-12-13).** 쪽 1에 틀 안 셋((ㄱ) 탐색 둘, 한 쪽 절 / (ㄴ) 탐색 하나, 탭과 세로 메뉴 / (ㄷ) 한 목록에 함께)의 아트보드 여덟과, 틀과 상관없이 정해진 화면 4~13을 완성 화면으로 그렸다. 와이어프레임 차례는 두지 않았다(방향 1의 답). 부품은 backup-upgrade의 넷(옆 탐색, 계정 자리, 위 막대, 상태 배지)과 admin의 일정 고르기를 가져왔고, 여러 개 고르기와 UUID 복사를 새로 지었다.
- 올린 뒤 읽기만으로 점검했다. 화면마다 잡아 둔 보드 높이가 내용보다 커서(1c는 1,960px으로 잡았는데 내용은 1,400px 남짓이었다) 높이와 캔버스의 줄 위치를 고쳐 다시 올렸고, 새 부품의 구멍(`{{ }}`)이 모두 값과 이어지는지 봤다. 찍어 보거나 렌더해 보지는 않았다(사람이 청하지 않았다).
- **차례 2(2026-12-13~14).** 고른 틀 (ㄱ)로 쪽 2에 화면 14~31을 그렸다. 옆 탐색 부품의 기본값을 (ㄱ)의 항목(그룹, 지식베이스)으로 바꿔 4~13의 탐색도 함께 바뀌었다. 14·17은 1a·1b를 불러 쓰고, 1c(`kb-page`)에 지식베이스, 설정 상태, 모바일을 고르는 속성을 더해 15·16·20·21·31과 창 22·23의 바탕으로 썼다. 그린 뒤 1회차 화면(대시보드, 문서 하나, 문서 목록)의 링크를 쪽 2의 화면으로 잇고 보드 높이와 캔버스 메모를 다시 맞췄다.
- 프롬프트와 다르게 그린 것 열 가지와 그리지 않고 글로만 둔 것 둘은 캔버스 메모와 `design/README.md`의 표 머리에 적었다.
- 걸린 것 둘. 디자인 시스템의 문서 폴더(`project/ds/agent-os/`)는 로컬에 받지 않아 Grep이 실패했고, 부품의 쓰임새는 이미 그린 보드에서 읽어 맞췄다. `canvas.json`을 다시 쓰다 "File has not been read yet"으로 쓰기가 거부되어 같은 호출의 올리기도 멈췄고, 앞 세 줄을 읽은 뒤 다시 써서 올렸다.

## 고르기

- 차례 1 뒤 선택 화면 하나에 둘을 물었다. 틀은 "(ㄱ) 탐색 둘, 한 쪽 절 (Recommended)"을, 정해진 화면 4~13은 "이대로 확정 (Recommended)"을 골랐다(2026-12-13).
- 차례 2 뒤 화면 14~31을 물었고 "이대로 확정 (Recommended)"을 골랐다(2026-12-14). 그 질문은 확정하면 무엇을 옮기고 무엇이 아티팩트에만 남는지(안 (ㄴ)·(ㄷ)의 보드 다섯)를 함께 적었다.
- 두 확정은 캔버스 메모에 날짜와 함께 적고 올렸다.

## 옮기기

- `/ui-design` 7단계대로 `read`의 `paths`에 39개(`canvas.json`, 화면 보드 31, 부품 7)를 주어 받았다. 형식의 고정 파일과 `project/ds/`, 고르지 않은 안의 보드 다섯은 주지 않았다. 화면 머리의 `./support.js`는 아티팩트의 파일 목록에 없었다(형식이 내준다).
- 경로 가드에 걸린 것은 없었다. 이름은 모두 ASCII 소문자, 숫자, `-`, `.`이고, `design/`에 이미 있던 두 파일(`screens-prompt.md`, `frontend-design-conflicts.md`)과 겹치지 않는다.
- `design/`에 복사한 39개의 sha256이 받은 결과 머리의 값과 모두 같았고(`sha256sum -c`), CR이 든 파일은 없었다.
- `design/README.md`의 표를 부품 일곱, 화면 서른하나로 채웠다. 근거 문서는 ADR 0029·0030·0026, 기능 계획, 시작 프롬프트이고, 기준 커밋은 `b0ded0a`, 디자인 시스템 판은 `1797090884-e55f`다. 줄이 많아 근거 칸을 한 곳에서 채우는 스크립트를 스크래치패드에 짜서 만들었다.
- 옮긴 화면의 링크 가운데 이 폴더 밖을 가리키는 것을 셌다. 고르지 않은 안의 보드(고른 안이 쓰지 않는 속성 값에서만)와 backup-upgrade의 `bk`, admin의 `fx-accounts`·`fx-login-notices`·`fx-my-password`다. 처음 센 결과에는 `doc-list.dc.html` 안의 `c-list.dc.html`이 잘못 걸려, 이름 앞 글자를 가르는 패턴으로 다시 셌다.

## 용어집

시작 프롬프트 "고른 뒤" 2대로 새 문서 상태 "지식베이스 없음"을 용어집에 더할지 사용자에게 물었고, "이대로 더하기 (Recommended)"를 골랐다. `domain-modeling` 스킬로 `GLOSSARY.md`의 **건너뜀** 바로 앞에 더했다. 되돌리기 쉬운 이름 정하기라 ADR은 내지 않았다.

## 커밋 전 셀프 리뷰

`/code-review`를 기준 `b0ded0a`, 커밋 0개, 바뀐 추적 파일 1개(`GLOSSARY.md`), 추적하지 않는 파일 43개(`design/`의 42개와 이 일지)로 돌렸다. 표준 축은 sonnet·high, 명세 축은 본 세션의 모델로 돌렸다.

### 표준 축의 보고

1. README의 `cmp-nav`·`cmp-topbar`·`cmp-badge` 줄은 backup-upgrade의 부품에 "더했다"고만 적었다. 대 보니 두 탐색 부품에서 `backupWarn` 속성과 접근성 이름 "백업, 확인 필요"가 사라졌고, 링크가 `dash-a`→`dash`, `src-list`→`src-settings`, `fx-tokens`→`tok-list`로 바뀌었으며, `cmp-topbar`의 `current` 기본값이 `dashboard`에서 `kbs`로 바뀌었다. `cmp-badge`의 `no-kb`는 점선 테두리도 더했다.
2. `cmp-schedule` 줄이 "여러 화면이 불러 쓴다"고 적지만 불러 쓰는 곳은 12 하나다.
3. 표 머리의 "2026-12-14에 센 것은"은 기점이 날짜다. 기점은 커밋(또는 옮긴 파일)이어야 한다.
4. 표 머리의 아이콘 문장은 다섯만 직접 그렸다고 읽히지만, 옆 탐색의 clock, refresh, trash 같은 아이콘도 인라인 SVG다. 디자인 시스템의 아이콘 묶음은 저장소에 없어 리뷰가 확인하지 못했다.
5. 용어집 새 항목의 풀이가 세 문장이다. 둘째 문장은 무엇인지가 아니라 동작이고, 셋째 문장은 `.claude/rules/glossary.md`가 세지 않는 예외 꼴("…와는 다른 말이다")이 아니다. ADR 0029 "문서 상태" 절과는 어긋나지 않는다.
6. 일지에 "다음" 절이 아직 없다.
- 냄새: README 표의 근거 칸이 38줄에 되풀이된다(Duplicated Code). 규약이 칸마다 전체 경로를 시키므로 표준이 이긴다.
- 대 보고 맞은 것: 불러 쓴다는 문장 전부, 폴더 밖 링크의 목록과 "고른 안이 쓰지 않는 속성 값에서뿐"이라는 문장, `cmp-account`와 `cmp-schedule`이 앞 기능의 사본과 바이트가 같다는 것, README의 따옴표 인용 전부, 숫자와 줄 수, CR 없음.

### 명세 축의 보고

- (a) 빠졌거나 덜 된 것.
  1. `cmp-multi.dc.html`의 스크립트에 구문 오류가 있다(`emptyText: ''' + query + '''`. `node --check`가 `SyntaxError: Unexpected string`을 냈고, 38개 가운데 이 파일 하나만 실패했다). 이 부품을 쓰는 8·11·19·22의 칸이 값으로 그려지지 않을 수 있다. 일지의 "구멍이 모두 값과 이어지는지 봤다"가 이 오류를 놓쳤다.
  2. 방향 2의 답 설명은 "임시 삭제한 문서와 보관 중인 원천도 따로 세어 보입니다"인데 27에 보관 중인 원천 줄이 없다(프롬프트의 27도 뺐다).
  3. 1a가 적은 지식베이스 ⋯ 메뉴(기본이면 삭제가 꺼진 모습)를 연 그림이 어느 화면에도 없다.
- (b) 청하지 않은 것. 옆 탐색과 위 막대에서 백업 경고가 빠졌다(표준 축 1과 같다). 1c와 18 설정의 "되돌리기" 단추, 1c의 "든 그룹 3"과 청킹 전략 도움말이 표 머리에 적히지 않은 덧붙임이다. 4~13을 확정한 답의 설명은 "옆 탐색만 … 바뀌고 나머지는 그대로"였는데, 확정 뒤 dash, doc-view, doc-list의 링크를 바꿨다(화면 모습은 같고, 메모와 README에는 적었다).
- (c) 그렸지만 틀린 것. 4 문서 목록이 신규 사업을 "3건 가운데 1–3"으로 그렸지만 예시 데이터와 7·22·27은 12건이고, 머리의 "1,284"도 대시보드의 3,282와 다르다. 13의 "설계 문서만 든 지식베이스(개발 문서)에서는 … 바로 빠지고"는 개발 공통도 개발 문서에 들어 있어 예시와 어긋난다(프롬프트에서 온 문장이다). 24의 "reader 토큰 2개"는 9의 토큰 목록에서 영업 지원을 범위로 가진 토큰 수와 맞지 않는다. 그룹 목록의 원천 수가 밀어 넣는 원천까지 센다. 12에 admin의 "바꾼 설정은 다음 동기화부터 씁니다."가 남아 ADR 0029와 부딪친다. README는 "데스크톱의 그룹 이름 법무는 18로"라고 적었지만 31의 법무도 18로 간다.
- (d) 교차와 남는 상태. 그룹 넣기 뒤의 색인 작업과 그룹 빼기가 겹치면 조각이 되살아나 "지식베이스 없음"인데 조각이 있을 수 있다(ADR 0029가 적은 구멍). 임시 삭제 만료 뒤에도 삭제 기록 행이 그룹을 가리켜 27의 "12-28 뒤에 사라집니다" 뒤에도 그룹 삭제가 막힐 수 있다. 빈 그룹 삭제(28)와 같은 그룹으로의 원천 그룹 바꾸기·파일 올리기 사이에 경합이 있다. 지식베이스 삭제와 도는 색인 작업이 겹치면 문서가 "실패"로 남을 수 있다. 12에서 지식베이스에 들지 않은 그룹으로 바꾸면 경고가 없다. 복구와 그룹 빼기의 교차는 닫혀 있다.
- 맞는 것으로 확인한 것: 표 머리의 "프롬프트와 다르게 그린 것" 열 가지, 용어집 새 항목과 ADR 0029·화면 글자의 일치.

### 고친 것과 남긴 것

지적마다 근거를 본 뒤 정했다. 화면은 `design/` 사본이 아니라 아티팩트의 캔버스 사본에서 고쳐 판 `1797236535-6fc8`로 올렸다(ui-design 7단계). 캔버스 메모 끝에도 "셀프 리뷰 뒤 고친 것" 절을 더했다.

고친 것:
- 명세 (a)1. `cmp-multi`의 찾는 글 문장을 `"'" + query + "'" + …`로 고쳤다. 캔버스의 화면 파일 43개에서 스크립트를 뽑아 `node --check`로 다시 봤고 모두 지났다.
- 표준 1, 명세 (b) 백업 경고. `cmp-nav`와 `cmp-topbar`에 backup-upgrade의 속성 `backupWarn`(기본 꺼짐)과 화면 읽기 이름 "백업, 확인 필요", 경고 세모를 되살렸다.
- 명세 (c) 4. 문서 목록 머리의 전체 수를 1,284에서 3,282(그룹 일곱의 문서 합, 대시보드와 같다)로, 신규 사업 문서를 9줄 더해 12건으로, 쪽 표시를 "12건 가운데 1–12"로 고쳤다. 쪽 높이를 520에서 900으로 늘렸다.
- 명세 (c) 12. 저장 단추 옆 글을 "그룹은 저장하면 바로 옮기고, 나머지 설정은 다음 동기화부터 씁니다."로 고쳤다.
- 명세 (c) 13. 둘째 줄을 "개발 문서 지식베이스에는 두 그룹이 모두 들어 있어 이 문서들이 그대로 검색됩니다. 전사 지식 지식베이스에는 이 문서들의 조각을 새로 만듭니다."로 고치고 셋째 줄에 "전사 지식에서는"을 붙였다. 근거는 `src/rag_engine/app/ingest.py`의 `_lock_knowledge_bases`다(이 세션이 읽었다. 새 그룹도 든 지식베이스는 빠지는 쪽에 넣지 않는다).
- 명세 (c) 24. "이 지식베이스를 검색하는 reader 토큰 2개"를 "이 지식베이스를 가리키는 reader 토큰 1개"로 고쳤다. 9의 목록에서 영업 지원을 범위로 가진 reader 토큰은 support-bot 하나다.
- 명세 (c) 원천 수. 1b(17이 불러 쓴다)와 30에서 전사 공통을 2에서 0으로, 영업 자료를 2에서 1로 고쳤다. `src/rag_engine/adapters/postgres/tables.py`의 CHECK(57~59줄)가 밀어 넣는 원천의 그룹 칸을 비워 두게 한다. 시작 프롬프트의 예시 데이터가 밀어 넣는 원천(groupware-push, upload, crm-push)까지 셌다. 옮기지 않는 안 (ㄷ)의 `c-list`는 그대로 뒀다.
- 명세 (a)2. 27의 남은 것 목록에 "보관 중인 원천 0개"를 더했다.
- 명세 (a)3. 1a에 기본 지식베이스의 ⋯ 메뉴를 연 모습(수정, 꺼진 삭제, "기본 지식베이스는 삭제할 수 없습니다")을 더했다. 속성 `menu`의 기본값이 켜짐이고, 14와 창 19·24는 끈 채 부른다.
- 명세 (c) README의 법무 링크. 캔버스 메모에 31의 법무도 18로 간다고 적었다. README는 다시 받은 뒤 고친다.

다시 받은 뒤 README에서 고칠 것: 표준 1(옆 탐색·위 막대·상태 배지 줄에 바뀐 것을 모두 적는다), 표준 2(부품 줄 머리의 "여러 화면이"를 고친다. 일정 고르기는 12 하나가 쓴다), 표준 3(링크를 센 기점을 날짜가 아니라 받은 판으로 적는다), 표준 4(아이콘 문장을 디자인 시스템 아이콘 묶음 24개 기준으로 고쳐 쓴다), 명세 (b)의 적히지 않은 덧붙임(1c와 18의 "되돌리기", 1c의 "든 그룹 3"과 청킹 전략 도움말), 셀프 리뷰 뒤 고친 것.

남긴 것:
- 표준 5(용어집 풀이). 고친 풀이를 사람이 승인해야 하므로 화면을 다시 확인받을 때 함께 묻는다.
- 표준 6(일지의 "다음" 절). 커밋 전에는 없는 것이 맞다. 단계를 닫을 때 next-session과 retro가 쓴다.
- 표준 냄새(근거 문서 칸이 줄마다 같다). `docs/agents/issue-tracker.md` 화면 디자인 절이 줄마다 근거 문서 칸을 두게 하므로 저장소의 표준이 이긴다.
- 명세 (b) 4~13을 확정한 뒤 링크를 바꾼 것. 화면 모습은 그대로이고 README와 캔버스 메모에 적었다. 다시 확인받을 때 알린다.
- 명세 (d). ADR 0029의 "명세가 정하는 것"에 없는 둘(빈 그룹 삭제와 그 그룹으로 들어오는 문서의 겹침, 27의 "12-28 뒤에 사라집니다"가 삭제 기록 행의 처리에 기대는 것)과 화면이 기댄 둘(13이 따른 수집 규칙, 12의 경고 없음)을 기능 계획 `.scratch/group-kb/plan.md`의 "화면 그림의 셀프 리뷰(2026-12-14)가 넘긴 것"에 적었다. 받는 쪽은 그 기능의 명세이고, 명세는 화면 그림 뒤에 서므로 차례가 맞다. 그 밖의 셋(그룹 넣기 뒤 색인 작업과 빼기의 겹침, 지식베이스 삭제와 색인 작업의 겹침, 삭제 기록 행)은 ADR 0029가 이미 명세에 맡겼다.

### 고친 판의 확정과 다시 받기

- 고친 판을 사람에게 다시 물었다. 답 그대로: "이대로 확정 (Recommended)". 용어집 풀이를 고친 안으로 바꿀지도 함께 물었고 답은 "고친 안으로 바꾸기 (Recommended)"다(표준 5를 고쳤다). 고친 풀이: "파싱을 마쳤지만 그 문서의 그룹이 어느 지식베이스에도 들어 있지 않아 조각이 없고 검색에 나오지 않는 문서의 상태. 문서를 다시 보내지 않아도 그 그룹을 지식베이스에 넣으면 성공이 된다. 색인할 글을 얻지 못한 건너뜀이나 처리하다 오류가 난 실패와는 다른 말이다."
- 확정을 캔버스 메모에 적어 판 `1797236682-8292`로 올리고, 그 판에서 바뀐 14개를 다시 받았다. sha256이 받은 결과 머리와 같았고(`sha256sum -c`), CR이 든 파일은 없으며, 옮긴 39개가 캔버스 사본과 바이트까지 같다.
- README를 생성 스크립트로 다시 만들었다. 표준 1~4와 명세 (b)의 덧붙임, 셀프 리뷰 뒤 고친 것을 적었다. 아이콘 문장은 옮긴 화면의 SVG 안쪽 글을 admin과 backup-upgrade의 화면 파일과 대 봐서 썼다(15가지 가운데 새것 다섯).
- PR 직전 리뷰에 밀 주장(반영으로 새로 쓴 사실 문장). 원문을 파일마다 글자 그대로 옮긴다.
  - `.scratch/group-kb/design/README.md`: 프롬프트의 예시 데이터는 밀어 넣는 원천(groupware-push, upload, crm-push)도 셌지만, 밀어 넣는 원천은 그룹에 속하지 않는다(`src/rag_engine/adapters/postgres/tables.py`의 원천 표 CHECK).
  - `.scratch/group-kb/design/README.md`: 두 그룹이 모두 든 지식베이스에서 문서가 빠지지 않는 것은 지금의 수집 규칙(`src/rag_engine/app/ingest.py`의 `_lock_knowledge_bases`)을 따른 것이고, 그룹을 옮기는 작업도 이 규칙을 따를지는 명세가 정한다(`.scratch/group-kb/plan.md`).
  - `.scratch/group-kb/design/README.md`: 옮긴 화면에 SVG로 직접 넣은 아이콘은 15가지다. 그 가운데 이번에 새로 넣은 것은 layers, library, circle-dashed, circle-off, chevron-down 다섯이고, 디자인 시스템의 아이콘 묶음(이름 24개)에 없는 Lucide 모양을 선 굵기 1.5px로 그렸다. 나머지 열 가지는 admin과 backup-upgrade의 화면 파일에 이미 있던 것이다(두 기능의 `design/` 화면 파일과 SVG 안쪽 글을 대 봤다).
  - `.scratch/group-kb/design/README.md`: 9의 목록에서 영업 지원을 범위로 가진 reader 토큰은 support-bot 하나다.
  - `.scratch/group-kb/design/README.md`: 그룹을 바꾸면 저장할 때 문서를 옮긴다(ADR 0029).
  - `.scratch/group-kb/plan.md`: 지금의 수집이 문서의 그룹을 바꿀 때 새 그룹도 든 지식베이스를 빠지는 쪽에서 빼는 규칙을 따른 것이고(화면 리뷰 세션이 읽었다. `src/rag_engine/app/ingest.py`의 `_lock_knowledge_bases`), ADR 0029가 새로 짓는 그룹 옮기는 작업도 이 규칙을 따를지 명세가 정한다.
  - `.scratch/group-kb/plan.md`: ADR 0029의 "명세가 정하는 것"이 이미 적은 것(지식베이스에 그룹을 넣고 빼는 일과 지식베이스 삭제가 도는 색인 작업과 겹칠 때, 완전히 지운 문서의 삭제 기록 행이 그룹을 가리키는 것)은 되풀이하지 않고
  - `GLOSSARY.md`: 색인할 글을 얻지 못한 건너뜀이나 처리하다 오류가 난 실패와는 다른 말이다.

## PR 직전 리뷰

`coderabbit-review` 서브에이전트를 기준 `b0ded0a`로 돌렸다. 브리프에는 밀 주장 일곱을 실었다. 위 목록의 README와 기능 계획에서 `_lock_knowledge_bases`를 근거로 든 두 문장을 하나로 묶었고, README의 "그룹을 바꾸면 저장할 때 문서를 옮긴다(ADR 0029)"는 따로 적지 않고 "나열 밖도 잰다"에 맡겼다. 고치며 바꾼 화면 사이의 숫자(문서 합 3,282, 신규 사업 12건, 그룹별 원천 수)를 일곱째로 더했다.

### 보고

- 실행: `coderabbit review --agent --include-untracked --base-commit b0ded0a`, CodeRabbit CLI 0.7.5, 종료 코드 0, `review_completed`로 끝까지 돌았다. 파일 42개를 봤고 `--dir`로 좁히지 않았으며 `Too many files` 거절도 없었다. `Seat:` 줄은 `Seat: not assigned`, 플랜은 `Free`다.
- 유효·보류: 없음.
- 오탐 둘(둘 다 Minor).
  - `.scratch/group-kb/design/doc-list.dc.html:88`: `pickGroup`이 고른 값만 바꾸고 안내와 목록은 바꾸지 않는다. 서브에이전트의 판정: 신규 사업으로 거른 한 장면을 그린 정적 목업이고 제품 코드가 아니다.
  - `.scratch/group-kb/design/kb-page.dc.html:117`: 청킹 수정 안내의 색인 버전 `1`이 고정값이다. 서브에이전트의 판정: 그 안내를 쓰는 `kb-chunk-edit.dc.html`은 `kb="sales"`로만 부르고 영업 지원의 `ver`가 `1`이라 값이 맞다. 다른 지식베이스로 부르면 어긋나지만 그렇게 부르는 곳이 없다.
- 밀 주장 일곱: 모두 맞다.
  1. `tables.py` 원천 표의 CHECK `push_columns_empty`가 `kind <> 'push' OR (... group_id IS NULL ...)`이라 밀어 넣는 원천은 그룹이 없다.
  2. `_lock_knowledge_bases`는 새 그룹이 든 지식베이스를 `staying`에 넣고 옛 그룹의 지식베이스 가운데 `staying`에 없는 것만 `departing`으로 낸다. README와 기능 계획의 문장이 이 동작과 같다.
  3. 화면 파일의 SVG 안쪽 마크업에서 서로 다른 모양이 15개이고, 10개는 admin과 backup-upgrade 화면에 이미 있으며 5개가 새것이다.
  4. `tok-list.dc.html`에서 범위에 영업 지원이 든 reader 토큰은 support-bot 하나다.
  5. ADR 0029의 "명세가 정하는 것"에 그룹을 넣고 빼는 일·지식베이스 삭제와 도는 색인 작업의 겹침, 삭제 기록 행을 그룹 삭제에서 다루는 법이 있다.
  6. 용어집 풀이의 마지막 문장이 원문과 같다.
  7. 그룹 문서 합 1,240+312+86+528+1,104+12+0 = 3,282가 대시보드와 문서 목록의 머리와 같고, 신규 사업 12건과 지식베이스별 문서 수(전사 지식 1,638, 영업 지원 614)도 맞는다. 그룹별 원천 수는 `groups-m.dc.html`에서 0, 1, 1, 1, 1, 0, 0이다. `group-list.dc.html`은 데이터 배열이 따로 없어 전사 공통, 인사 규정, 법무, 영업 자료의 값을 읽지 못했다고 적었다.

### 판정

- 오탐 둘은 근거를 보고 그대로 둔다. 화면 그림은 확정한 한 장면을 보이는 목업이고, `kb-page`의 청킹 수정 안내는 `kb-chunk-edit.dc.html` 16줄의 `kb="sales"`로만 불리며 `kb-page.dc.html` 166줄에서 영업 지원의 `ver`가 `'1'`인 것을 이 세션이 다시 봤다. 다른 지식베이스로 부르는 화면이 생기면 그때 값을 속성으로 뺀다.
- 서브에이전트가 읽지 못했다고 한 `group-list.dc.html`의 원천 수는 이 세션이 행의 글을 뽑아 봤다. 전사 공통 0, 인사 규정 1, 법무 1, 영업 자료 1, 설계 문서 1, 신규 사업 0으로 `groups-m.dc.html`과 같다.
- 고친 것: 없음. 다시 돌린 명령: 없음(고친 것이 없다).

## PR과 봇 회차

- 일지 커밋(`9867bcd`) 뒤 `origin/dev`(`1a990a7`, PR 189 diag-bundle 화면)를 합쳤다(`8d0c59e`). 겹친 파일은 없었고 `uv run pytest tests/test_plan_status.py`가 13 passed였다. 커밋의 pre-commit에서 ruff 둘이 파이썬 파일이 없어 Skipped라 손으로 돌렸고 둘 다 통과했다.
- PR 191을 열고 `@coderabbitai review`를 달았다. `tools/wait_ci.py`가 종료 1로 끝났다. 머리 `8d0c59e`에서 `web`과 그것을 모으는 `verify`만 빨갰다.
- **흔들린 시험.** `web` 잡의 `pnpm verify`에서 `apps/admin/components/pages/DocumentsPage.test.tsx`의 "제목, 거른 전체 수, 설명, 파일 올리기 단추를 보인다"(120행) 하나가 `Unable to find an element with the text: 1,284`로 빨갰다(1691개 가운데 1개. 실행 49249651538의 로그를 읽었다). 대기열 `documents-page-count-test-races-list-fetch`가 적은 시험과 오류가 같다. 이 PR은 `web/`을 건드리지 않아 실패한 잡만 다시 돌렸고(`gh run rerun 49249651538 --failed`), 그 항목에 6회차를 더했다. 고침 항목이지만 화면 그림 PR은 `web/`의 시험을 고치지 않는다.
- **봇 첫 회차.** claude-review는 지적이 없었다. CodeRabbit은 Minor 하나를 냈다. `GLOSSARY.md` 190행의 "그 그룹을 지식베이스에 넣으면 성공이 된다"가 색인이 실패하는 경우를 빠뜨렸으니 색인이 끝나야 성공이라고 적으라는 것이다. 그대로 둔다. ADR 0029의 "그룹을 넣고 뺀다"도 그룹을 넣은 뒤의 진행을 "수집 중"에서 "성공"으로 적어 용어집 문장이 ADR이 적은 정상 경로와 같다. 색인이 실패하는 갈래는 이미 있는 실패 항목의 몫이고, 작업이 끝나는 차례 같은 구현의 세부는 용어집에 적지 않는다(`.claude/skills/domain-modeling/SKILL.md`). 용어집은 사용자가 승인한 글이기도 하다. 이유는 PR 코멘트에 적었다.
- **봇 둘째 회차.** 회고와 다음을 실은 머리 `d6764ef`에서 검사가 모두 통과했다. claude-review는 지적이 없었고, CodeRabbit은 "Review rate limited"로 끝나 회차로 세지 않는다(`next-session` `merge.md`).
- **병합 직전의 dev 합치기.** 기다리는 사이 PR 190(diag-bundle 명세)이 dev에 병합되어(`00d7da3`) `git merge-base --is-ancestor origin/dev HEAD`가 1이었다. `origin/dev`를 합치자 대기열 두 항목이 충돌했다. 두 PR이 같은 회차 번호를 썼기 때문이고, 아래 "다음"의 형제와 겹침에 푼 방법을 적었다.

## 회고

`retro` 스킬로 돌렸다. 낸 후보는 열이고, 승인 여섯(새 항목 하나, 열린 항목에 회차를 더한 것 다섯), 기각 셋, 일지에만 남기는 것 하나다. 넘긴 것은 없다. 대기열의 만료할 항목은 작업 트리와 `origin/dev` 모두 없었다(`uv run python tools/queue_open_rows.py`, `--ref origin/dev`).

1. **화면 스크립트의 구문 오류.** 승인, 새 항목 `design-screen-script-syntax-check` 1회차. 사건: 여러 개 고르기 부품의 구문 오류를 그린 세션의 읽기 점검이 놓쳤고 셀프 리뷰 명세 축이 `node --check`로 잡았다. 층: 판정 명령이 있어 검사(`tools/run_checks.py`의 `CHECKS`)로 승인했다. 더하는 것이라 다섯 번째에 반영한다. 되돌림: PR 하나.
2. **프롬프트·고른 선택지와 다르게 그린 곳을 일부만 알렸다.** 승인, `ui-design-unreported-divergence` 2회차. 사건: 프롬프트에 없는 셋(1c와 18의 "되돌리기", 1c의 "든 그룹 3", 청킹 전략 도움말)을 README 표 머리와 확정 질문에 적지 않았고, 고른 선택지 설명이 약속한 보관 중인 원천 줄과 프롬프트 1a의 ⋯ 메뉴를 그리지 않았다. 셀프 리뷰 명세 축이 잡았다. 같은 실수의 반복이라 그 항목의 처방(ui-design 6에 대 보기 문장)을 따라 센다.
3. **압축 뒤 세션 기록을 뽑는 스크립트를 새로 썼다.** 승인, `extract-tool-results-after-compaction` 15회차(처음 14회차로 적었다가 PR 190이 먼저 14회차를 더해 병합되어 올렸다. 아래 "다음"의 형제와 겹침). 사건: `ask_dump.py`, `find_brief.py`, `last_artifact.py`를 스크래치에 썼다. 앞의 둘은 `tools/extract_asks.py`의 `asks`·`agents` 모드가 이미 한다. 회차 5 이상이라 chore 배치 조건이다(chore는 기능의 마지막 티켓 뒤에 연다).
4. **인용 대조 경고 가운데 원문 그대로인 사용자 답.** 승인, `check-quotes-verbatim-paste` 18회차(처음 17회차로 적었다가 같은 까닭으로 올렸다). 사건: 첫 커밋의 경고 15건 가운데 8건이 선택 화면의 답과 도구 오류 문구라 원문이 저장소에 없는 것이 맞았고 하나씩 대 봤다.
5. **인용 대조 검사가 화면 파일을 원문으로 읽지 않는다.** 승인, `check-quotes-html-corpus` 2회차. 사건: README 23줄의 청킹 도움말 인용이 `kb-page.dc.html`의 글과 같은데 경고가 났다. 고침이라 횟수를 보지 않고 반영할 항목이고 이 PR은 하네스를 바꾸지 않아 대기열에 둔다.
6. **화면 사이 숫자가 어긋났다**(문서 목록의 3건과 1,284, 토큰 2개, 밀어 넣는 원천까지 센 원천 수). 기각. 셀프 리뷰 명세 축이 커밋 전에 잡아 리뷰가 제 몫을 했고, 그림 사이의 뜻을 대 보는 판단이라 검사로 옮길 수 없다.
7. **확정한 4~13의 링크를 확정 뒤에 바꿨다.** 기각. 사람에게 알리고 README와 캔버스 메모에 적었으며, 셀프 리뷰 뒤 고친 판 전체를 다시 확정받아 잃은 것이 없다.
8. **커밋이 Bash 포그라운드 시간 제한을 넘었다**(화면 파일이 문서가 아니라 전체 pytest 1210초). 기각. 하네스가 배경으로 옮겨 끝까지 돌았고 잃은 것이 없다. pytest를 좁히는 길은 게이트를 느슨하게 하는 것이라 후보로 올리지 않았다. 워크트리 가드와 훅이 막은 셋(복잡한 grep 파이프, `.env`를 빼지 않은 grep, 스크래치패드로 옮기는 `cd`)도 이미 있는 가드가 그 자리에서 막은 것이라 기각에 든다.
9. **PR 188의 시간에 기대는 시험.** 일지에만 남긴다(위 "앞 세션에서 이어받은 사례"). git 조회의 시간 제한을 0.0001초로 줄여 반드시 넘긴다고 가정한 시험이 조회가 그 안에 끝나 빨갰다. 같은 시험이 닫힌 항목 `load-time-assertion-margins`(만료 2026-11-30)의 사례로 이미 적혀 있고, 그 항목이 원인을 재현해 두었다. 부모 프로세스가 git을 띄운 직후 멈추면 git이 먼저 끝나 시간 제한이 걸리지 않는다. 부하에서만 빨간 시간 시험의 종류이고, 사용자가 2026-11-15에 그 종류를 다시 열지 않기로 했으므로 잇지 않고 새 항목도 쓰지 않는다.
10. **PR 191의 CI에서 문서 화면 시험이 흔들렸다.** 승인, `documents-page-count-test-races-list-fetch` 6회차(위 "PR과 봇 회차"). 사건: 화면 코드를 건드리지 않은 PR의 `verify`가 같은 시험으로 빨개져 실패한 잡을 다시 돌렸다. 고침 항목이라 횟수를 보지 않고 반영할 것인데 아직 아무 PR도 반영하지 않았고, 화면 그림 PR은 `web/`을 고치지 않아 대기열에 둔다.

## 다음

- **다음 단계는 명세다.** 시작 프롬프트는 `/to-spec`이다. 기능 계획에 설계 줄이 있고 `spec.md`가 없으며, `design/README.md`에 그릴 화면의 줄이 모두 있다(`next-session` 결정표의 명세 줄). 새 세션이고 모델은 Fable 5.2 / xhigh다. 프론티어의 다른 기능 diag-bundle은 명세 PR(#190)이 병합되어 `spec.md`가 있고 `issues/`가 없으니 다음이 티켓이다.
- **명세가 받을 것.** ADR 0029와 0030의 "명세가 정하는 것", 기능 계획 `.scratch/group-kb/plan.md`의 "설계 PR의 셀프 리뷰(2026-12-13)가 넘긴 것" 둘과 "화면 그림의 셀프 리뷰(2026-12-14)가 넘긴 것" 넷이다. 화면이 시작 프롬프트와 다르게 그린 곳은 `design/README.md` 표 머리의 "프롬프트와 다르게 그린 것"에 있고, 명세가 화면을 따를지 정한다.
- **디자인 시스템에 없는 아이콘 다섯.** layers, library, circle-dashed, circle-off, chevron-down은 화면에 직접 그렸다. 구현 티켓이 `web/packages/ui`의 `Icon`에 더할지 정한다.
- **대기열.** 새 항목 `design-screen-script-syntax-check`(1회차)를 썼고, `ui-design-unreported-divergence`(2회차), `extract-tool-results-after-compaction`(15회차), `check-quotes-verbatim-paste`(18회차), `check-quotes-html-corpus`(2회차), `documents-page-count-test-races-list-fetch`(6회차)에 회차를 더했다. chore는 기능의 마지막 티켓 뒤에 연다(`next-session` 결정표). 마지막 항목은 고침이라 웹 시험을 고치는 PR이 먼저 반영하면 다른 PR의 `verify`가 덜 빨개진다.
- **형제와 겹침.** PR 190(diag-bundle 명세)이 이 PR보다 먼저 dev에 병합됐다(`00d7da3`). 그 PR은 대기열 `check-quotes-verbatim-paste`에 17회차를, `extract-tool-results-after-compaction`에 14회차를 더해 이 브랜치와 같은 번호를 썼다. 병합 직전에 `origin/dev`를 합치며 두 항목이 충돌했고, dev 쪽 줄을 살린 뒤 이 브랜치의 줄을 18회차와 15회차로 올려 붙였다. `.scratch/group-kb/plan.md`는 저절로 합쳐졌다. 워크트리 `glossary-release-number-names`는 `GLOSSARY.md`를 함께 고치므로 나중에 병합하는 쪽에서 글자 충돌이 날 수 있다(`uv run python tools/sibling_overlap.py`의 출력이고 번호 겹침은 없다).
- **PR 봇 다음 회차.** dev를 합친 머리를 푸시한 뒤에 돈다. Critical이나 Major가 없으면 일지를 다시 고치지 않고, 남긴 지적의 이유는 PR 코멘트에 적는다.
- **주 체크아웃 미갱신: 루트는 dev.** 이 워크트리 세션은 병합 뒤 루트를 당기지 않는다(`next-session` `merge.md`의 "워크트리에서 병합할 때" 4). 다음 세션이 워크트리에 들어가기 전에 `tidy-checkouts`를 돈다.
