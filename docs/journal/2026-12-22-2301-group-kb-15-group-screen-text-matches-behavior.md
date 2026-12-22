# group-kb 15: 그룹 화면의 안내 글 둘과 조각 저장소 설명 글을 지금 동작에 맞췄다 · 2026-12-22

`group-kb` 기능의 고침 티켓(`.scratch/group-kb/issues/15-group-screen-text-matches-behavior.md`)을 한 세션의 기록이다. 사용자가 지시문 없이 연 클라우드 세션에서 사실과 어긋난 글 셋을 고치라고 했다. 브랜치는 `feature/15-group-screen-text-matches-behavior`이고 기준은 `origin/dev`(`5bf1c0d0`)다. 동작은 바꾸지 않고 글만 고쳤다.

## 한 일

- 그룹 화면(`web/apps/admin/components/organisms/GroupDetailView.tsx`): "원천의 그룹은 원천 설정에서 바꿉니다."를 "원천의 그룹은 원천을 만들 때 정하고, 만든 뒤에는 바꿀 수 없습니다."로 바꿨다.
- 삭제 거부 창(`web/apps/admin/components/organisms/GroupDialogs.tsx`의 `GroupDeniedDialog`): "문서를 다른 그룹으로 옮기거나 삭제해 그룹을 비운 뒤 삭제하세요."를 "문서와 원천을 삭제해 그룹을 비운 뒤 삭제하세요."로 바꿨다.
- 조각 저장소 포트(`src/rag_engine/domain/ports.py`의 `update_chunk_copies`): 깨진 설명 글을 "복사 칸(그룹, 갱신일, 시행일, 접근 그룹)을 문서 행의 지금 값으로 고친다. 삭제 보관함은 복구가 문서 행의 값으로 다시 쓰므로 건드리지 않는다."로 바로잡았다.
- 11번 티켓(`.scratch/group-kb/issues/11-move-source-group.md`)의 `## Comments`에 그 티켓이 두 화면 글을 다시 맞춘다고 적었다.

## 사진 비교와 검증

- 사진 비교는 이 클라우드 컨테이너에서 Docker 데몬을 손으로 띄워(`dockerd`) 돌렸다. 고친 뒤의 전체 비교(`pnpm -C web visual:admin`)는 742개 가운데 724개가 통과하고 18개가 실패했다(22.0분). 실패한 것은 `organisms-groupdetailview--`의 일곱 스토리(`default`, `default-group`, `edited`, `name-taken`, `not-in-any-knowledge-base`, `save-failed`, `saving`)와 `organisms-groupdialogs--`의 두 스토리(`denied`, `denied-documents-only`)가 폭 둘(1280, 320)에서 난 것이다. 그 밖의 사진이 모두 정답과 같아, 이 컨테이너가 정답 사진을 그대로 다시 그리는 것으로 봤다.
- `pnpm -C web visual:admin:update -g "organisms-groupdetailview|organisms-groupdialogs--denied"`로 정답 사진 36장(스토리 9개, 폭 둘, 밝은·어두운 모드)을 다시 만들었고, 같은 `-g`로 다시 돌린 비교가 20개 모두 통과했다(39.3초). 새 사진 둘(`organisms-groupdetailview--default-1280-light.png`, `organisms-groupdialogs--denied-320-light.png`)을 열어 바뀐 글이 그려진 것을 눈으로 봤다.
- 손으로 친 검증: `uv run ruff check .`, `uv run ruff format --check .`(1602개), `uv run pyright`(오류 0)가 통과했다. `pnpm -C web verify`는 주석을 더한 뒤 다시 돌려 통과했다(시험 파일 72개, 시험 2062개). 이 컨테이너의 기본 Node가 22라 `PATH`에 `/opt/node24/bin`을 앞세워 Node 24로 돌렸다.
- 이 클론에는 커밋 훅이 깔려 있지 않아 `uv run pre-commit install`을 쳤다.

## 갈린 곳

- 두 화면 글은 화면 그림(`.scratch/group-kb/design/group.dc.html`, `group-delete-denied.dc.html`)의 글과 글자가 같았다(`git grep`으로 찾았다). 그 그림 묶음은 원천의 그룹을 바꾸는 화면(`src-settings.dc.html`, `src-group-confirm.dc.html`)까지 그린 것이라, 두 글은 11번 티켓이 끝난 뒤의 모습을 적은 것으로 보인다(어림이다). 11번 티켓이 아직 시작 전이라 지금 동작에 맞게 고치고, 되돌릴 자리를 11번 티켓에 적었다. 화면 그림 폴더의 파일과 `screens-prompt.md`는 디자인 아티팩트에서 옮긴 사본과 그 시작 프롬프트라 고치지 않았다. 명세 "화면 그림과 이 명세"가 그 그림을 화면 문구의 원천으로 정했으므로, 두 글이 그림과 일부러 다르다는 것을 두 부품의 머리 주석에 적었다(명세 축의 지적). ADR 0029의 "다른 그룹으로 옮기거나"는 고르지 않은 안을 적은 줄이고 틀린 안내가 아니라 그대로 두었다.
- 삭제 거부 창의 글은 사용자가 든 기본안("옮기거나"를 빼고 삭제만 안내한다)에서 "문서를"을 "문서와 원천을"로 넓혔다. 화면의 문서 지우기는 파일 올리기와 수집 API로 들어온 문서에만 있고(`web/apps/admin/components/organisms/DeleteDocumentDialog.tsx`를 읽었다. 읽은 커밋 `5bf1c0d0`), 서버 폴더에서 가져온 문서를 화면에서 비우는 길은 원천 삭제이기 때문이다.
- 단위 시험은 두 글을 글자 그대로 대 보지 않았다(`web/apps`, `web/packages`, `tests`를 두 글의 토막으로 grep했다). 사진 비교의 정답 사진은 두 글을 담고 있어 다시 만들었다.

## 셀프 리뷰 (커밋 전)

범위: base `5bf1c0d0ca1b7844da2ace403914ae4a19fa17e6`, 커밋 0개, 고친 파일 4개, 미추적 2개(15번 티켓, 이 일지). 사진 비교의 정답 사진은 리뷰 뒤에 다시 만들어 범위 밖이다.

### 표준 축

Major 2건, Nit 1건, 냄새 없음.

- [Major] "옮기는 길이 없다"는 전제가 틀렸다. ADR 0029 "이번에 짓지 않는 것"이 "올린 문서는 같은 파일을 다른 그룹으로 다시 올리면 옮겨지고(지금 수집의 동작이다)"라고 적고, 화면의 파일 올리기 창에서 그룹을 골라 같은 이름의 파일을 올리면 그 길을 탄다. 15번 티켓의 "화면과 관리 API에 문서를 다른 그룹으로 옮기는 동작이 없다"는 화면 쪽이 거짓이고, 삭제 거부 창의 새 글은 유효한 길을 지우고 삭제만 시킨다(삭제한 문서는 보관 기간이 끝날 때까지 그룹에 남지만 다시 올려 옮기면 기다리지 않는다).
- [Major] 15번 티켓 초안의 닫힌 주장(같은 내용의 문서를 다른 그룹으로 다시 수집하는 것뿐이라고 적었다)이 거짓이다. 리뷰어가 가짜 포트로 `_amend`를 불렀더니 내용이 달라도 그룹이 옮겨졌다고 보고했고, `tests/app/test_ingest_group_requeue.py`가 그 경우를 다루며, 지운 문서의 복구(`_restore`)도 요청의 그룹을 쓴다.
- [Nit] 15번 티켓의 "화면에서 할 수 있는 삭제는 둘이다"는 그룹, 지식베이스, 백업 삭제도 있어 넓다.
- 맞다고 보고된 것: 원천의 그룹은 만든 뒤 바꿀 수 없다(`UpdateSourceRequest`에 `group`, `group_id`를 넣으면 거부됐고 관리 명령에도 길이 없다). `update_chunk_copies` 설명 글의 칸 넷과 삭제 보관함 문장. 11번 `## Comments`의 따옴표 넷과 15번의 화면 글 인용. 살아 있는 화면 글에 옛 말 둘의 잔존 없음.

판정과 반영:

- [Major 1, 일부 반영] 15번 티켓과 11번 `## Comments`의 사실 문장을 고쳤다. 본 세션이 ADR 0029의 그 줄과 `src/rag_engine/app/ingest.py`의 `_restore`, `_update_content`를 직접 읽어 지적이 맞는 것을 봤다(읽은 커밋 `5bf1c0d0`). 새로 쓴 문장은 셋이다. "화면과 관리 API에 문서를 골라 다른 그룹으로 옮기는 단추나 경로가 없다", "`_amend`에서 내용이 같은 수집, 내용이 바뀐 수집(`_update_content`), 임시 삭제한 문서를 되살리는 수집(`_restore`)이 모두 요청의 그룹을 쓴다", "파일 올리기 창에서 같은 이름의 파일을 다른 그룹으로 다시 올리면 이 길을 탄다". 삭제 거부 창의 글은 바꾸지 않았다. 사용자가 요청에서 문구가 애매하면 "옮기거나"를 빼고 삭제만 안내하는 쪽을 기본으로 하라고 정했기 때문이다. 다시 올려 옮기는 길을 글에 살릴지는 보고에서 사용자에게 알린다.
- [Major 2, 반영] 두 티켓의 "같은 내용 … 뿐"을 걷고 위 문장으로 바꿨다.
- [Nit, 반영] "그룹에 남은 문서와 원천을 화면에서 없애는 길은"으로 좁혔다.

### 명세 축

빠진 요구 없음, 요구 밖의 동작 변경 없음, 어긋난 것 3건(모두 Minor).

- 요구 넷은 모두 들어 있다고 봤다. 삭제 거부 창에 "와 원천"을 더한 것도 요구와 맞다고 봤다(가져오는 원천이 남으면 그룹이 비지 않고 그 원천의 그룹은 바꿀 수 없어 원천을 지워야 한다. `src/rag_engine/app/admin_groups.py`의 `delete_group`).
- [Minor] 15번 티켓 초안의 닫힌 주장(같은 원천, 같은 키, 같은 내용의 문서를 다른 그룹으로 다시 수집하는 것뿐이라고 적었다)이 틀렸다. 리뷰어가 `_amend`를 가짜 작업 단위로 불러, 내용이 다른 수집(`updated`), 임시 삭제한 문서의 수집(`restored`), 삭제 기록 행(`created`)도 문서 행의 그룹을 새 그룹으로 쓴다고 보고했다. 그룹 삭제도 삭제 기록 행을 기본 그룹으로 옮긴다(`move_purged_documents`).
- [Minor] "화면과 관리 API에 문서를 다른 그룹으로 옮기는 동작이 없다"는 화면 쪽이 넓다. 없는 것은 옮기는 단추다(ADR 0029, 파일 올리기 창은 키를 파일 이름, 원천을 `upload`로 보낸다). 새 창 글은 사용자의 기본안 그대로라 요구와 어긋나지 않지만 사용자에게 알리길 권했다.
- [Minor] 화면 그림 폴더를 "기록"이라 한 까닭이 명세와 어긋난다. 명세 "화면 그림과 이 명세"가 "확정한 화면 그림(…)이 화면의 배치와 문구의 원천이다"와 "그림과 다르게 정한 것은 없다"를 적는다. 그림 파일을 그대로 두는 결론은 맞지만 두 글이 원천과 일부러 다르다는 표시가 11번 `## Comments`뿐이라, 보드와 다른 점을 부품 머리 주석에 적는 선례(`SourceMenu.tsx`, `SourceCreateForm.tsx`)대로 두 부품에 한 줄을 달기를 권했다. ADR 0029의 줄을 두는 까닭도 "기록"이 아니라 틀린 안내가 아니어서다.
- 맞다고 보고된 것: 두 티켓의 따옴표 인용과 화면 그림의 글자, `UpdateSourceRequest`에 `group`을 넣으면 `extra_forbidden`, `update_chunk_copies` 설명 글의 두 문장(가짜 연결로 보낸 SQL을 잡았다고 했다), 같은 뜻의 틀린 안내가 화면 부품, `messages.ts`, README, 설치 안내, 릴리스 노트에 없음. 두 글을 글자 그대로 대는 단위 시험, e2e, 스토리 없음.
- 못 잰 것: pytest(시험 PostgreSQL을 띄우지 않았다).

판정과 반영:

- [첫째와 둘째, 반영] 표준 축의 Major 둘과 같은 지적이라 위에서 고친 문장으로 닫았다. 새 문장은 "뿐이다"로 닫지 않는다.
- [셋째, 반영] 명세 124줄을 직접 읽어 지적이 맞는 것을 봤다. 두 부품의 머리 주석에 그림과 다른 점을 적었다. `GroupDetailView.tsx`에는 "문서와 원천 절 아래의 안내 글은 그려 둔 보드와 다르다. 보드는 원천의 그룹을 원천 설정에서 바꾼다고 적는데, 그 길은 티켓 11이 열기 전이라 지금 동작(원천을 만들 때 정하고 만든 뒤에는 바꿀 수 없다)을 적는다(티켓 15)."를, `GroupDialogs.tsx`에는 "삭제 거부 창의 본문은 그려 둔 보드와 다르다. 보드는 삭제와 함께 문서를 다른 그룹으로 보내는 길도 안내하는데, 화면에 문서를 골라 그룹을 바꾸는 단추가 없어 삭제만 안내한다(티켓 15)."를 더했다. 15번 티켓의 까닭과 이 일지의 "갈린 곳"도 고쳤다. 명세의 "그림과 다르게 정한 것은 없다"는 고치지 않았다. 명세를 고치는 일은 이 티켓의 범위 밖이고, 두 글은 11번 티켓이 다시 맞춘다(그 티켓의 `## Comments`).

## PR 직전 리뷰

CodeRabbit CLI는 이 컨테이너에 깔려 있지 않아(`coderabbit` 명령이 없다) 돌지 못했다. 대신 `bug-perf-review` 서브에이전트(버그·성능)와 내장 `/security-review`(보안)를 돌린다. 보안 축은 커밋한 뒤에 돌려 이 일지의 다음 커밋에 옮긴다.

### 버그·성능 축 (`bug-perf-review`)

범위: 기준 `5bf1c0d0ca1b7844da2ace403914ae4a19fa17e6`, 파일 42개(글 6개, 정답 사진 36장, 미추적 없음). 첫 커밋 시도의 훅이 도는 동안 스테이지한 변경을 보게 했다. 이슈 없음(총 0건. 유효 0, 오탐 0, 보류 0). 리뷰어는 함수를 부르지 않고 코드를 읽어 판정했고 pytest는 띄우지 않았다고 보고했다.

- 맞다고 보고된 것: `UpdateSourceRequest`는 `extra="forbid"`이고 그룹 칸이 없으며 `update_pull_source`는 설정과 제외 패턴만 쓰고, `add_source`는 이름이 겹치면 원천의 그룹을 덮어쓰지 않는다. 관리 API의 문서 쓰기 경로는 `restore`와 `reingest`다. `src/rag_engine/app/ingest.py`의 `_refresh_metadata`, `_update_content`, `_restore`가 요청의 그룹(`upload.group_id`)을 쓴다. `uploadDocument`는 키를 파일 이름으로, 원천을 `upload`로 보낸다(ADR 0029 72줄도 같다). `DocumentTable.tsx`는 `push` 원천의 문서에만 지우기 단추를 낸다. 두 부품 머리 주석이 말하는 화면 그림의 글(`group.dc.html` 57줄, `group-delete-denied.dc.html` 21줄)이 실제 그림의 글과 같다. 두 티켓의 인용이 화면 글, 그림 글과 같고 11번 티켓의 수용 기준에는 문서를 골라 옮기는 단추가 없다. 정답 사진 36장(`organisms-groupdetailview--`의 일곱 스토리 28장, `organisms-groupdialogs--`의 두 스토리 8장)이 diff와 맞다.
- 조건부로 맞다고 보고된 것: 삭제 거부 창의 새 글대로 문서와 원천을 삭제해도, 임시 삭제한 문서와 보관 중인 원천이 남는 동안은 `delete_group`이 거부한다(`src/rag_engine/app/admin_groups.py` 97~105줄, ADR 0029 13줄). 창의 남은 것 목록이 그 두 줄에 보관 기간이 끝나는 날을 보인다(`GroupDialogs.tsx` 190~243줄). 옛 글에도 같은 조건이 있어 이 변경이 만든 문제는 아니라고 했다.
- 대 보지 못했다고 한 것: 전체 사진 비교의 수(742개 가운데 724개 통과, 18개 실패, 22.0분)는 로그가 저장소 밖에 있어 대 보지 못했다. 수끼리는 맞는다고 했다(724+18=742).

판정: 고칠 것이 없다. 조건부 지적은 창이 이미 보관 기간을 따로 알리고 있고 옛 글과 조건이 같아 글을 더 바꾸지 않았다.

## 커밋

- 첫 커밋 시도는 커밋 훅의 검사 러너에서 막혔다. 러너의 다른 검사(`lint-imports`, `pyright`, `web`, `check-ticket`, `check-notes` 등)는 통과했고 pytest가 8767개 가운데 8766개 통과, 1개 실패였다(25분 55초). 실패한 것은 `tests/tools/test_rewrap_comments.py::test_고쳐_쓰지_못하면_2로_알리고_다음_파일로_간다`이고, 이 브랜치는 `tools/`와 `tests/`를 고치지 않았다(`git diff --cached --stat -- tools tests`가 비었다).
- 까닭은 이 클라우드 컨테이너가 root로 도는 것이다. 그 시험은 파일을 읽기 전용으로 바꾼 뒤 도구가 그 파일을 고쳐 쓰지 못하는 것을 기대하는데, root는 읽기 전용 파일에도 쓴다. 그 시험 하나를 root 그대로 돌리면 실패했고, root의 파일 권한 무시 능력 둘(`CAP_DAC_OVERRIDE`, `CAP_DAC_READ_SEARCH`)만 뺀 채(`setpriv --bounding-set=-dac_override,-dac_read_search --inh-caps=-dac_override,-dac_read_search`) 돌리면 통과했다(손으로 한 번씩 봤다).
- 그래서 둘째 커밋은 검사를 건너뛰지 않고, 같은 능력을 뺀 채 `git commit`을 돌려 훅의 검사 전체를 다시 돌린다. 결과는 이 일지의 다음 커밋에 적는다.
- 첫 시도의 인용 대조 경고 1건(이 일지가 고치기 전의 티켓 문장을 따옴표로 옮긴 줄)은 따옴표를 떼어 고쳤다.

## 다음

- 삭제 거부 창의 글에 같은 파일을 다른 그룹으로 다시 올려 옮기는 길을 살릴지는 사용자가 정한다. 지금 글은 사용자가 정한 기본(삭제만 안내)이다.
- 11번 티켓(`.scratch/group-kb/issues/11-move-source-group.md`)이 두 화면 글과 정답 사진을 다시 맞춘다(그 티켓의 `## Comments`). 그 티켓이 다음 차례인 것은 앞 일지 `2026-12-22-2042-default-models-5-6.md`의 "다음"이 적는다.
