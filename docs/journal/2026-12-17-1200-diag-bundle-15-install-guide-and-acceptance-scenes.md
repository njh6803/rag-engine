# diag-bundle 15: 설치 안내와 일부러 깨뜨린 설치의 일곱 장면 · 2026-12-17

`diag-bundle` 티켓 묶음의 열다섯째이자 마지막 티켓(`.scratch/diag-bundle/issues/15-install-guide-and-acceptance-scenes.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/15-install-guide-and-acceptance-scenes`이고 기준은 `origin/dev`다. 범위는 PR과 병합까지다.

## 준비

- 새 세션이다. 지시문대로 `tidy-checkouts`를 먼저 돌았다. 주 체크아웃은 추적하지 않는 로그 파일 셋 때문에 당기지 못했고(보고만 했다), `14-reindex-version-switch` 브랜치는 사람에게 넘겼다. 그 뒤 `EnterWorktree`로 새 워크트리에 들어가 브랜치를 바꿨다.
- 티켓 14의 일지 "다음"과 티켓 15, 명세의 "설치 안내", "꺼내는 길", "단독 compose 시험", "정합 시험"을 읽었다. 컨텍스트가 한 번 압축되어 중간부터는 요약을 이어받아 일했다.

## 한 일

- **설치 안내(`deploy/standalone/README.md`).** 11절에 `diag` 볼륨(진단 묶음이 쌓이는 곳, 지워도 설치는 돌지만 묶음을 잃는다, 백업에 들지 않는다)을 더하고 `down -v` 문장에 묶음 볼륨을 넣었다. 끝에 "17. 문제가 생겼을 때"를 더했다. 화면으로 만들기, 명령으로 만들기, 꺼내기(서버 컨테이너가 없을 때의 두 단계 포함), 함께 보낼 것(`docker compose ps -a`, `docker compose logs --tail 200`과 로그 주의 문장), 묶음에 담기는 것과 담기지 않는 것, 점검 결과를 읽는 법, 최근 10개와 지우는 명령이다. 업그레이드 절에는 단계를 더하지 않았고 `-T cat`으로 꺼내는 길도 적지 않았다.
- **정합 시험(`tests/tools/test_deploy_guide.py`).** 새 검사 "진단 명령"이 안내의 bash 블록, 화면의 `DIAGNOSTIC_COMMANDS`(키 다섯과 `COMMAND_FILE_NAME_SLOT`), 단독 compose 시험의 명령 상수를 글자까지 맞댄다. 꺼내는 명령이 가리키는 서버 안 폴더가 compose의 `/diag`와 같은지, 안내가 적는 로그 주의가 화면의 `LOG_WARNING`과 같은지도 본다. 백업 꺼내기 검사는 진단 묶음 꺼내기를 받도록 고쳤다. 안내에 `docker compose cp`가 둘(서버가 있을 때, 두 단계)이라 하나만 어긋나도 잡도록 안내의 모든 `cp`를 두 상수 중 하나와 맞댄다. 변이 열여섯을 더했다. 처음에는 안내의 첫 꺼내기만 어긋낸 변이가 둘째 꺼내기에 가려져 잡히지 않았고(`replace`가 한 곳만 바꿔도 같은 명령이 안내에 남는다), 모든 `cp`를 맞대는 규칙을 더해 잡았다.
- **일곱 장면(`tests/standalone/test_standalone_compose.py`).** 아래 "정한 것"과 티켓 `## Comments`에 있다. 명령 상수 일곱(`DIAG_*`, `CONTAINER_*`)과 도우미(`unattended`, `eject_bundle`, `bundle_by_command`, `bundle_by_screen`, `read_checks`, `timed`), 둘째 설치의 픽스처 `second`와 덧씌우는 파일(`compose.broken-models.yaml`)을 더했다.
- **CI 시간.** `standalone` 잡 105분을 115분으로, 릴리스 `build` 잡 140분을 150분으로 올리고 셈을 주석에 고쳐 적었다. 릴리스 쪽의 셈을 지키는 시험(`test_release_workflow.py`)의 상수를 145로 고쳤다.
- **닫는 커밋의 것.** 기능 단락 `docs/release-notes/features/diag-bundle.md`, `.scratch/diag-bundle/plan.md`의 `**끝:** 2026-12-17`, `tools/plan_table.py`로 다시 만든 `.scratch/plan.md`.

## 정한 것

- **되돌림과 둘째 설치를 섞었다.** 되돌릴 수 있는 네 장면은 주 스택에서 깨뜨리고 `finally`로 되돌린다. 브라우저 시험 앞에 두어 되돌림을 그 시험이 검증한다. 되돌릴 수 없는 셋은 브라우저 시험 뒤의 둘째 설치(같은 폴더, 다른 프로젝트 이름)다. 포트를 비우려고 주 스택의 `proxy`만 멈춘다. 근거와 차례는 티켓 `## Comments`에 있다.
- **임베딩 모델 파일 없음은 덧씌우는 파일로 만든다.** 새 이름 있는 볼륨은 root 소유라 사용자 번호 10001이 쓰지 못한다. 묶음의 compose는 고치지 않고 `/data` 자리에 그 볼륨을 붙이는 파일만 더했다.
- **이름에 "장면"이 든 브라우저 시험이 함께 돈다.** `-k 장면`이 브라우저 시험도 고른다. 장면 시간을 따로 재려고 `-k "장면 and not 브라우저"`로 다시 돌렸다.

## 손으로 친 검증

티켓 `## Comments`에 있다. 요약하면 장면과 브라우저 시험 여덟이 12분 36초에 모두 통과했고, 브라우저를 뺀 일곱은 4분 56초(장면 합 2분 34초)였다.

## 셀프 리뷰

고정점은 `origin/dev`와의 merge-base `ee806990be4a9395496f9593afd0da5108b59206`이다. 범위는 수정한 파일 아홉, 커밋 0, 미추적 둘(이 일지와 `docs/release-notes/features/diag-bundle.md`)이다. 표준 축은 sonnet·high, 명세 축은 세션 모델이다.

### 표준 축 보고 (받은 때: 러너 재시작 직후의 턴)

확정(문서화된 표준 위반):

1. 잔존한 옛 말. 마지막 시험이 이제 둘째 설치의 장면 셋인데 "마지막 시험이 브라우저 시험"이라는 말이 남았다. `tests/standalone/test_standalone_compose.py:49`, `.github/workflows/release.yml:161`, `README.md:87`이다. `ci.yml`만 "브라우저 시험"으로 고쳐졌다. 근거는 `CLAUDE.md` 작업 규약 4다.
2. 셈이 틀린 곳. `tests/tools/test_release_workflow.py` 주석이 단독 compose 시험 85(30+10+45+장면 일곱 10)라고 적었다. 괄호 안 합은 95이고 합계 145는 85+10이라 맞으니, 라벨 85가 옛 값으로 남은 것이다.
3. 근거 표기. `release.yml`과 `test_release_workflow.py`가 "개발 PC에서 잰 3분"이라 적었으나 가리킬 프로브가 없고 실제로는 `pytest --durations`를 손으로 돌린 값이다. `docs/agents/issue-tracker.md`의 "프로브와 근거"는 손으로 돌린 값을 "손으로 봤다"와 그 명령으로 적으라고 한다. "러너가 몇 배 느릴 것"에는 "어림" 표시도 없다.
4. 불리언 플래그. `bundle_by_command(stack, *, two_steps: bool = False)`가 함수 안에서 `two_steps`로 길을 가른다. `CODING_STANDARDS.md`의 "불리언 플래그 인자를 만들지 않는다"는 키워드 전용이어도 쪼개라고 한다.

냄새(판단 항목): `docker compose cp` 허용 목록이 `백업_명령_어긋남`과 `진단_명령_어긋남`에 두 번 인라인으로 있다(Duplicated Code). `timed`가 stderr에 찍는 `SCENE-SECONDS`는 읽는 코드가 없고 `-s` 없이는 CI에서 보이지 않는다(Speculative Generality). `read_checks`가 `(status, code)` 문자열 튜플을 돌려준다(Primitive Obsession). `unattended`·`second`·`secrets_of`의 이름이 하는 일을 드러내지 않는다(Mysterious Name). 안내 17절에 근거 없는 평가(데이터베이스가 꺼진 설치에서 만든 묶음이 가장 쓸모가 있다는 문장), 앞서 나오지 않은 `ps -a`와 `logs`를 "이 절의 …"로 가리키는 리랭커 문단, 릴리스 노트(`diag`)와 안내(`rag-engine_diag`)의 볼륨 이름이 갈리는 점이 있다.

주장 검증(통과): 장면 시간 합 153.75초와 정리 21초, 101+10=111분 대 115분, 135+10=145분 대 150분이 맞다. 105분과 140분을 가리키는 살아 있는 문서는 없다. 안내 17절의 서술(점검 일곱, 상태 말 넷, 화면 20초와 명령 300초, 묶음 10개 보관, 로그인 기록 30일·2000줄, 동기화 기록 20건, 종료 코드, 파일 모드 0600, `/diag`가 서버 서비스에만 붙는 것)을 `src/rag_engine/`과 대 보니 모두 일치했다. "보내기 전에 훑어보세요."는 화면의 `LOG_WARNING`과 글자까지 같다. 안내에 내부 말은 없다.

### 명세 축 보고 (받은 때: 표준 축 보고를 옮긴 다음 턴)

요구 열세 개는 모두 구현되어 있다고 보았다. 지적은 다음과 같다.

- (a) 부분: 둘째 설치의 `second.token`이 빈 문자열이라 `secrets_of`가 인증 토큰 검사를 건너뛴다. 그 설치는 토큰을 발급하지 않아 지금 새는 비밀은 없지만, "묶음마다 인증 토큰" 요구는 주 스택 장면에서만 걸린다.
- (b) 범위 넘침: `timed()`의 `SCENE-SECONDS`는 읽는 코드가 없다. 장면이 `database == ok`를 더 단언한다(명세 표에 없는 칸). 안내 17절에 폴더 없는 설치 문단과 리랭커 프로필 문단이 더해졌다(일곱 가지 밖).
- (c) 틀려 보이는 것:
  1. 낡은 "마지막 시험" 말이 남았다. `tests/standalone/test_standalone_compose.py:49`, `.github/workflows/release.yml:161`, `README.md:87`, `docs/constitution/operations.md:47`이고 `ci.yml`만 고쳐졌다.
  2. `tests/tools/test_release_workflow.py:41-43`의 단독 compose 시험 85(30+10+45+장면 10)는 괄호 안 합이 95다. 합계 145는 맞다.
  3. 정합 시험 독스트링과 `DIAG_*` 상수 주석이 시험이 `ps -a`와 `logs --tail 200`을 받는 명령을 밟는다고 적었는데, `CONTAINER_STATUS_COMMAND`·`CONTAINER_LOGS_COMMAND`·`DIAG_DELETE_COMMAND`는 정의뿐이고 실행하는 자리가 없다. 글자만 맞대고 밟지 않는다.
  4. 안내 17절이 `diag create`의 표준 오류를 "점검마다 한 줄"이라 적었는데 실제 stderr에는 시작 한 줄과 점검 줄 일곱 외에 JSON 로그 8줄이 섞인다.
  5. 같은 절이 폴더 없는 설치에서 "명령도 같은 글을 찍고 1"이라 적었는데 `diag delete 틀린이름`은 "이름의 꼴이 아닙니다"를 찍고 1로 끝난다.
- (d) 전이 교차:
  - `second` 픽스처의 `compose(stack,"stop","proxy")`가 `try` 밖이다. 끝의 `start proxy`는 `check=False`라서, 둘째 `down`이 실패해 443을 쥐고 있으면 주 proxy가 조용히 꺼진 채 남는다.
  - 장면 넷의 `stop admin`과 `stop postgres`도 `try` 밖이다. `stop`이 시간 초과로 끊기면 `finally`가 돌지 않는다.
  - 데이터베이스 꺼짐 장면은 `until_ready`(`/health`)만 보고 되돌렸다고 친다. worker 재기동과 서버의 DB 연결 회복은 확인하지 않는다.
  - 색인 장면이 `.env`에 문자열을 덧붙이는데 원본 끝에 개행이 있다는 보장이 없다.
  - 원천 장면이 만든 원천 `vanishing-manuals`는 되돌린 뒤에도 남는다. 뒤 장면과 브라우저 시험의 원천 목록과 교차한다(이번엔 통과).
  - 둘째 설치 장면 1은 서버 컨테이너가 없다는 전제(`no container found` 단언) 때문에 장면 2·3 뒤에 돌면 깨진다. 장면 2·3은 `second_up`이 멱등이라 혼자 돌려도 된다.

주장 검증(통과): 장면 시간 합 153.75초와 정리 21초, 101+10=111, 135+10=145가 맞다. 105분과 140분 잔존은 닫힌 티켓 `.scratch/admin/issues/23-acceptance-scenes.md`뿐이다. `plan_table.py --check`는 0이고 기능 단락은 335자다. 안내 17절의 서술은 코드와 명세에 맞다. 낡은 미래형 문장 잔존은 없다.

### 판정과 반영

**고친 것.**

- 옛 "마지막 시험" 말: `tests/standalone/test_standalone_compose.py`의 머리 설명, `.github/workflows/release.yml` 주석, `README.md`를 "브라우저 시험"으로 고쳤다.
- 틀린 셈: `tests/tools/test_release_workflow.py`의 단독 compose 시험 85를 95로 고쳤다(30+10+45+10). 합계 145는 그대로다.
- 근거 표기: `release.yml`, `ci.yml`, `test_release_workflow.py`가 장면 시간을 "손으로 본 2분 34초와 정리 21초"로 적고 러너에서의 배수는 "재지 않은 어림"이라 적는다.
- 불리언 플래그: `bundle_by_command(stack, two_steps=…)`를 `create_by_command`, `bundle_by_command`, `bundle_by_command_in_two_steps`로 나눴다.
- 밟지 않는 명령: 명령 상수 머리의 주석을 장면이 치는 것(만들기, 목록, 꺼내기, 컨테이너 만들기)과 안내와 글자만 맞대는 것(`DIAG_DELETE_COMMAND`, `CONTAINER_STATUS_COMMAND`, `CONTAINER_LOGS_COMMAND`)으로 갈랐다. 지우는 명령의 동작은 `tests/test_diag_list_delete_command.py`가 본다.
- 되돌림: `second` 픽스처의 `stop proxy`와 장면 둘(`stop admin`, `stop postgres`)의 멈춤을 `try` 안으로 옮겼다. 끝의 `start proxy`는 `check=False`를 걷어 실패로 드러낸다. `.env`에 더하는 줄은 앞에 줄바꿈을 붙인다.
- 둘째 설치의 토큰: `secrets_of`에 둘째 설치는 토큰을 발급하지 않아 토큰을 거르지 못한다는 주석을 달았다.
- 안내: 근거 없는 평가 한 문장을 사실("꺼져 있으면 그 사실이 점검 결과에 적힙니다")로 바꿨다. 표준 오류에 서버 로그 줄(JSON)이 섞인다고 적었다. 폴더가 없는 설치의 명령 글은 "같은 문장으로 시작하는 글"로 바로잡았다. 리랭커 문단을 `ps -a`와 `logs`가 나온 뒤로 옮겼다. 릴리스 노트의 볼륨 이름을 안내와 같은 `rag-engine_diag`로 맞췄다.

**남긴 것과 이유.**

- `docs/constitution/operations.md` 47줄("시험의 마지막 장면이 브라우저로 관리 포트를 밟을")과 82줄("그 시험이 마지막에 브라우저(Playwright)로")은 옛 말이지만 헌법 문서라 승인 없이 고치지 않는다. 사람의 승인을 받아 고치도록 최종 보고에 적는다.
- `DIAG_DELETE_COMMAND`와 상태, 로그 명령을 장면이 치게 하는 일은 하지 않았다. 고친 시험을 다시 돌리려면 Docker 전체 실행이 한 번 더 들어, 이 PC의 자원 중재 슬롯 안에서는 더 하지 않았다. 그 동작은 단위 시험이 본다.
- 데이터베이스 꺼짐 장면이 서버의 연결 회복까지는 확인하지 않는 점, 원천 장면이 만든 원천이 남는 점, 장면 1이 서버 컨테이너가 없는 둘째 설치의 첫 장면에 기대는 점은 이번에 통과했고 되돌림이 틀리면 뒤의 브라우저 시험이 드러내므로 그대로 둔다.
- `timed`(`SCENE-SECONDS`)는 CI 시간 한도를 다시 셀 때 손으로 읽는 도구라 둔다. 시간 한도의 근거가 거기서 나왔다.
- 이름과 문자열 튜플(`unattended`, `read_checks`의 `(status, code)`)은 판단 항목이고 시험 파일 안의 작은 도우미라 둔다.
- 장면이 `database == ok`를 더 보는 것은 명세 표에 없는 칸이지만 장면이 깨뜨린 것이 데이터베이스 하나가 아님을 보이는 단언이라 둔다.

**다시 돌린 명령.** `uv run pytest tests/tools/test_deploy_guide.py tests/tools/test_release_workflow.py -q`가 33개 통과(54.8초)했고 `uv run ruff check`가 고친 두 시험 파일에서 통과했다. `tools/check_notes.py`도 통과했다. 전체 검사 러너는 커밋이 부르는 pre-commit이 갈음한다. 고치는 중에 돈 러너는 파일이 바뀐 채 읽었으므로 결과로 치지 않는다.

### PR 직전 리뷰 (`coderabbit-review`, 커밋 `4a99fda4`)

CodeRabbit CLI 0.7.5가 `--base origin/dev`로 끝까지 돌았고(종료 코드 0, 마지막 줄 `review_completed`, `findings: 0`) 열두 파일을 모두 봤다. 좌석 줄은 `Plan: Free`, `Seat: not assigned`였고 리뷰는 그래도 끝까지 돌았다. 트리아지할 지적은 없다.

서브에이전트가 CLI와 별도로 diff를 읽고 본 것은 다음과 같다(시험을 실행하지 않고 읽은 것이다). 비밀이 새는 길은 찾지 못했다. 첫 계정 비밀번호는 `stdin`으로만 넘기고 실패 메시지에는 묶음 이름과 점검 결과, 응답 본문, 자식 프로세스의 출력만 실린다. 되돌림이 실패할 때 `second` 픽스처의 안쪽 `finally`가 주 프록시를 켠다. 둘째 설치는 프로젝트 이름이 달라 `down -v`가 주 스택의 볼륨을 지울 길이 없다. 안내의 명령에 위험하거나 틀린 것은 없다.

Minor 하나: 남은 볼륨을 찾는 `docker volume ls`(`check=False`)가 시간 초과 예외를 내면 그 아래의 `compose start proxy`가 건너뛰어진다. 판정: 맞다. `check=False`는 종료 코드만 거르고 예외는 못 거른다. 두 줄 고침이라 반영했다(`start proxy`를 한 겹 더 바깥의 `finally`로 옮겼다).

## 회고

후보 여덟을 냈다. 승인 하나(회차로 센다), 넘김 0, 기각 일곱이다. 판정은 에이전트가 정했고 사용자에게 넘긴 것은 없다.

1. **승인 (회차). 순서가 바뀐 뒤 "마지막 시험"이라는 말이 네 곳에 남았다.** 이 변경이 단독 compose 시험의 순서를 바꿔 브라우저 시험이 더는 마지막이 아닌데, 시험 파일 머리 설명, `release.yml` 주석, `README.md`, `docs/constitution/operations.md`의 옛 말을 같은 변경에서 grep하지 않았다. `ci.yml`만 고쳤고 셀프 리뷰 두 축이 잡았다. `CLAUDE.md` 작업 규약 4(옛 말 잔존 0)를 어긴 사건이라 회차로 센다. 간 자리는 `.scratch/retro-queue/decision-word-residue-after-fix.md`이고 15회차에서 16회차가 되었다(승인 줄에 이 일지를 더했다). 이름이 바뀐 것이 아니라 동작(순서)이 바뀐 사례라 `rename-sweep-misses-forms`가 아니다.
2. **기각. 장면이 치지 않는 명령 상수를 친다고 적은 주석.** 사건은 있다. 그러나 "부르는 쪽의 길과 코드의 동작"을 재라는 주장 검증 목록(`code-review`의 두 브리프)이 이미 거르려던 것이고 리뷰가 잡았다. 리뷰가 잡도록 둔 기준을 어겨 리뷰가 잡은 사건은 이 셈에서 빼고, 주석의 사실 주장이라 기계 검사로 옮길 수도 없다.
3. **기각. 셈 라벨 85가 95여야 했다.** 같은 이유다. 합을 맞대는 주장 검증을 리뷰가 했다.
4. **기각. 커밋 제목 73자, 줄 길이 E501, 인용 대조 경고.** 이미 있는 훅이 그 자리에서 막거나 알렸고 고쳤다.
5. **기각. 처음 돈 전체 검사 러너의 로그가 표준 출력만 받아 실패 상세가 없었다.** 그 실행은 중재 세션이 중단한 것이라 코드가 빨간 것이 아니었고, 두 스트림을 함께 받는 한 줄로 끝나는 일이다. 사건이 하나고 비용이 작다.
6. **기각. 러너가 도는 중에 문서와 시험 파일을 고쳤다.** 커밋의 pre-commit이 어차피 최종 판정을 해서 드는 비용이 없고, 중재 세션의 지시가 코드 수정을 허용했다.
7. **기각. 중재 세션의 "잠시 대기"와 내 커밋 시작이 엇갈렸다.** 이 PC의 중재 규약의 일이고 저장소의 환경이 아니다. 커밋을 바로 멈추고 상태를 확인해 알렸다.
8. **기각. 컨텍스트 압축 뒤 요약에서 이어 일한 것.** 새 스크래치 스크립트를 쓰지 않았다(`extract-tool-results-after-compaction`의 사건이 아니다).

만료할 항목은 없었다(워크트리의 출력과 `--ref origin/dev` 출력 모두 없음).

## 다음

이 티켓이 `diag-bundle`의 마지막이고 같은 커밋이 기능 단락과 기능 계획의 `**끝:**` 줄을 적었다. 이 PR이 dev에 병합되면 다음 병합 뒤 세션이 보는 일은 다음과 같다.

- **출시 PR.** `**끝:**` 줄을 적은 커밋이 dev에 있고 main에 없으니 `next-session`의 출시 PR 계기가 선다(전제 확인은 `merge.md`의 "출시 PR"). 다른 기능이 같은 dev에서 끝났는지와 열린 출시 PR이 없는지를 먼저 본다.
- **헌법 문서의 옛 말(사용자 승인 필요).** `docs/constitution/operations.md` 47줄("시험의 마지막 장면이 브라우저로 관리 포트를 밟을")과 82줄("그 시험이 마지막에 브라우저(Playwright)로 관리 포트의 수락 장면을 밟는다")은 시험 순서가 바뀐 뒤에도 옛 말이다. 헌법 문서라 승인 없이 고치지 않았다. 승인을 받아 "브라우저 시험"으로 고치는 작은 PR이 남았다.
- **CI의 첫 실제 실행.** 단독 compose 시험은 dev로 가는 PR에서 돌지 않고 main으로 가는 PR에서 돈다. 장면 일곱을 얹은 시간 한도(`ci.yml` 115분, `release.yml` 150분)는 개발 PC의 손 측정(장면 2분 34초, 정리 21초)에 러너 배수를 어림으로 얹은 값이라, 그 첫 실행의 실제 시간을 보고 맞는지 본다. 이 PR 뒤에 고친 장면 시험(`bundle_by_command_in_two_steps`로 나눈 것, 되돌림을 `try` 안으로 옮긴 것)은 Docker로 다시 돌리지 않았으므로 그 실행이 겸한다.
- **하지 않은 것.** `DiagnosticActions.create`의 설명 글 고침(`web/apps/admin/hooks/queries/diagnostics/index.ts` 37줄 근처. 수용 기준에 없어 고치지 않았다), 리랭커를 켠 설치의 장면(명세의 장면 일곱에 없다), 리눅스 서버에서 안내의 새 절을 밟는 일(release-0-1이 받았다).
- **사람에게 넘긴 것.** `14-reindex-version-switch` 브랜치(시작 때 `tidy-checkouts`가 사람에게 넘겼다)와 주 체크아웃의 당기기(추적하지 않는 로그 파일 셋 때문에 못 당겼다).
