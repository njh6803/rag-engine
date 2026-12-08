# backup-upgrade 티켓 04: 도는 백업이 있으면 원본 지우기 미루기 · 2026-12-09

## 셀프 리뷰 (`/code-review origin/dev`)

범위: base SHA `37499924427832a1f2d29f40e3f38e24f5bb28b1`, 커밋 0개, 변경 파일 7개와 미추적 파일 5개(빈 일지 제외 시 4개).

### Standards 보고 (표준 축)

받은 보고의 요지다. 하드 위반(Critical·Major)은 없었다. 보고자가 미루는 자리 다섯과 미루지 않는 자리 셋이 코드와 맞는지 `BlobStore.delete`를 부르는 자리를 다시 찾아 확인했고(`ingest._remove_quietly`와 `cleanup._remove_blob` 둘뿐이다), 반례를 찾지 못했다.

(가) 문서화된 표준 위반(모두 Minor)
1. `cleanup.py` 모듈 독스트링의 셋째 단계 "…원본 파일을 치운다"가 도는 백업이 있으면 치우지 않는 것이 됐는데 문장이 그대로였다(계약 변경이 거짓으로 만드는 문장).
2. `test_ingest.py`의 `pytest.raises(DocumentAlreadyExistsError)`에 `match`가 없었다(`CODING_STANDARDS.md` "실패를 기대하는 테스트는 실패의 까닭까지 단언한다").
3. 변이 표의 표지 `assert False`와 `assert not True`(변이 둘이 같은 표지)가 변이를 가르지 못한다.

(나) 냄새(판단)
- Mysterious Name: `cleanup._remove_blobs`가 "미룰 수도 있다"를 이름에 드러내지 않고, 독스트링의 "작업 단위를 커밋해"가 이 함수가 커밋하는 것처럼 읽힌다.
- Duplicated Code: 도는 백업이면 넘어가고 아니면 지우는 모양이 셋 자리에 있고, ingest에 `except Exception: logger.warning("orphan_blob_left"…); return`이 둘 있다.
- 오류 처리의 비대칭: ingest는 조회가 실패하면 고아로 남기고 삼키고 cleanup은 그대로 올린다. cleanup 쪽은 그 선택이 적혀 있지 않았다.
- Middle Man(약함): `backup_is_running`은 세 줄 위임이지만 "새 작업 단위" 순서를 한 곳에 못박는 값이 있다.
- 테스트 도구: `add_backup_job`은 RUNNING과 QUEUED만 뜻이 있다. 첫 cleanup 시험 이름이 행동 둘을 담았다(둘 다 Minor).

판정(반영)
- 고쳤다: (가) 1은 셋째 단계 문장에 "도는 백업 작업이 있으면 치우지 않는다(`blob_deferral`)"를 더했다. (가) 2는 `match="같은 키의 문서가 생겼다"`를 줬다. (가) 3은 변이 6·8·9의 `tests`를 `-k`로 좁혀 시험 하나만 돌게 했다(같은 표지라도 어느 시험이 빨개졌는지 가려진다). 냄새 Mysterious Name은 `_remove_blobs`를 `_remove_blobs_unless_backing_up`으로 바꾸고 독스트링의 "작업 단위를 커밋한 뒤"로 고쳤다. 오류 처리 비대칭은 같은 독스트링에 cleanup이 오류를 올리는 까닭(작업이 다시 예약되고 경로를 비운 원본은 다음 셋째 단계가 치운다)을 적었다.
- 남겼다: Duplicated Code는 양이 적고(셋 자리, `except` 둘) 자리마다 읽는 쪽 사정이 달라(ingest는 삼키고 cleanup은 올린다) 묶으면 그 차이가 숨는다. 후속 티켓이 같은 확인을 더하면 그때 묶는다. Middle Man은 위 이유로 유지한다. 테스트 도구의 상태 제약과 시험 이름은 Minor라 두었다(시험 이름이 "남긴다"와 "끝난 뒤 치운다"를 함께 말하는 것은 한 장면의 앞뒤라서다).

### Spec 보고 (명세 축)

받은 보고의 요지다. 명세(`.scratch/backup-upgrade/spec.md` "원본 지우기 미루기")가 적은 미루는 자리 다섯과 미루지 않는 자리 셋이 코드와 맞았고, 요청하지 않은 범위 추가는 없었다. 지적은 셋이었다.

(c) 1. `test_cleanup.py` 구역 머리 주석이 작업자를 돌리는 `drain`이 `backup` 작업을 꺼내려 하므로 행을 넣기 전에 마친다고 했는데, 작업자의 `claim`은 `NON_INDEX_JOB_KINDS`(동기화, 삭제, 원천 복구, 정리)만 꺼내므로 사실과 달랐다.
(c) 2. ingest는 조회가 실패하면 고아로 남기고 삼키는데 cleanup은 오류를 그대로 올린다. 명세는 이 선택을 정하지 않았다.
(d) 전이 교차. 변이 표에 두 변이가 없었다. 하나는 확인을 커밋 앞으로 당기는 순서 위반이고, 하나는 기한이 지난 도는 백업을 세지 않게 하는 조건이다. 이 둘은 명세가 침묵한 자리에서 나는 틀림이라, 시험이 있어도 빨강을 본 적이 없으면 지키는지 알 수 없다.

판정(반영)
- 고쳤다: (c) 1은 그 주석을 작업자가 아직 `backup` 작업을 꺼내지 않으므로 행을 넣은 뒤 `drain`을 돌려도 행은 그대로라는 뜻으로 고쳤다. (c) 2는 코드를 그대로 두고 두 쪽의 선택이 독스트링에 각각 적혀 있음을 확인했다(`ingest._remove_unless_backing_up`은 읽지 못해도 지우지 않고 고아로 남긴다, `cleanup._remove_blobs_unless_backing_up`은 오류를 올려 작업이 다시 예약되고 경로를 비운 원본은 다음 셋째 단계가 치운다). (d)는 시험 하나를 더했다(`test_백업이_수집의_커밋_전에_도는_상태가_되어도_커밋_뒤_조회가_보고_옛_원본을_미룬다`. 커밋 직전에 다른 연결로 도는 백업 행을 넣어, 커밋 앞에서만 조회하는 구현이면 옛 원본이 지워지는 장면이다). 변이 표에 순서 위반 변이(10)와 기한 조건 변이(11)를 더했다. 표 전체를 다시 돌려 열두 변이가 모두 기대한 빨강이고 표지가 시험 출력에 있음을 확인했다.
- 남겼다: 끊긴 `backup` 행을 닫는 쪽(티켓 06과 09)이 없으면 도는 상태로 남은 행 때문에 원본 지우기가 영영 미뤄질 위험이 있다. 명세가 이미 이 위험을 적어 두었고, 지금은 `backup` 행을 넣는 길이 없어 이 티켓에서 닿는 일이 없다. 그 티켓들이 받는다.

### 반영 뒤 다시 돌린 명령

- `uv run ruff check .` 초록, `uv run ruff format --check .` 초록, `uv run pyright` 0 오류, `uv run lint-imports` 초록.
- `uv run pytest tests/app/test_ingest.py tests/app/test_cleanup.py tests/adapters/test_job_queue_backup.py` 49개 통과.
- `uv run python tools/mutate.py .scratch/backup-upgrade/probes/blob_deferral_mutations.toml` 변이 12개 모두 기대한 빨강(표지 확인).
- `uv run python tools/sibling_overlap.py` 겹침 없음(종료 0).
- 전체 시험과 나머지 검사는 커밋이 부르는 pre-commit 러너로 갈음한다. 그 결과는 커밋 뒤 PR 본문에 적는다.
