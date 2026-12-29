# api-port-and-reader-token 03: 백업을 복원하면 새 토큰이 사라진다는 것과 다시 만드는 법을 그 자리에서 알린다 · 2026-12-29

- 이 세션은 open-session 이 보낸 꼴이 아니라 사람이 손으로 열어 지시문을 붙여 넣은 클라우드 세션이다(첫 줄이 시작 프롬프트가 아니라 `다음 작업:` 줄이다). 세션 정보의 `origin`이 `desktop_app`이고 부모 세션이 없다(`get_session`). 앞 세션의 open-session 이 열지 못했는지 쓰이지 않았는지는 모른다(`tools/hook_prompt_directive.py`의 "손으로 연 세션").

티켓은 `.scratch/api-port-and-reader-token/issues/03-say-tokens-are-gone-after-restore.md`, 브랜치는 `feature/03-say-tokens-are-gone-after-restore`(`origin/dev`의 `3ac91926`에서 땄다). 요청 범위는 PR과 병합까지이고, 헌법과 용어집의 글은 고치기 전에 사용자에게 보이고 승인받는다. 이 티켓은 둘 다 고치지 않는다. 시각은 한국 시각이다.

## 한 일

- 구현 전에 단언을 더해 실패를 봤다. `tests/test_backup_restore_command.py`는 "확인할 것"의 4번 줄이 없어 1 failed, `BackupsPage.test.tsx`는 넷째 항목의 글이 옛것이라 1 failed, 33 passed였다.
- 복원 명령의 4번과 5번, 백업 화면 "복원한 뒤 할 일"의 넷째를 명세 "백업을 복원한 뒤"의 글로 고쳤다.
- 설치 안내: 16절의 4번에 사라진다는 것과 명령을 더했고, 14절의 두 되돌리는 길에 각각 한 문단을 더했고, "확인할 것"이 16절과 "같습니다"라고 적은 문장을 다를 수 있다는 말로 고쳤다. 안내가 드는 릴리스 번호는 태그 `v0.1.0-rc.1`~`rc.6`을 `git grep`으로 대 봤다. 여섯 모두 `create-reader-token`이 없고 `"/tokens"` 경로는 있다.

## 비교용 사진

- 클라우드 컨테이너에서 세션 시작 훅이 띄운 Docker 데몬으로 돌렸다.
- 다시 찍기 전에 `pnpm -C web visual:admin -g "organisms-backupsview--"`를 돌렸다. 26개 가운데 `restore-open`과 `restore-without-backup`의 4개(폭 둘)만 실패하고 22개가 통과해, 이 컨테이너가 정답 사진을 그대로 다시 그리는 것으로 봤다.
- `pnpm -C web visual:admin:update -g "organisms-backupsview--restore-open|organisms-backupsview--restore-without-backup"`가 4 passed였고 바뀐 사진은 여덟 장이다(`git status --porcelain`). 네 장(`restore-open`의 320·1280 밝은 것, `restore-without-backup`의 320·1280 어두운 것)을 열어 더한 두 문장이 잘리지 않은 것을 봤다.

## 셀프 리뷰 (커밋 전)

범위: base `3ac91926f89199fb1acc33dcdbe6da26782ef932`, 커밋 0개, 고친 파일 6개(리뷰를 부를 때. 정답 사진은 그 뒤에 다시 찍었다), 미추적 1개(이 일지).

### 표준 축 (Critical 0, Major 0, Minor 0, Nit 4)

1. Nit. 이 일지의 옛 번호 인용 "(대기열 72)"은 대기열 폴더로 풀리지 않는다. 고쳤다. 그 말이 나온 자리(`tools/hook_prompt_directive.py`)를 가리킨다.
2. Nit. "사람이 손으로 열었다"의 근거가 첫 줄 모양뿐이다. 고쳤다. `get_session`의 `origin`과 부모 세션 없음을 더했다.
3. Nit. 설치 안내의 "관리자 페이지나 관리 API"에서 `0.1.0-rc.1`, `rc.2`에는 관리자 페이지가 없다. 남겼다. "이나"라 거짓이 아니고, 관리 API의 길이 함께 있다.
4. Nit. 새 단언을 더한 시험의 이름이 토큰 안내와 서명 키 안내를 드러내지 않는다. 남겼다. 티켓은 그 파일에 단언을 더하라고 하고, 시험을 따로 만들면 진짜 도구로 백업과 복원을 한 번 더 돌아야 한다.

성립했다고 보고된 것: 태그 `rc.1`~`rc.6`의 `src`에 `create-reader-token`이 없음, "그려 둔 보드에 없다"(`bk.dc.html`, `bk-m.dc.html`), 볼륨 길이 복원 명령을 치지 않음, "서버는 멈춰 있어"(코드를 읽었고 실행하지 않았다고 했다).

### 명세 축 (Critical 0, Major 0, Minor 0, Nit 1)

빠진 요구와 요청하지 않은 동작은 없다고 했다. 4번, 5번, 화면 넷째의 글이 명세와 글자까지 같은 것을 코드로 비교했고, `rc.4`~`rc.6`의 복원 명령이 옛 4번, 5번을 찍는 것을 확인했다고 했다.

1. Nit. `0.1.0-rc.1`, `rc.2`에는 관리자 페이지가 없어 볼륨 되돌리기 문단의 "관리자 페이지나 관리 API" 가운데 관리 API만 된다(표준 축 3과 같다). 남겼다. 명세의 글을 따랐고 "이나"라 막히지 않는다.

판정 뒤에 제품의 글과 시험은 더 고치지 않았다.

## 확인 (커밋 전)

- `tests/test_backup_restore_command.py` 23 passed, `tests/tools/test_deploy_guide.py` 14 passed(안내의 문장 하나를 다듬기 전), `BackupsPage.test.tsx` 34 passed.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`가 0으로 끝났다.
- `uv run python tools/sibling_overlap.py`는 0이었다. 설치 안내를 PR 305와 PR 312도 고친다(번호 겹침 없음).
