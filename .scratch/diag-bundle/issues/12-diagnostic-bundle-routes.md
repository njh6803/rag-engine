# 12: 진단 묶음의 관리 API 경로 넷

**What to build:** 시스템 관리자의 로그인 쿠키로 관리 API를 부르면 진단 묶음을 화면에서 다룰 수 있다. `POST /api/v1/admin/diagnostic-bundles`는 요청을 받은 서버가 그 자리에서 20초 안에 점검해 묶음을 만들고 201로 새 묶음의 이름과 점검 결과를 답한다. 작업자가 뜨지 않은 설치에서도 된다. 앞선 생성이 아직 돌면 409로 바로 답한다. `GET …/diagnostic-bundles`는 묶음의 목록(명령으로 만든 묶음도 함께)과 가장 최근 묶음의 점검 결과를 답한다. `GET …/diagnostic-bundles/{name}`은 파일을 내려받게 하고 `DELETE`는 지운다. 묶음 폴더가 없으면 네 경로가 모두 503으로 답해 화면이 그 사실을 알릴 수 있다. 인증 토큰과 관리자의 쿠키로는 열리지 않는다(스토리 3, 12, 13, 16, 22, 23, 25, 31).

**Blocked by:** 02 (릴리스 정보 경로와 시스템 권한), 05 (diag create 명령과 데이터베이스 연결 점검)

**Status:** ready-for-agent

- [ ] 경로 넷을 더한다(명세 "관리 API"). `list_diagnostic_bundles`(`GET /diagnostic-bundles`), `create_diagnostic_bundle`(`POST /diagnostic-bundles`), `download_diagnostic_bundle`(`GET /diagnostic-bundles/{name}`), `delete_diagnostic_bundle`(`DELETE /diagnostic-bundles/{name}`)이고 접두사는 `/api/v1/admin/`이다. 권한은 02가 더한 `manage_system`이고 권한 표 시험(선례 `tests/server/test_permission_table.py`)이 네 줄을 본다.
- [ ] 오류 코드 넷을 더한다(명세 "오류 코드와 로그"). `diagnostic_bundle_not_found`(404), `diagnostic_bundle_in_progress`(409), `diagnostic_folder_unavailable`(503), `diagnostic_bundle_write_failed`(503)이다. 함께 고칠 자리는 선례 코드 `backup_not_found` 하나를 따라간다. 실패 응답은 다른 관리 API와 같은 문제 응답 모양(Problem Details)이다.
- [ ] 진단 묶음의 요청을 받을 때마다 04의 폴더 확인을 하고, 쓸 수 없으면 네 경로 모두 503 `diagnostic_folder_unavailable`이다. 읽을 수만 있는 폴더도 그렇다(명세 "묶음 폴더가 없거나 쓸 수 없을 때").
- [ ] 생성은 본문을 받지 않고 05의 유스케이스를 `created_via` `screen`, 생성 전체의 한도 20초로 부른다. 작업 대기열을 거치지 않는다. 성공하면 201로 `name`, `created_at`, `created_via`, `size_bytes`, `checks`를 답하고, 점검에 문제가 있어도 묶음을 썼으면 201이다. 폴더 확인을 지난 뒤 쓰기가 실패하면 503 `diagnostic_bundle_write_failed`이고 임시 파일을 지운다(명세 "관리 API", "묶음 폴더가 없거나 쓸 수 없을 때").
- [ ] 서버 프로세스 안에서 생성은 한 번에 하나만 돈다(명세 "묶음 폴더와 묶음의 생애"). 앞선 생성이 끝나기 전에 온 요청은 409 `diagnostic_bundle_in_progress`로 바로 답한다. 프로세스 안의 잠금 하나로 하고, 요청이 끊겨 처리가 중단돼도 잠금이 풀린다. 명령의 생성은 다른 컨테이너에서 돌아 이 잠금에 걸리지 않는다.
- [ ] 목록의 응답은 `items`(묶음마다 `name`, `created_at`, `created_via`, `size_bytes`를 최근 것부터), `retention`(10), `timezone`(서버의 일정 시간대 이름), `latest`다. `latest`는 묶음이 없으면 `null`이고, 있으면 가장 최근 묶음 하나를 열어 `name`, `created_at`, `checks`(점검마다 `name`, `status`, `code`, `message`)를 낸다. `details`와 사실 칸은 넣지 않는다. 목록을 훑는 도중에 사라진 파일은 목록에서 빼고, 가장 최근 묶음을 열려는 사이에 사라졌으면 그 묶음을 목록에서 빼고 그다음 묶음을 연다(명세 "묶음 폴더와 묶음의 생애").
- [ ] 가장 최근 묶음은 너그럽게 읽는다(명세 "관리 API"). 모르는 칸과 이름을 모르는 점검은 넘기고, 이름을 아는 점검이 빠져 있어도 남은 점검으로 읽는다. 티켓 사이의 dev가 쓴 점검이 일곱보다 적은 묶음도 그렇게 읽힌다. `code`와 `message`는 글이면 받는다. 파일이 JSON이 아니거나, `format`이 1이 아니거나, `checks`가 목록이 아니거나, 이름을 아는 점검의 `status`가 넷 밖이거나 `code`나 `message`가 글이 아니면 `latest`의 `checks`를 `null`로 답하고 목록은 그대로 낸다.
- [ ] 내려받기는 파일을 끝까지 읽은 뒤 답한다. 읽기 전에 지워졌으면 404이고, 읽은 뒤에 지워져도 답은 잘리지 않는다. 응답 머리는 `Content-Type: application/json`, `Content-Disposition: attachment; filename="<파일 이름>"`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`다. 삭제는 204이고, 없는 묶음은 404다. 경로의 `{name}`에는 04가 둔 도메인 상수를 걸어 꼴이 틀린 이름을 폴더를 보기 전에 422로 거절한다(명세 "관리 API").
- [ ] 생성과 삭제를 로그에 남긴다. 생성은 이름, 만든 길, 크기, 걸린 시간, 점검마다의 상태와 결과 코드, 삭제는 이름이다. 원인 문장, `details`, 예외의 글은 남기지 않는다. 내려받기는 서버가 요청마다 남기는 줄로 보인다(명세 "오류 코드와 로그").
- [ ] 같은 커밋에서 계약 파일을 다시 내고 화면의 API 코드를 다시 만든다. 계약 시험(`tests/server/test_openapi_contract.py`)의 경로 수를 넷 늘리고 화면 쪽의 계약 시험도 고친다(`.claude/rules/server.md`). 시작할 때 그 시험의 지금 값을 다시 본다.
- [ ] 서버 시험(테스트 PostgreSQL, 명세 "서버 시험과 계약 시험")이 네 경로의 성공과 실패를 본다. 실패는 오류 코드 넷, 꼴이 틀린 이름의 422, 묶음 폴더 밖을 가리키려는 이름이다. 내려받기의 응답 머리 넷, 깨진 파일이 가장 최근일 때 `latest`의 `checks`가 `null`인 것, 명령이 쓴 이름(`-command.json`)의 묶음이 목록에 들고 `created_via`가 `command`인 것(스토리 16)도 본다. 409는 끝나지 않는 가짜 점검으로 첫 요청을 잡아 둔 채 둘째 요청을 보내 보고, 첫 요청이 끊긴 뒤 다음 요청이 201인지 본다. 작업자를 띄우지 않은 채 생성이 201인 것도 본다(스토리 23).
- [ ] 표지를 넣은 예외를 내는 가짜 점검을 끼워 생성 경로의 응답(201의 `checks`)과 서버 로그에 그 표지가 없는지 본다(명세 "단위 시험"의 예외 시험 가운데 응답의 것. 묶음과 명령의 출력과 로그는 05가 본다).
- [ ] 권한 시험: 네 경로 모두 시스템 관리자의 쿠키로만 열리고, 관리자의 쿠키와 인증 토큰은 403이며, 로그인하지 않은 요청은 401이다(스토리 31).
- [ ] 너그러운 읽기의 단위 시험: 모르는 칸과 이름을 모르는 점검이 든 묶음, 이름을 아는 점검이 빠진 묶음은 읽히고, `format`이 1이 아니거나 이름을 아는 점검의 `status`가 넷 밖인 묶음은 `checks`가 `null`이다(명세 "단위 시험"). 가장 최근 묶음을 열려는 사이에 사라지면 그다음 묶음이 `latest`인 것도 가짜 폴더 포트로 본다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)과 `pnpm -C web verify`가 초록이다.
