# skip-repeated-full-tests: 커밋 직전에 손으로 도는 전체 시험을 빼고, 문서만 바꾼 PR의 CI가 오래 걸리는 시험을 건너뛰게 한다

**What to build:** 같은 시험을 되풀이해 기다리는 자리 둘을 줄인다. 사용자가 2026-12-24에 개발이 느린 원인을 물었고, 답으로 보인 목록에서 이 둘을 고르게 했다("단계 빼기", "4번도"). 이어서 온 "3번도"는 "단계 빼기"가 가리킨 첫째를 다시 고른 것으로 읽었다.

**하나, 커밋 직전의 손 전체 시험.** 구현 절차(`.claude/skills/implement/SKILL.md`)는 구현 끝에 `uv run python tools/run_checks.py`로 전체를 한 번 돌게 하고, 바로 이어지는 커밋의 pre-commit이 같은 러너로 같은 검사를 다시 돈다. 그 단계를 빼고, 전체는 커밋의 pre-commit에 맡긴다고 적는다. `CLAUDE.md` 작업 규약 3("끝나면 검증 명령을 돌린다")에도 같은 예외를 적는다. `code-review` 6단계 5는 이미 그렇게 갈음한다. 손으로는 고친 코드에 닿는 시험 파일과 린트, 타입체크, import 경계를 돈다.

**둘, 문서만 바꾼 PR의 CI.** 글만 고친 PR도 CI의 `python` 잡(전체 pytest)과 `visual` 잡(화면 사진 비교와 스토리 시험)을 다 돈다. 2026-12-24에 `gh`로 최근 성공 실행 여섯의 잡 시간을 읽으니 `visual`이 14.4~19.4분, `python`이 13.2~17.4분, `e2e`가 약 4분, `web`이 2.4~4분, `image`가 약 2분이었다(손으로 봤다). 잡은 함께 돌므로 앞의 둘을 모두 줄여야 기다림이 준다.

- 새 도구 `tools/ci_scope.py`가 PR이 문서만 바꿨는지 판정하고, 새 잡 `scope`가 그 답을 두 잡에 넘긴다. 문서의 범위는 커밋 때와 같은 함수(`tools/run_checks.py`의 `docs_only`)다.
- 좁히는 것은 base가 dev인 PR이 문서만 바꿨다고 확실히 읽힐 때뿐이다. main으로 가는 PR, 푸시, 수동 실행, 바뀐 경로를 읽지 못한 때는 지금처럼 전체를 돈다.
- 좁힌 `python` 잡은 린트, 타입체크, 경계, 지침 검사, 훅 검사, 워크플로 감사를 그대로 돌고 pytest만 열로 좁힌다. 커밋 때의 문서 시험 여섯(`DOC_STATE_TESTS`)에 마크다운 표 시험, 줄 구분 문자 시험, 인용 검사의 명령줄 시험 둘을 더한 것이다. 커밋 때는 그 넷이 보는 것을 pre-commit의 다른 훅이 보지만 CI에서는 pytest만 본다.
- 좁힌 `visual` 잡은 컨테이너를 받고 체크아웃만 한 채 성공으로 끝난다. 잡 자체를 건너뛰면 필수 검사 `verify`가 빨강으로 센다.
- `web`, `e2e`, `image`, `ticket`은 그대로 돈다. 4분 안쪽이고, 줄여도 기다림이 거의 줄지 않는다.
- 줄어드는 PR은 일부다. `4694cbc1`까지 dev에 합쳐진 커밋 60개(`git log --first-parent --no-merges -60`)에 이 판정을 걸어 보니 13개가 문서만 바꾼 것이었다(손으로 봤다). 제목이 `docs:`인데 전체를 도는 11개는 대부분 프로브의 코드(`.scratch/<기능>/probes/`의 `.py`, `Dockerfile`)를 함께 실었다. 프로브의 코드를 읽는 시험이 있어 그 파일은 문서로 보지 않는다(`is_doc_path`). 이 범위를 넓히는 일은 하지 않는다.

**뒤집는 결정.** 닫힌 티켓 `.scratch/harness/issues/docs-only-commit-narrow-pytest.md`는 커밋 때 pytest를 좁히면서 "CI의 `python` 잡. 그대로 전체 pytest를 돈다. 문서 커밋에서 빠진 몫은 PR에서 잡힌다"고 적었다. 이 티켓은 그 안전망을 PR에서 병합 뒤의 dev 푸시로 옮긴다. 문서를 읽는데 목록에 없는 시험이 있으면, 그 시험을 깨는 문서 PR은 병합된 뒤에야 dev에서 빨개진다. 앞 티켓의 감사가 목록 밖에서 찾은 시험은 모두 목록에 들었거나 따로 도는 검사가 같은 일을 한다.

**ADR과 헌법.** ADR 0016 본문의 "dev PR과 main PR이 같은 잡을 돈다"와 헌법 `docs/constitution/operations.md` 가드레일의 "CI가 같은 검사를 PR마다 돈다"가 문서만의 PR에서 달라진다. ADR 0016에 이력과 포인터를 더하고 가드레일 문장을 고치며 헌법 버전을 올린다. 사용자의 승인 뒤에 한다.

**대기열:** manual-full-pytest-sequential

**Status:** done

- [x] `implement` 스킬에 커밋 직전의 손 전체 시험이 없고, 전체를 커밋의 pre-commit에 맡긴다고 적혀 있다. `CLAUDE.md` 작업 규약 3이 같은 말을 한다
- [x] 판정 함수가 위 범위대로 가르고, 문서가 아닌 경로 하나, 빈 목록, 읽기 실패, dev가 아닌 base, PR이 아닌 실행은 전체로 간다(시험이 각 경우를 본다)
- [x] `ci.yml`의 `python`과 `visual`이 `scope`의 답을 기다리고, 오래 걸리는 스텝만 문서만의 PR에서 건너뛴다. 답이 비면 전체를 돈다(시험이 워크플로의 글로 본다)
- [x] 새 시험이 고치기 전에 빨갛고, 지키는 코드에 변이를 넣어 빨강을 봤다
- [x] 문서만의 PR도 CI가 전체를 돈다고 적은 살아 있는 문장이 없다(ADR 0016과 `operations.md`는 아래 줄이 고친다)
- [x] 병합한 세션이 문서만의 PR에서도 병합 뒤 dev의 푸시 실행을 본다고 `next-session`의 `merge.md`가 적는다. 좁힌 PR이 놓친 시험이 드러나는 자리가 거기다. 면제 PR(`docs/*`)은 그 실행이 끝나기를 기다리지 않고 다음 세션을 연다. 기다리면 PR에서 줄인 시간이 병합 뒤로 옮겨 갈 뿐이다
- [x] ADR 0016의 이력과 포인터, `operations.md` 가드레일, 헌법 버전이 사용자의 승인대로 바뀐다
- [x] 대기열 `manual-full-pytest-sequential`을 닫는다
- [x] 손으로 치는 검사(린트, 포맷 검사, 타입체크, import 경계)와 워크플로 감사 `uv run zizmor --offline --strict-collection --config .github/zizmor.yml .`가 초록이고, 전체 시험은 커밋의 pre-commit이 돈다
- [x] 일지가 있고 이 PR의 셀프 리뷰 결과를 담는다
