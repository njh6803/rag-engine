# readonly-permission-test-fails-as-root: 파일을 읽기 전용으로 바꿔 쓰기 실패를 만드는 시험이 root로 도는 클라우드 컨테이너에서 실패해, 코드가 든 커밋이 훅에서 막혔다

**상태:** 닫힘 (`.scratch/harness/issues/rewrap-write-failure-test-as-root.md`, 2026-12-23, 그 시험이 파일을 읽기 전용으로 바꾸는 대신 도구가 파일을 쓰는 호출(`Path.write_bytes`)을 바꿔 끼워 그 파일에서만 권한 오류를 내게 고쳤다. 건너뛰게 만들지 않았고, 변이 표 `.scratch/harness/probes/rewrap_write_failure_mutations.toml`의 변이 둘이 기대대로 빨갰다. 같은 꼴의 시험은 `tests/` 아래에 더 없었다(그 티켓의 Comments))
**어디로:** `tests/tools/test_rewrap_comments.py`(`test_고쳐_쓰지_못하면_2로_알리고_다음_파일로_간다`가 파일 권한 비트에 기대지 않고 쓰기 실패를 만들게 고친다. 건너뛰게 만들지 않고, 고친 뒤 `tools/mutate.py`로 빨강을 본다)
**승인:** 자체 승인 2026-12-22, 1회차(고침이라 사건 하나로 반영한다. 글만 고치는 티켓의 범위 밖이라 그 세션에서 반영하지 않았다), 일지 2026-12-22-2301-group-kb-15-group-screen-text-matches-behavior.md, ADR 불필요

그 시험은 `locked.chmod(stat.S_IREAD)`로 파일을 읽기 전용으로 바꾼 뒤 `tools/rewrap_comments.py`의 `main`이 2를 돌려주는 것을 기대한다. root는 읽기 전용 파일에도 써서 `main`이 0을 돌려준다. 클라우드 세션의 컨테이너는 root로 돈다. group-kb 15 세션에서 커밋 훅의 pytest가 이 시험 하나로 빨갛게 끝났고(나머지 8766개는 통과), 전체 시험을 한 번 더 도는 데 27분쯤 들었다. 그 세션은 root의 파일 권한 무시 능력 둘을 뺀 채(`setpriv --bounding-set=-dac_override,-dac_read_search --inh-caps=-dac_override,-dac_read_search`) 커밋을 다시 돌려 지났다. 같은 꼴의 시험이 더 있는지는 그 전체 실행에서 실패한 것이 이 하나였다는 것으로만 안다.
