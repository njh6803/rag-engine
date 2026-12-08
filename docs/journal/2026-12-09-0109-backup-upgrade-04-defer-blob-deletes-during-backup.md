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
- 고쳤다: (가) 1은 셋째 단계 문장에 "도는 백업 작업이 있으면 치우지 않는다(`blob_deferral`)"를 더했다. (가) 2는 `match="같은 키의 문서가 생겼다"`를 줬다. (가) 3은 변이 6·8·9의 `tests`를 `-k`로 좁혀 시험 하나만 돌게 했다(같은 표지라도 어느 시험이 빨개졌는지 가려진다). 냄새 Mysterious Name은 `_remove_blobs`를 `_remove_blobs_unless_backing_up`으로 바꾸고 독스트링의 "작업 단위를 커밋한 뒤"로 고쳤다. 오류 처리 비대칭은 같은 독스트링에 cleanup이 오류를 올리는 까닭을 적었다(이 문장의 "작업이 다시 예약된다"는 일시 실패일 때만 맞아서 PR 직전 리뷰가 잡았고, 아래 PR 직전 리뷰 절에서 고쳤다).
- 남겼다: Duplicated Code는 양이 적고(셋 자리, `except` 둘) 자리마다 읽는 쪽 사정이 달라(ingest는 삼키고 cleanup은 올린다) 묶으면 그 차이가 숨는다. 후속 티켓이 같은 확인을 더하면 그때 묶는다. Middle Man은 위 이유로 유지한다. 테스트 도구의 상태 제약과 시험 이름은 Minor라 두었다(시험 이름이 "남긴다"와 "끝난 뒤 치운다"를 함께 말하는 것은 한 장면의 앞뒤라서다).

### Spec 보고 (명세 축)

받은 보고의 요지다. 명세(`.scratch/backup-upgrade/spec.md` "원본 지우기 미루기")가 적은 미루는 자리 다섯과 미루지 않는 자리 셋이 코드와 맞았고, 요청하지 않은 범위 추가는 없었다. 지적은 셋이었다.

(c) 1. `test_cleanup.py` 구역 머리 주석이 작업자를 돌리는 `drain`이 `backup` 작업을 꺼내려 하므로 행을 넣기 전에 마친다고 했는데, 작업자의 `claim`은 `NON_INDEX_JOB_KINDS`(동기화, 삭제, 원천 복구, 정리)만 꺼내므로 사실과 달랐다.
(c) 2. ingest는 조회가 실패하면 고아로 남기고 삼키는데 cleanup은 오류를 그대로 올린다. 명세는 이 선택을 정하지 않았다.
(d) 전이 교차. 변이 표에 두 변이가 없었다. 하나는 확인을 커밋 앞으로 당기는 순서 위반이고, 하나는 기한이 지난 도는 백업을 세지 않게 하는 조건이다. 이 둘은 명세가 침묵한 자리에서 나는 틀림이라, 시험이 있어도 빨강을 본 적이 없으면 지키는지 알 수 없다.

판정(반영)
- 고쳤다: (c) 1은 그 주석을 작업자가 아직 `backup` 작업을 꺼내지 않으므로 행을 넣은 뒤 `drain`을 돌려도 행은 그대로라는 뜻으로 고쳤다. (c) 2는 코드를 그대로 두고 두 쪽의 선택이 독스트링에 각각 적혀 있음을 확인했다(`ingest._remove_unless_backing_up`은 읽지 못해도 지우지 않고 고아로 남긴다, `cleanup._remove_blobs_unless_backing_up`은 오류를 올리고 경로를 비운 원본은 다음 정리 작업의 셋째 단계가 치운다. 작업이 어떻게 닫히는지는 아래 PR 직전 리뷰 절에서 고쳤다). (d)는 시험 하나를 더했다(`test_백업이_수집의_커밋_전에_도는_상태가_되어도_커밋_뒤_조회가_보고_옛_원본을_미룬다`. 커밋 직전에 다른 연결로 도는 백업 행을 넣어, 커밋 앞에서만 조회하는 구현이면 옛 원본이 지워지는 장면이다). 변이 표에 순서 위반 변이(10)와 기한 조건 변이(11)를 더했다. 표 전체를 다시 돌려 열두 변이가 모두 기대한 빨강이고 표지가 시험 출력에 있음을 확인했다.
- 남겼다: 끊긴 `backup` 행을 닫는 쪽(티켓 06과 09)이 없으면 도는 상태로 남은 행 때문에 원본 지우기가 영영 미뤄질 위험이 있다. 명세가 이미 이 위험을 적어 두었고, 지금은 `backup` 행을 넣는 길이 없어 이 티켓에서 닿는 일이 없다. 그 티켓들이 받는다.

## PR 직전 리뷰 (CodeRabbit CLI 0.7.5, 기준 `origin/dev`, 커밋 13aa073)

CLI는 `review_completed`로 끝까지 돌았다(좌석 없음). 에이전트가 CLI 지적 1건에 직접 읽은 검증을 더해 4건을 냈다. Critical·Major는 없었다.

- 유효 Minor 1: `ingest_document`가 `stale_blob_key`를 모두 미뤘다. 그런데 `unchanged`, 내용이 같은 복구, 그룹만 바뀐 `updated`, `requeued` 분기의 `stale_blob_key`는 이 요청이 방금 쓴 새 원본이라 문서 행이 가리킨 적이 없다. 코드(`ingest.py`의 네 분기)를 읽어 사실임을 확인했다. 명세가 정한 미루지 않는 자리의 정의(가리킨 적이 없다는 것이 확실한 원본)에 드는데 명세의 "지금 코드에서는 수집의 세 자리"가 이 넷을 놓쳤다. 고쳤다: `recorded.stale_blob_key == upload.blob_key`이면 바로 지우고 아니면 미룬다. 모듈 독스트링의 미루는 대상 문장도 옛 원본으로 좁혔다. 시험 `test_도는_백업_작업이_있어도_문서_행이_가리킨_적이_없는_새_원본은_바로_지운다`와 변이 12를 더했다. 명세 본문은 고치지 않았고(명세 수정은 승인 대상) PR 본문에 적는다.
- 유효 Minor 2: 독스트링과 커밋 메시지의 "오류를 올리면 정리 작업이 다시 예약된다"가 반만 맞았다. `worker/processing.py`는 `TransientFailure`일 때만 시도가 남은 동안 다시 예약하고, 그 밖의 예외는 `internal_error`로 작업을 실패로 닫는다(`exhaust`). 고쳤다: 독스트링을 "일시 실패면 다시 예약되고, 그 밖의 오류나 시도를 다 쓴 경우는 실패로 닫힌다. 어느 쪽이든 경로를 비운 원본은 다음 정리 작업의 셋째 단계가 치운다"로 바꿨다. 정리 쪽 조회 실패 시험(`test_도는_백업_작업이_있는지_읽지_못하면_오류를_올리고_원본은_다음_정리_작업이_치운다`)과 변이 14를 더했다. 첫 커밋 메시지의 같은 문장은 이미 커밋한 것이라 두고, PR 본문이 바로잡는다.
- 보류 Minor 3: 변이 표에 `_purge_source_batch`를 걷는 변이와 sweep의 조회 순서를 거는 변이가 없다고 했다. 앞의 것은 맞아서 변이 13을 더했다. 뒤의 것은 남긴다. 24시간이 지난 주인 없는 원본은 새로 문서 행이 가리킬 수 없어서 순서를 어겨도 덤프가 가리키는 원본을 잃는 경로가 없고, 이를 시험으로 걸려면 조회 도중에 백업이 시작되는 가짜 문서 저장소가 하나 더 필요한데 얻는 것이 적다.
- 오탐 1: CodeRabbit이 `test_cleanup.py:533`의 주인 없는 원본 시험이 판정 전에 조회한 백업 부재만으로 지운다고 했다. `_sweep_orphan_blobs`는 `referenced_blob_paths` 조회가 끝난 뒤 `backup_is_running`을 새 작업 단위로 부르므로(cleanup.py 224~229) 요구한 순서 그대로다.
- 주장 검증 다섯은 모두 맞았다. 1(cleanup 독스트링)만 위 Minor 2로 고쳤다. 지우는 자리가 `ingest._remove_quietly`와 `cleanup._remove_blob` 둘뿐이고 미루는 다섯, 미루지 않는 셋과 맞는다는 것도 다시 확인했다.

밀 주장(다음 층 리뷰에 넘길 새로 쓴 문장):
- `ingest.py` 모듈 독스트링: "문서 행이 가리킨 적이 없는 원본은 도는 백업이 있어도 지운다. 방금 쓴 새 원본을 문서 행이 가리키지 않고 끝난 수집(위의 `unchanged` 등 넷)과 ... 거절된 요청이 자기가 방금 써 둔 원본이 그렇다."
- `cleanup.py` `_remove_blobs_unless_backing_up` 독스트링: 일시 실패면 시도가 남은 동안 다시 예약되고 그 밖의 오류나 시도를 다 쓴 경우는 실패로 닫히며, 어느 쪽이든 경로를 비운 원본은 다음 정리 작업의 셋째 단계가 치운다.
- 이 절의 "지금 코드에서는 수집의 세 자리가 이 넷을 놓쳤다"는 명세 판정.

### 반영 뒤 다시 돌린 명령

- `uv run ruff check .` 초록, `uv run ruff format --check .` 초록, `uv run pyright` 0 오류, `uv run lint-imports` 초록.
- `uv run pytest tests/app/test_ingest.py tests/app/test_cleanup.py tests/adapters/test_job_queue_backup.py` 49개 통과(첫 커밋 앞). PR 직전 리뷰를 반영한 뒤에는 새 시험 둘을 포함한 백업 관련 시험 18개가 통과했다.
- `uv run python tools/mutate.py .scratch/backup-upgrade/probes/blob_deferral_mutations.toml` 변이 15개 모두 기대한 빨강(표지 확인). 첫 커밋의 pre-commit이 변이 표 검사에서 한 번 실패해(표지 `assert 1 == 2`는 pytest가 풀어 쓴 줄, 고친 코드를 가리키던 기존 표 둘의 원문 어긋남) 표지를 단언 메시지로 바꾸고 `ingest_mutations.toml`(22개)과 `cleanup_mutations.toml`(21개)의 원문을 새 이름에 맞춰 다시 돌려 모두 기대대로임을 확인했다.
- `uv run python tools/sibling_overlap.py` 겹침 없음(종료 0).
- 전체 시험과 나머지 검사는 커밋이 부르는 pre-commit 러너로 갈음한다. 그 결과는 커밋 뒤 PR 본문에 적는다.

## 회고

후보 3개를 냈다. 판정은 승인 3, 기각 0, 넘김 0이다. 세 후보 모두 이 세션에서 반영하지 않고 회차만 센다(더하는 것이라 다섯 번째에 반영한다).

1. 첫 커밋 시도에서 전체 시험이 든 `parallel-checks`가 1109초를 다 돈 뒤에야 `mutation tables` 훅이 거부했다. 새 표의 표지 하나가 pytest가 풀어 쓴 단언 줄이었고, 이 브랜치가 이름을 바꾼 함수를 가리키던 기존 표 둘의 원문도 어긋나 있었다. 판정: 승인(회차로 세는 것). 사건은 위와 같고, 층은 훅 순서를 바꾸는 `.pre-commit-config.yaml`이며, 되돌림은 PR 하나다. 간 자리: `precommit-mutations-after-tests`가 12회차가 되었다.
2. 같은 거부의 표지 쪽 원인이다. 새 변이 표를 이름 없는 `--check`로 돌렸을 때는 표지의 품질 검사가 걸리지 않아, 커밋의 `--staged`에서야 `assert 1 == 2`가 거부되었다. 판정: 승인. 간 자리: `mutate-check-new-table-marker-quality`가 17회차가 되었다.
3. PR 직전 CodeRabbit CLI 리뷰가 시간당 한도를 써서, PR에 남긴 `@coderabbitai review`가 `Review rate limited`로 거절되었다. 체크 런은 건너뜀이었고 `wait_ci`가 종료 4로 "리뷰가 요청되지 않았다"고 끝나 다시 요청하라고 안내했다. 한도가 풀리기 전에 다시 요청해도 같은 답이 올 것이라 요청하지 않았다. 판정: 승인(도구의 안내가 틀린 사건이라 고침 종류이고, 사건 하나로 반영할 수 있지만 `tools/wait_ci.py`를 고치는 일은 이 PR의 범위 밖이라 대기열에 둔다). 간 자리: `wait-ci-coderabbit-file-limit`가 4회차가 되었다.

일지에만 남기는 것: 이 세션의 작업 가드(복합 명령, heredoc, `echo`를 막는 훅)는 거부 메시지를 그 자리에서 보여 주어 한 번 막힌 뒤 바로 갈아탔다. 이미 있는 훅이 막은 사건이라 기각이고 후보로 세지 않았다. PR 직전 리뷰가 잡은 사실 오류(정리 작업 오류 서술, 새 원본 미루기 분기)는 리뷰가 제 몫을 한 것이라 회차로 세지 않았다.

## 다음

- PR 166은 병합까지 이 세션이 맡는다. 티켓 05(`backup-folder-and-interrupted-backups`, 끊긴 도는 `backup` 행을 닫는 쪽)가 먼저 병합되어, 합치기에서 `JobQueue` 시험 파일 이름이 겹쳤다. 이 티켓의 시험은 `tests/adapters/test_job_queue_running_backup.py`로 옮겼다. 병합 뒤 이어서 할 `ready-for-agent` 티켓은 `06-backup-create-command`와 `09-backup-now-and-worker-backups`다.
- 06과 09가 `backup` 행을 넣는 쪽이다. 05가 닫는 쪽을 이미 병합했으므로 그 순서(닫는 쪽 먼저)는 지켜졌다.
- 명세 `.scratch/backup-upgrade/spec.md`의 "지금 코드에서는 수집의 세 자리" 문장이 새 원본을 가리키지 않고 끝난 수집 넷을 빠뜨렸다. 명세는 승인 대상이라 고치지 않았고 PR 166 본문에 적었다. 명세를 고칠 일이 생기면 함께 바로잡는다.
- 대기열: `precommit-mutations-after-tests`(12회차), `mutate-check-new-table-marker-quality`(17회차), `wait-ci-coderabbit-file-limit`(4회차)는 chore 배치로 모을 후보다. 앞의 둘은 회차 5 이상이라 chore 배치 조건에 이미 든다.
