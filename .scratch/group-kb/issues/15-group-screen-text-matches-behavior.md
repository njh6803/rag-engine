# 15: 그룹 화면의 안내 글 둘과 조각 저장소 설명 글을 지금 동작에 맞춘다

**What to build:** 운영자가 그룹 화면과 그룹 삭제 거부 창에서 지금 화면으로 할 수 있는 일만 안내받는다. 지금 그룹 화면은 "원천의 그룹은 원천 설정에서 바꿉니다"라고 적는데 원천의 그룹은 만든 뒤에 바꿀 수 없고, 삭제 거부 창은 "문서를 다른 그룹으로 옮기거나"라고 적는데 화면과 관리 API에 문서를 골라 다른 그룹으로 옮기는 단추나 경로가 없다. 문서 하나의 그룹은 같은 원천, 같은 키의 문서를 다른 그룹으로 다시 수집할 때 바뀐다. `src/rag_engine/app/ingest.py`의 `_amend`에서 내용이 같은 수집, 내용이 바뀐 수집(`_update_content`), 임시 삭제한 문서를 되살리는 수집(`_restore`)이 모두 요청의 그룹을 쓴다(코드를 읽었다. 읽은 커밋 `5bf1c0d`). 화면에서는 파일 올리기 창에서 같은 이름의 파일을 다른 그룹으로 다시 올리면 이 길을 탄다(`web/apps/admin/api/documents/index.ts`의 `uploadDocument`가 원천 `upload`, 키는 파일 이름으로 보낸다. ADR 0029 "이번에 짓지 않는 것"의 "문서 하나의 그룹을 화면에서 옮기는 단추" 줄도 그렇게 적는다). 이 글을 어떻게 고칠지는 사용자가 "옮기거나"를 빼고 삭제만 안내하는 쪽을 기본으로 정했다. 두 글은 화면 그림(`design/group.dc.html`, `design/group-delete-denied.dc.html`)의 글과 글자가 같다. 그 그림 묶음은 원천의 그룹을 바꾸는 화면(`design/src-settings.dc.html`, `design/src-group-confirm.dc.html`)까지 함께 그린 것이라, 두 글은 11번 티켓(가져오는 원천의 그룹 바꾸기)이 끝난 뒤의 모습을 적은 것으로 보인다(어림이다). 11번 티켓은 아직 시작 전이라 그때까지 화면이 없는 길을 안내한다. 함께, 조각 저장소 포트 `update_chunk_copies`의 깨진 설명 글(낱말이 빠지고 한 낱말이 두 번 나온다)을 바로잡는다. 동작은 바꾸지 않고 글만 고친다.

**Blocked by:** 없음

**Status:** done

- [x] 그룹 화면(`web/apps/admin/components/organisms/GroupDetailView.tsx`)의 "원천의 그룹은 원천 설정에서 바꿉니다."를 원천의 그룹은 원천을 만들 때 정하고 만든 뒤에는 바꿀 수 없다는 글로 바꾼다. 근거는 원천 설정 화면의 그룹 칸 안내 "만든 뒤에는 바꿀 수 없습니다"(`web/apps/admin/components/organisms/SourceSettingsForm.tsx`)와 원천을 고치는 요청 모델이 그룹을 받지 않는 것(`src/rag_engine/server/admin_source_models.py`의 `UpdateSourceRequest`)이다(코드를 읽었다. 읽은 커밋 `5bf1c0d`).
- [x] 삭제 거부 창(`web/apps/admin/components/organisms/GroupDialogs.tsx`의 `GroupDeniedDialog`)의 글에서 "다른 그룹으로 옮기거나"를 빼고 삭제만 안내한다. 그룹에 남은 문서와 원천을 화면에서 없애는 길은 문서 목록의 지우기(파일 올리기와 수집 API로 들어온 문서에만 있다. `web/apps/admin/components/organisms/DeleteDocumentDialog.tsx`)와 원천 삭제다(같은 커밋에서 코드를 읽었다). 서버 폴더에서 가져온 문서는 화면에서 하나씩 지울 수 없어, 글은 문서와 원천을 함께 든다.
- [x] `src/rag_engine/domain/ports.py`의 `update_chunk_copies` 설명 글을 "복사 칸(그룹, 갱신일, 시행일, 접근 그룹)을 문서 행의 지금 값으로 고친다. 삭제 보관함은 복구가 문서 행의 값으로 다시 쓰므로 건드리지 않는다."가 되게 고친다.
- [x] 같은 틀린 안내가 다른 화면 글이나 살아 있는 문서에 남았는지 저장소 루트에서 `git grep --untracked -n -F`로 `원천 설정에서 바꿉니다`와 `다른 그룹으로 옮기`를 찾아 본다. 화면 그림 폴더(`design/`)의 파일은 고치지 않는다. 디자인 아티팩트에서 옮긴 사본이고, 기능이 다 지어진 뒤의 모습을 그린 것으로 보이기 때문이다(어림이다). 명세 "화면 그림과 이 명세"가 그 그림을 화면 문구의 원천으로 정했으므로, 두 글이 그림과 일부러 다르다는 것을 두 부품의 머리 주석에 적는다.
- [x] 두 글을 담은 사진 비교의 정답 사진(`web/apps/admin/visual/snapshots/`)을 다시 만든다. 단위 시험이 두 글을 글자 그대로 대 보면 함께 고친다.
- [x] 11번 티켓(`11-move-source-group.md`)의 `## Comments`에, 그 티켓이 원천의 그룹을 바꾸는 길을 열 때 이 티켓이 고친 두 글을 다시 맞춘다고 적는다.
- [x] 린트·서식(`uv run ruff check .`, `uv run ruff format --check .`), 타입 검사(`uv run pyright`), 웹 검사(`pnpm -C web verify`)가 초록이다.
