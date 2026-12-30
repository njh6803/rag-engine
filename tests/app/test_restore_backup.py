"""복원의 읽기 확인 여덟과 데이터베이스와 원본을 바꾸는 차례(backup-upgrade 티켓 07, 명세 "복원").

실제 임시 폴더의 백업 파일과 실제 zip 읽기, 실제 파일 저장소 위에서 돌린다. 도구(`pg_restore`,
`psql`)와 데이터베이스를 읽는 쪽만 시험이 정한 값을 내는 대역이다. 확인 하나가 어긋나면 어떤 것도
바꾸지 않았다는 것을 도구와 파일 저장소가 불린 기록으로 본다.
"""

import json
import zipfile
from collections.abc import Generator, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from tests.support.restore_files import BLOB_KEY, DOC, JOB_ID, STEM, BackupSpec, write_backup

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.blob_store import LocalBlobTarget
from rag_engine.adapters.postgres.restore_touch import PostgresRestoreTouch
from rag_engine.app.restore_backup import (
    RestoreBlobsFailed,
    RestoreDatabaseFailed,
    RestoreDeps,
    RestoreRefused,
    apply_restore,
    prepare_restore,
)
from rag_engine.domain.backup_restore import BlobUsage, DatabaseState, RestoreTouched
from rag_engine.domain.backups import BlobCopyError
from rag_engine.domain.errors import DatabaseToolError, DatabaseUnreachableError
from rag_engine.domain.ports import ToolStderr

HEAD = "0007"
CHAIN = ["0001", "0002", "0003", "0004", "0005", "0006", "0007"]
SERVER_RELEASE = "0.2.0"
DUMP = b"PGDMP-test-dump-bytes"
TOUCH_OUTPUT = (
    b"noise from the dump\n"
    b'RESTORE-TOUCH {"paused_sources": ["docs"], "already_paused_sources": [],'
    b' "disabled_schedules": ["daily"], "already_disabled_schedules": ["off"],'
    b' "disabled_evaluation_schedules": []}\n'
)


@dataclass
class FakeTools:
    """`DatabaseTools`의 대역. 받은 덤프 바이트와 넣은 SQL을 적어 둔다."""

    verify_error: Exception | None = None
    restore_error: Exception | None = None
    restore_output: bytes = TOUCH_OUTPUT
    verified: list[bytes] = field(default_factory=lambda: [])
    restored: list[bytes] = field(default_factory=lambda: [])
    restore_sql: list[str | None] = field(default_factory=lambda: [])
    stderr_choices: list[ToolStderr] = field(default_factory=lambda: [])

    def dump(self, **_: object) -> Generator[bytes, None, None]:
        raise NotImplementedError

    def verify(self, dump: Iterable[bytes], *, stderr: ToolStderr = ToolStderr.DISCARD) -> None:
        self.verified.append(b"".join(dump))
        self.stderr_choices.append(stderr)
        if self.verify_error is not None:
            raise self.verify_error

    def restore(
        self,
        dump: Iterable[bytes],
        *,
        after_dump_sql: str | None = None,
        stderr: ToolStderr = ToolStderr.DISCARD,
    ) -> bytes:
        self.restored.append(b"".join(dump))
        self.restore_sql.append(after_dump_sql)
        self.stderr_choices.append(stderr)
        if self.restore_error is not None:
            raise self.restore_error
        return self.restore_output


@dataclass
class FakeProbe:
    state: DatabaseState = field(default_factory=lambda: DatabaseState("rag", HEAD, 12))
    others: int = 0
    unreachable: bool = False

    async def read_state(self, head_revision: str) -> DatabaseState:
        if self.unreachable:
            raise DatabaseUnreachableError
        return self.state

    async def other_connections(self) -> int:
        return self.others


class FakeBlobs:
    """파일 저장소의 대역. 실제 `LocalBlobTarget`을 감싸고 확인 7의 값을 시험이 정한다."""

    def __init__(self, root: Path) -> None:
        self.real = LocalBlobTarget(root)
        self.writable = True
        self.usage_value = BlobUsage(3, 1000, 1_000_000)
        self.calls: list[str] = []
        self.fail_clear = False
        self.fail_write_after = -1
        self._written = 0

    def check_writable(self) -> None:
        self.calls.append("check_writable")
        if not self.writable:
            raise BlobCopyError("쓸 수 없다")

    def usage(self) -> BlobUsage:
        self.calls.append("usage")
        return self.usage_value

    def clear(self) -> None:
        self.calls.append("clear")
        if self.fail_clear:
            raise BlobCopyError("지우지 못했다")
        self.real.clear()

    def write(self, key: str, chunks: Iterable[bytes], *, sha256: str, size: int) -> None:
        self.calls.append("write")
        if self._written == self.fail_write_after:
            raise BlobCopyError("쓰지 못했다")
        self._written += 1
        self.real.write(key, chunks, sha256=sha256, size=size)


@dataclass
class World:
    root: Path
    data: Path
    tools: FakeTools
    probe: FakeProbe
    blobs: FakeBlobs
    server_release: str = SERVER_RELEASE
    chain: list[str] = field(default_factory=lambda: list(CHAIN))

    def deps(self) -> RestoreDeps:
        return RestoreDeps(
            folder=LocalBackupFolder(self.root),
            tools=self.tools,
            blobs=self.blobs,
            probe=self.probe,
            touch=PostgresRestoreTouch(),
            head_revision=HEAD,
            revision_chain=self.chain,
            server_release=self.server_release,
        )

    def put(self, spec: BackupSpec | None = None) -> Path:
        return write_backup(self.root, spec or BackupSpec(dump=DUMP))

    def untouched(self) -> bool:
        """도구도 파일 저장소도 바꾸는 일을 하나도 부르지 않았다."""
        return (
            not self.tools.restored
            and "clear" not in self.blobs.calls
            and "write" not in self.blobs.calls
        )


@pytest.fixture
def world(tmp_path: Path) -> World:
    root = tmp_path / "backups"
    root.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    return World(root, data, FakeTools(), FakeProbe(), FakeBlobs(data))


async def _refusal(world: World, name: str = STEM.backup_name) -> str:
    with pytest.raises(RestoreRefused) as caught:
        await prepare_restore(world.deps(), name)
    assert world.untouched()
    return str(caught.value)


# --- 계획 ---------------------------------------------------------------------------------


async def test_온전한_백업은_덮어쓸_것을_보일_계획을_낸다(world: World) -> None:
    world.put()

    plan = await prepare_restore(world.deps(), STEM.backup_name)

    assert plan.stem == STEM
    assert plan.header.release == "0.1.0"
    assert plan.header.schema_revision == "0007"
    assert plan.header.job_id == JOB_ID
    assert plan.database == DatabaseState("rag", HEAD, 12)
    assert plan.current_blobs == BlobUsage(3, 1000, 1_000_000)
    assert plan.backup_blob_count == 1
    assert plan.backup_blob_bytes == len(b"uploaded original")
    assert world.untouched()


async def test_덤프는_pg_restore로_끝까지_풀어_보고_도구의_글은_터미널로_보낸다(
    world: World,
) -> None:
    world.put()

    await prepare_restore(world.deps(), STEM.backup_name)

    assert world.tools.verified == [DUMP]
    assert world.tools.stderr_choices == [ToolStderr.TERMINAL]


async def test_원본이_없는_백업도_계획을_낸다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, blobs={}))

    plan = await prepare_restore(world.deps(), STEM.backup_name)

    assert (plan.backup_blob_count, plan.backup_blob_bytes) == (0, 0)


async def test_데이터베이스에_닿지_못하면_닿지_못함을_올린다(world: World) -> None:
    world.put()
    world.probe.unreachable = True

    with pytest.raises(DatabaseUnreachableError):
        await prepare_restore(world.deps(), STEM.backup_name)
    assert world.untouched()


async def test_이_서버의_개발_번호_영점영점영이면_릴리스를_견주지_않는다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, release="9.9.9"))
    world.server_release = "0.0.0"

    await prepare_restore(world.deps(), STEM.backup_name)


# --- 확인 1: 이름 --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "../rag-engine-20261206T170000Z-command.backup",
        "backup.backup",
        "rag-engine-20261206T170000Z-command.backup.partial",
        "rag-engine-20261206T170000Z-command.failed.json",
        "sub/rag-engine-20261206T170000Z-command.backup",
        "",
    ],
)
async def test_백업_파일의_이름_꼴이_아니면_파일_시스템에_닿기_전에_거절한다(
    world: World, name: str
) -> None:
    world.put()

    message = await _refusal(world, name)

    assert "이름" in message
    assert world.probe.others == 0


async def test_백업_폴더에_그_이름의_파일이_없으면_거절한다(world: World) -> None:
    assert "찾지 못" in await _refusal(world)


async def test_폴더가_그_이름을_차지하고_있으면_백업이_없다고_거절한다(world: World) -> None:
    (world.root / STEM.backup_name).mkdir()

    assert "찾지 못" in await _refusal(world)


# --- 확인 2: zip과 멤버 이름 -------------------------------------------------------------


async def test_zip이_아니면_거절한다(world: World) -> None:
    (world.root / STEM.backup_name).write_bytes(b"not a zip")

    assert "zip" in await _refusal(world)


async def test_끝이_잘린_파일은_거절한다(world: World) -> None:
    path = world.put()
    path.write_bytes(path.read_bytes()[:-40])

    assert "zip" in await _refusal(world)


@pytest.mark.parametrize(
    "member",
    ["../escape.txt", "/etc/passwd", "notes.txt", "blobs/not-a-uuid/x", f"blobs/{DOC}/UPPER"],
)
async def test_아는_이름이_아닌_멤버가_하나라도_있으면_거절한다(world: World, member: str) -> None:
    world.put(BackupSpec(dump=DUMP, extra_members={member: b"x"}))

    assert "모르는 이름" in await _refusal(world)


async def test_같은_이름의_멤버가_두_번_있으면_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, duplicate_dump=True))

    assert "두 번" in await _refusal(world)


async def test_머리_정보가_없는_백업은_거절한다(world: World) -> None:
    path = world.root / STEM.backup_name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("database.pgdump", DUMP)
        archive.writestr("checksums.json", b"{}")

    assert "manifest.json" in await _refusal(world)


async def test_머리_정보를_읽을_수_없으면_거절한다(world: World) -> None:
    path = world.root / STEM.backup_name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", b"not json")
        archive.writestr("database.pgdump", DUMP)
        archive.writestr("checksums.json", b"{}")

    assert "머리 정보" in await _refusal(world)


# --- 확인 3, 4, 5: 제품과 형식, 모양 번호, 릴리스 ---------------------------------------


async def test_다른_제품의_파일은_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, product="other-product"))

    assert "rag-engine" in await _refusal(world)


async def test_더_큰_형식은_이_서버보다_새_릴리스가_만든_백업이라며_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, format=2))

    message = await _refusal(world)

    assert "새 릴리스" in message


async def test_형식_번호가_이_서버의_것보다_작아도_모르는_형식으로_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, format=0))

    assert "형식" in await _refusal(world)


async def test_이_서버가_모르는_모양_번호는_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, revision="0099"))

    message = await _refusal(world)

    assert "0099" in message
    assert "모양 번호" in message


async def test_예약_표가_없던_모양_번호는_백업_명령이_없던_릴리스의_데이터라며_거절한다(
    world: World,
) -> None:
    world.put(BackupSpec(dump=DUMP, revision="0006"))

    message = await _refusal(world)

    assert "백업 명령이 없던 릴리스" in message


async def test_더_새_릴리스가_만든_백업은_모양_번호가_같아도_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, release="0.3.0"))

    message = await _refusal(world)

    assert "0.3.0" in message
    assert SERVER_RELEASE in message


async def test_릴리스_번호가_꼴에_맞지_않으면_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, release="banana"))

    assert "릴리스 번호" in await _refusal(world)


async def test_확인이_겹치면_차례가_앞선_것의_까닭을_낸다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, product="other", revision="0099", release="9.0.0"))

    assert "rag-engine" in await _refusal(world)


# --- 확인 6: 확인값과 덤프 ----------------------------------------------------------------


async def test_멤버의_바이트_하나가_바뀌면_거절한다(world: World) -> None:
    path = world.put(BackupSpec(dump=b"A" * 5000))
    data = bytearray(path.read_bytes())
    data[data.index(b"A" * 100) + 50] = ord("B")
    path.write_bytes(bytes(data))

    assert "database.pgdump" in await _refusal(world)


async def test_확인값의_sha256이_다르면_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, wrong_sha256={"database.pgdump": "0" * 64}))

    assert "database.pgdump" in await _refusal(world)


async def test_확인값의_바이트_수가_다르면_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, wrong_size={BLOB_KEY: 1}))

    assert BLOB_KEY in await _refusal(world)


async def test_확인값에_빠진_멤버가_있으면_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, omit_from_checksums=(BLOB_KEY,)))

    assert BLOB_KEY in await _refusal(world)


async def test_확인값에_적힌_멤버가_파일에_없으면_거절한다(world: World) -> None:
    extra = {
        "finished_at": "2026-12-06T17:00:01Z",
        "members": [
            {
                "name": f"blobs/{DOC}/ffffffff-0000-0000-0000-000000000009",
                "sha256": "0" * 64,
                "bytes": 1,
            }
        ],
    }
    world.put(BackupSpec(dump=DUMP, checksums_text=json.dumps(extra).encode()))

    assert "확인값" in await _refusal(world)


async def test_확인값_파일을_읽을_수_없으면_거절한다(world: World) -> None:
    world.put(BackupSpec(dump=DUMP, checksums_text=b"not json"))

    assert "확인값" in await _refusal(world)


async def test_덤프가_끝까지_풀리지_않으면_도구의_이름과_종료_코드를_담아_거절한다(
    world: World,
) -> None:
    world.put()
    world.tools.verify_error = DatabaseToolError("pg_restore", 1)

    message = await _refusal(world)

    assert "pg_restore" in message
    assert "1" in message


# --- 확인 7: 파일 저장소 -------------------------------------------------------------------


async def test_파일_저장소에_쓸_수_없으면_거절한다(world: World) -> None:
    world.put()
    world.blobs.writable = False

    assert "파일 저장소" in await _refusal(world)


async def test_원본의_크기_합이_쓰는_자리와_남은_자리의_합_이상이면_거절한다(world: World) -> None:
    world.put()
    size = len(b"uploaded original")
    world.blobs.usage_value = BlobUsage(1, 5, size - 5)

    assert "자리" in await _refusal(world)


async def test_원본의_크기_합이_합보다_작으면_받는다(world: World) -> None:
    world.put()
    size = len(b"uploaded original")
    world.blobs.usage_value = BlobUsage(1, 5, size - 4)

    await prepare_restore(world.deps(), STEM.backup_name)


# --- 확인 8: 다른 접속 ---------------------------------------------------------------------


async def test_다른_접속이_있으면_서버와_작업자를_멈추는_명령과_함께_거절한다(world: World) -> None:
    world.put()
    world.probe.others = 2

    message = await _refusal(world)

    assert "docker compose stop server worker admin" in message
    assert "2" in message


# --- 바꾸기 --------------------------------------------------------------------------------


async def test_복원은_덤프를_넣고_원본을_비운_뒤_채우고_손댄_이름을_읽는다(world: World) -> None:
    world.put()
    plan = await prepare_restore(world.deps(), STEM.backup_name)
    world.blobs.calls.clear()

    result = await apply_restore(world.deps(), plan)

    assert world.tools.restored == [DUMP]
    assert world.tools.restore_sql[0] == PostgresRestoreTouch().sql(JOB_ID)
    assert world.blobs.calls == ["clear", "write"]
    assert (world.data / BLOB_KEY).read_bytes() == b"uploaded original"
    assert result.touched == RestoreTouched(("docs",), (), ("daily",), ("off",))
    assert (result.blob_count, result.blob_bytes) == (1, len(b"uploaded original"))
    assert world.tools.stderr_choices[-1] is ToolStderr.TERMINAL


async def test_이전에_있던_원본은_남지_않는다(world: World) -> None:
    world.put()
    leftover = world.data / "blobs" / DOC / "bbbbbbbb-0000-0000-0000-00000000000f"
    leftover.parent.mkdir(parents=True)
    leftover.write_bytes(b"added after the backup")
    plan = await prepare_restore(world.deps(), STEM.backup_name)

    await apply_restore(world.deps(), plan)

    assert not leftover.exists()


async def test_데이터베이스_도구가_실패하면_원본은_건드리지_않는다(world: World) -> None:
    world.put()
    plan = await prepare_restore(world.deps(), STEM.backup_name)
    world.blobs.calls.clear()
    world.tools.restore_error = DatabaseToolError("psql", 3)

    with pytest.raises(RestoreDatabaseFailed) as caught:
        await apply_restore(world.deps(), plan)

    assert "psql" in str(caught.value)
    assert "3" in str(caught.value)
    assert world.blobs.calls == []


async def test_준비한_뒤_덤프가_바뀌면_도구에_넘기는_흐름이_끝에서_실패하고_원본은_그대로다(
    world: World,
) -> None:
    path = world.put()
    plan = await prepare_restore(world.deps(), STEM.backup_name)
    world.blobs.calls.clear()
    path.unlink()
    write_backup(world.root, BackupSpec(dump=b"another dump"))

    with pytest.raises(RestoreDatabaseFailed) as caught:
        await apply_restore(world.deps(), plan)

    assert "바뀌" in str(caught.value)
    assert world.blobs.calls == []


async def test_손댄_이름을_읽지_못해도_복원은_끝까지_가고_이름만_비어_있다(world: World) -> None:
    world.put()
    plan = await prepare_restore(world.deps(), STEM.backup_name)
    world.tools.restore_output = b"no marker\n"

    result = await apply_restore(world.deps(), plan)

    assert result.touched is None
    assert (world.data / BLOB_KEY).exists()


async def test_원본을_비우지_못하면_데이터베이스는_복원됐고_다시_돌리라고_알린다(
    world: World,
) -> None:
    world.put()
    plan = await prepare_restore(world.deps(), STEM.backup_name)
    world.blobs.fail_clear = True

    with pytest.raises(RestoreBlobsFailed) as caught:
        await apply_restore(world.deps(), plan)

    assert "데이터베이스는 복원됐" in str(caught.value)
    assert "같은 명령을 다시 돌리면" in str(caught.value)


async def test_원본을_채우다_실패하면_데이터베이스는_복원됐다고_알린다(world: World) -> None:
    world.put()
    plan = await prepare_restore(world.deps(), STEM.backup_name)
    world.blobs.fail_write_after = 0

    with pytest.raises(RestoreBlobsFailed) as caught:
        await apply_restore(world.deps(), plan)

    assert "데이터베이스" in str(caught.value)


async def test_준비한_뒤_원본이_바뀌었으면_원본_단계에서_실패한다(world: World) -> None:
    path = world.put()
    plan = await prepare_restore(world.deps(), STEM.backup_name)
    path.unlink()
    write_backup(world.root, BackupSpec(dump=DUMP, blobs={BLOB_KEY: b"changed original!"}))

    with pytest.raises(RestoreBlobsFailed):
        await apply_restore(world.deps(), plan)

    assert not (world.data / BLOB_KEY).exists()
