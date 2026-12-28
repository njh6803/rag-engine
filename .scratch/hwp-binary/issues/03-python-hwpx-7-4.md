# 03: 한글 문서를 읽는 라이브러리(python-hwpx)를 7.4로 올린다

**What to build:** HWP 5.0을 읽을 줄 아는 새 버전의 라이브러리가 들어온다. 지금 읽히는 HWPX(요즘 한글의 `.hwpx` 파일)는 새 버전에서도 글자 하나 다르지 않게 읽힌다. 새로 읽는 형식이나 글은 아직 없다.

**Blocked by:** 없음. 바로 시작할 수 있고 01, 02와 나란히 갈 수 있다.

**Status:** ready-for-agent

- [ ] 의존성 목록과 잠금 파일의 python-hwpx를 7.4로 올린다(지금은 6.11). 라이선스가 그대로인지 원문으로 다시 본다(`docs/constitution/tech.md` 파서 칸의 규칙).
- [ ] 공개 평가 묶음(`evals/public-docs/documents/`)의 HWPX 20건에서 지금의 파서가 내는 블록이 두 버전에서 같은지 견주고 결과를 PR에 적는다. 보고서 넷은 설계 때 글의 해시가 같았다(쟀다. `.scratch/hwp-binary/probes/python-hwpx/read_hwpx_6110_out.txt`와 `read_hwpx_740_out.txt`의 `text_hash`). 다른 문서가 있으면 까닭을 찾아 적고, 조각의 글이 달라지면 평가 기록을 그 묶음의 규칙대로 다시 만든다.
- [ ] 칸 안에 다시 든 표의 글과, 라이브러리가 풀지 못하는 안쪽 표가 든 파일이 core 티켓 18(`.scratch/core/issues/18-nested-table-text.md`)이 정한 대로 읽힌다.
- [ ] `hwpx`를 가져오는 두 프로세스(작업자와 파서 프로세스)에서 `HWPX_NO_UPDATE_CHECK=1`을 `hwpx`를 가져오기 전에 켠다. 7.4는 가져올 때 인터넷에 새 버전이 있는지 묻는다(같은 폴더의 프로브 `README.md`). 작업자도 뜰 때 파서를 등록하면서 `hwpx`를 가져온다(`src/rag_engine/adapters/parsers/registry.py`의 `_register`). 작업자의 환경 변수가 무엇이든 두 프로세스에서 이 값이 켜져 있는지 시험한다(스토리 51의 앞쪽 절반이다. rhwp는 04가 맡는다).
- [ ] 파싱 결과의 파서 버전에 새 번호가 적혀, 재색인하면 HWPX 문서를 다시 읽는다. 읽은 글이 전과 같으므로 조각은 옛것을 옮겨도 맞다. 위의 견줌에서 글이 달라진 문서가 나오면 이 티켓은 02 뒤에 병합한다. 02 없이는 재색인이 옛 글로 만든 조각을 그대로 옮긴다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)이 초록이다.
