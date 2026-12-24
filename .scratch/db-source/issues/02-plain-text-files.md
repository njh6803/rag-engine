# 02: `.txt` 파일을 올리기, 수집 API, 서버 폴더에서 받는다

**What to build:** 운영자가 `.txt` 파일을 파일 올리기 창에 끌어다 놓거나 서버 폴더에 두면 문서가 되어 검색에 나온다(스토리 37). 다른 시스템도 수집 API로 `.txt` 파일을 보낸다(스토리 39). 지금은 지원하지 않는 형식이라고 거절한다. 한글 윈도우에서 만든 옛 글 파일(CP949)도 글자가 깨지지 않는다. 업그레이드하면 서버 폴더에 이미 있던 `.txt` 파일이 첫 동기화에 한꺼번에 들어오므로, 원하지 않는 설치가 미리 막는 방법을 업그레이드 안내에서 읽는다(스토리 38).

**Blocked by:** 01(커넥터가 목록의 항목에 파일 이름을 따로 적는다)

**Status:** ready-for-agent

- [ ] 일반 글(`text/plain`) 파서를 지금의 내장 파서들 옆에 하나 더 등록한다. 파서 인터페이스는 바뀌지 않는다(명세 "일반 글과 `.txt`").
- [ ] 읽는 차례를 시험한다. 앞머리의 UTF-8 표지(BOM)를 뗀다. UTF-8로 읽히면 그 글이다. 아니면 CP949로 읽는다. 둘 다 안 되거나 0 값 바이트가 들어 있으면 `parse_failed`다. 빈 줄이 문단의 경계다.
- [ ] 관리 API의 올리기, 수집 API, 서버 폴더의 세 길로 UTF-8과 CP949의 `.txt` 파일을 넣어 검색에 나오는지, 0 값 바이트가 든 파일이 `parse_failed`인지 시험한다(장면 "`.txt`", 선례 `tests/server/test_ingest_api.py`, `tests/server/test_sync_round_trip.py`).
- [ ] 이름에 아는 확장자가 없을 때 내용의 앞머리로 형식을 알아맞히는 규칙에는 일반 글을 더하지 않는다. 확장자 없는 글 파일이 지금처럼 지원하지 않는 형식인지 시험한다(선례 `tests/domain/test_media_types.py`).
- [ ] 받는 형식을 적은 글을 모두 "PDF, DOCX, HWPX, TXT"로 고친다. 파일 올리기 창은 그림 `design/doc-upload.dc.html`의 "PDF, DOCX, HWPX, TXT 파일을 하나에 100MB까지 받습니다."다. 수집 API와 `rag-engine ingest`의 설명 글, 지원하지 않는 형식의 오류 글, 계약 파일(`openapi.json`), 커넥터 인터페이스의 설명 글, `docs/connectors.md`, `deploy/standalone/README.md`, `docs/constitution/tech.md`의 파서 칸도 고친다. 저장소 전체에서 `HWPX`를 찾아 받는 형식을 적은 자리가 남지 않았는지 본다. 이미 나간 릴리스의 원고(`docs/release-notes/`)는 그때의 기록이라 고치지 않는다.
- [ ] 화면이 새 형식의 이름을 "TXT"로 보인다(문서 목록, 문서 화면, 거르기). 원본 보기 자리에서 DOCX와 HWPX만 든 안내 문장도 TXT를 함께 말하게 고친다.
- [ ] 새 업그레이드 원고(`docs/release-notes/upgrade/` 아래)를 싣고 PR 제목에 느낌표를 붙인다. 원하지 않는 설치는 올리기 전에 서버 폴더 원천의 제외 패턴에 `.txt`를 적는다는 것, 적지 않으면 첫 동기화에 그 파일이 모두 들어온다는 것, 전에 415로 거절하던 `.txt` 올리기가 이제 받아들여진다는 것을 적는다. 같은 안내를 `deploy/standalone/README.md`의 업그레이드 절에도 적는다(명세 "고칠 문서"). 주소는 `/api/v1` 그대로다(ADR 0031 이력 2026-12-24). PR 서식 "계약 영향" 칸에 이 이력을 든다. 리뷰 봇의 지시문(`.github/workflows/claude-code-review.yml`)이 아직 옛 기준이라 봇이 버전을 올리라고 짚으면, 이 이력을 근거로 답한다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)과 웹 검사(`pnpm -C web verify`)가 초록이다.
