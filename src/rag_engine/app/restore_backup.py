"""백업 파일로 되돌리기(backup-upgrade 명세 "복원", "복원이 데이터에 손대는 것").

차례는 둘로 나뉜다. `prepare_restore`는 읽기만 하는 확인 여덟을 하고, 하나라도 어긋나면 까닭을 담은
`RestoreRefused`를 올린다. 이때까지 데이터베이스도 파일 저장소도 바꾸지 않는다. 통과하면 덮어쓸 것을
보일 계획(`RestorePlan`)을 낸다. `apply_restore`는 계획대로 데이터베이스를 한 트랜잭션으로 바꾸고
(덤프와 손대기), 그 뒤에 원본을 비우고 채운다.

확인 차례: 1 이름, 2 zip과 멤버 이름, 3 제품과 형식, 4 모양 번호, 5 릴리스, 6 확인값과 덤프, 7 파일
저장소, 8 다른 접속. 앞선 확인이 어긋나면 그 까닭만 낸다. 이름 확인(1)과 같은 차례에서 덮어쓸
데이터베이스의 모습(모양 번호, 문서 수)을 먼저 읽는다. 닿지 못하면 `DatabaseUnreachableError`다.

데이터베이스를 먼저 바꾸는 까닭은 실패했을 때의 상태다. 데이터베이스 단계가 실패하면 아무것도
바뀌지 않는다(`RestoreDatabaseFailed`). 원본 단계가 실패하면 데이터베이스는 복원됐고 원본만 덜 찬
상태다(`RestoreBlobsFailed`). 같은 명령을 다시 돌리면 처음부터 다시 복원해 맞춘다.

도구가 표준 오류에 낸 글은 이 모듈이 읽지 않는다. 명령을 친 사람의 터미널에 그대로 보인다(원칙 V).
거절 문구와 오류에는 도구의 이름과 종료 코드, 멤버 이름과 수만 싣는다.

라이브러리의 "모두 풀기"를 쓰지 않는다. 멤버 이름을 꼴과 대 본 뒤 하나씩 읽고, 읽은 바이트의
sha256과 수를 `checksums.json`과 견준다. 디스크 입출력과 도구를 기다리는 일은 스레드로 넘겨 이벤트
루프를 막지 않는다.
"""

import asyncio
import hashlib
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Final

from rag_engine.domain.backup_restore import (
    BackupChecksums,
    BlobUsage,
    DatabaseState,
    MemberChecksum,
    RestoreTouched,
    RevisionVerdict,
    backup_is_newer_release,
    is_blob_member,
    is_known_member,
    judge_revision,
    parse_checksums,
)
from rag_engine.domain.backups import (
    CHECKSUMS_MEMBER,
    DATABASE_MEMBER,
    HEADER_FORMAT,
    MANIFEST_MEMBER,
    PRODUCT,
    BackupArchiveError,
    BackupFolderError,
    BackupHeader,
    BackupHeaderError,
    BackupNotFoundError,
    BackupShape,
    BackupStem,
    BlobCopyError,
    parse_backup_file_name,
)
from rag_engine.domain.errors import DatabaseToolError
from rag_engine.domain.ports import (
    BackupArchive,
    BackupFolder,
    BlobRestoreTarget,
    DatabaseTools,
    RestoreProbe,
    RestoreTouch,
    ToolStderr,
)

# 머리 정보는 4KiB를 넘지 않는다(`BackupHeader`). 확인값 파일은 원본마다 한 줄이라 넉넉히 잡는다.
_MANIFEST_LIMIT: Final = 4096
_CHECKSUMS_LIMIT: Final = 64 * 1024 * 1024
_STOP_COMMAND: Final = "docker compose stop server worker admin"
# 거절 문구에 멤버 이름을 실을 때 자르는 글자 수. 이름은 사람이 둔 파일에서 온 값이다.
_NAME_LIMIT: Final = 80
_REQUIRED_MEMBERS: Final = (MANIFEST_MEMBER, DATABASE_MEMBER, CHECKSUMS_MEMBER)


class RestoreRefused(Exception):
    """읽기 확인 하나가 어긋났다. 메시지는 명령을 친 사람에게 그대로 찍는 문장이다. 아무것도 바꾸지
    않았다."""


class RestoreDatabaseFailed(Exception):
    """데이터베이스를 바꾸다 실패했다. 데이터베이스와 파일 저장소는 복원 전 그대로다."""


class RestoreBlobsFailed(Exception):
    """데이터베이스는 복원됐고 원본을 비우거나 채우다 실패했다."""


@dataclass(frozen=True, slots=True)
class RestoreDeps:
    folder: BackupFolder
    tools: DatabaseTools
    blobs: BlobRestoreTarget
    probe: RestoreProbe
    touch: RestoreTouch
    # 이 서버의 마이그레이션 사슬의 끝과 전체, 그리고 이 서버의 릴리스 번호.
    head_revision: str
    revision_chain: Sequence[str]
    server_release: str


@dataclass(frozen=True, slots=True)
class RestorePlan:
    """확인을 모두 통과한 복원. 덮어쓸 것을 보이는 데 필요한 값과 바꾸는 단계가 쓸 값을 든다."""

    stem: BackupStem
    header: BackupHeader
    checksums: BackupChecksums
    database: DatabaseState
    current_blobs: BlobUsage
    blob_members: tuple[str, ...]
    backup_blob_bytes: int

    @property
    def backup_blob_count(self) -> int:
        return len(self.blob_members)


@dataclass(frozen=True, slots=True)
class RestoreResult:
    """복원이 끝났다. `touched`는 손댄 이름이고 읽지 못했으면 `None`이다."""

    touched: RestoreTouched | None
    blob_count: int
    blob_bytes: int


@dataclass(frozen=True, slots=True)
class _Inspection:
    header: BackupHeader
    checksums: BackupChecksums
    blob_members: tuple[str, ...]
    blob_bytes: int
    current_blobs: BlobUsage


async def prepare_restore(deps: RestoreDeps, name: str) -> RestorePlan:
    """읽기만 하는 확인 여덟을 하고 덮어쓸 것을 보일 계획을 낸다. 어긋나면 `RestoreRefused`이고,
    데이터베이스에 닿지 못하면 `DatabaseUnreachableError`가 그대로 올라온다."""
    stem = _stem_of(name)
    database = await deps.probe.read_state(deps.head_revision)
    inspection = await asyncio.to_thread(_inspect, deps, stem)
    others = await deps.probe.other_connections()
    if others > 0:
        raise RestoreRefused(
            f"그 데이터베이스에 다른 접속이 {others}개 있습니다. 서버와 작업자를 먼저 멈추세요: "
            f"`{_STOP_COMMAND}`"
        )
    return RestorePlan(
        stem=stem,
        header=inspection.header,
        checksums=inspection.checksums,
        database=database,
        current_blobs=inspection.current_blobs,
        blob_members=inspection.blob_members,
        backup_blob_bytes=inspection.blob_bytes,
    )


async def apply_restore(deps: RestoreDeps, plan: RestorePlan) -> RestoreResult:
    """계획대로 데이터베이스를 바꾸고 원본을 비운 뒤 채운다. 데이터베이스 단계가 실패하면
    `RestoreDatabaseFailed`, 그 뒤 원본 단계가 실패하면 `RestoreBlobsFailed`다."""
    return await asyncio.to_thread(_apply, deps, plan)


# --- 확인 1: 이름 ----------------------------------------------------------------------------


def _stem_of(name: str) -> BackupStem:
    parsed = parse_backup_file_name(name)
    if parsed is None or parsed[1] is not BackupShape.BACKUP:
        raise RestoreRefused(
            "백업 파일의 이름이 아닙니다. 백업 폴더의 다 된 백업 파일 이름"
            "(rag-engine-<시각>-<꼬리>.backup)을 그대로 쓰세요. 경로는 받지 않습니다"
        )
    return parsed[0]


# --- 확인 2에서 7 ---------------------------------------------------------------------------


def _inspect(deps: RestoreDeps, stem: BackupStem) -> _Inspection:
    try:
        archive = deps.folder.open_archive(stem)
    except BackupNotFoundError:
        raise RestoreRefused(
            "백업 폴더에서 그 이름의 백업 파일을 찾지 못했습니다. 백업 폴더 바로 아래의 보통 파일만"
            " 받습니다"
        ) from None
    except BackupArchiveError:
        raise RestoreRefused(
            "백업 파일이 zip으로 열리지 않습니다. 끝이 잘렸거나 깨진 파일일 수 있습니다"
        ) from None
    except BackupFolderError:
        raise RestoreRefused("백업 파일을 읽지 못했습니다") from None
    try:
        return _inspect_archive(deps, archive)
    except BackupArchiveError:
        raise RestoreRefused("백업 파일을 읽다가 깨진 곳을 찾았습니다") from None
    finally:
        archive.close()


def _inspect_archive(deps: RestoreDeps, archive: BackupArchive) -> _Inspection:
    names = archive.member_names()
    _check_member_names(names)
    header = _read_header(archive)
    _check_product_and_format(header)
    _check_revision(deps, header)
    _check_release(deps, header)
    checksums = _check_checksums(archive, names)
    _check_dump(deps, archive)
    blob_members = tuple(name for name in names if is_blob_member(name))
    blob_bytes = sum(checksums.members[name].size for name in blob_members)
    current = _check_blob_space(deps, blob_bytes)
    return _Inspection(header, checksums, blob_members, blob_bytes, current)


def _shown(name: str) -> str:
    text = ascii(name)
    return text if len(text) <= _NAME_LIMIT else text[:_NAME_LIMIT] + "..."


def _check_member_names(names: Sequence[str]) -> None:
    for name in names:
        if not is_known_member(name):
            raise RestoreRefused(
                f"백업 파일에 모르는 이름의 멤버가 있습니다: {_shown(name)}. 이 서버가 만든 백업이"
                " 아니거나 파일이 바뀌었습니다"
            )
    for name, count in Counter(names).items():
        if count > 1:
            raise RestoreRefused(f"백업 파일에 같은 이름의 멤버가 두 번 있습니다: {_shown(name)}")
    for required in _REQUIRED_MEMBERS:
        if required not in names:
            raise RestoreRefused(f"백업 파일에 {required} 멤버가 없습니다")


def _read_header(archive: BackupArchive) -> BackupHeader:
    try:
        return BackupHeader.parse(archive.read_small(MANIFEST_MEMBER, _MANIFEST_LIMIT))
    except BackupHeaderError:
        raise RestoreRefused("머리 정보(manifest.json)를 읽을 수 없습니다") from None


def _check_product_and_format(header: BackupHeader) -> None:
    if header.product != PRODUCT:
        raise RestoreRefused(f"{PRODUCT}가 만든 백업 파일이 아닙니다")
    if header.format > HEADER_FORMAT:
        raise RestoreRefused(
            f"이 서버보다 새 릴리스가 만든 백업입니다(백업 파일 형식 {header.format}, 이 서버는"
            f" {HEADER_FORMAT}). 이 서버를 올린 뒤에 복원하세요"
        )
    if header.format != HEADER_FORMAT:
        raise RestoreRefused(f"이 서버가 모르는 백업 파일 형식입니다(형식 {header.format})")


def _check_revision(deps: RestoreDeps, header: BackupHeader) -> None:
    verdict = judge_revision(header.schema_revision, deps.revision_chain)
    if verdict is RevisionVerdict.UNKNOWN:
        raise RestoreRefused(
            f"이 서버가 모르는 모양 번호({header.schema_revision})의 백업입니다. 이 서버보다 새"
            " 릴리스가 만든 백업일 수 있습니다"
        )
    if verdict is RevisionVerdict.BEFORE_BACKUPS:
        raise RestoreRefused(
            "백업 명령이 없던 릴리스의 데이터라 이 명령으로 복원하지 않습니다"
            f"(모양 번호 {header.schema_revision})"
        )


def _check_release(deps: RestoreDeps, header: BackupHeader) -> None:
    try:
        newer = backup_is_newer_release(header.release, deps.server_release)
    except ValueError:
        raise RestoreRefused("백업의 릴리스 번호를 읽을 수 없습니다") from None
    if newer:
        raise RestoreRefused(
            f"이 서버(릴리스 {deps.server_release})보다 새 릴리스({header.release})가 만든"
            " 백업입니다. 모양 번호가 같아도 데이터의 뜻이 바뀌었을 수 있어 받지 않습니다."
            " 이 서버를 올린 뒤에 복원하세요"
        )


def _digest(chunks: Iterable[bytes]) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    for chunk in chunks:
        digest.update(chunk)
        size += len(chunk)
    return digest.hexdigest(), size


def _check_checksums(archive: BackupArchive, names: Sequence[str]) -> BackupChecksums:
    try:
        checksums = parse_checksums(archive.read_small(CHECKSUMS_MEMBER, _CHECKSUMS_LIMIT))
    except (ValueError, BackupArchiveError):
        raise RestoreRefused("확인값 파일(checksums.json)을 읽을 수 없습니다") from None
    present = [name for name in names if name != CHECKSUMS_MEMBER]
    for name in sorted(set(present) ^ set(checksums.members)):
        raise RestoreRefused(f"확인값 목록과 멤버가 맞지 않습니다: {_shown(name)}")
    for name in present:
        _check_member(archive, name, checksums.members[name])
    return checksums


def _check_member(archive: BackupArchive, name: str, expected: MemberChecksum) -> None:
    try:
        sha256, size = _digest(archive.chunks(name))
    except BackupArchiveError:
        raise RestoreRefused(f"{name}을 읽다가 깨졌습니다") from None
    if sha256 != expected.sha256 or size != expected.size:
        raise RestoreRefused(
            f"{name}의 내용이 확인값과 다릅니다. 바이트가 바뀌었거나 파일이 깨졌습니다"
        )


def _check_dump(deps: RestoreDeps, archive: BackupArchive) -> None:
    try:
        deps.tools.verify(archive.chunks(DATABASE_MEMBER), stderr=ToolStderr.TERMINAL)
    except DatabaseToolError as error:
        raise RestoreRefused(
            f"덤프를 끝까지 풀어 보지 못했습니다({_tool_state(error)}). 덤프가 잘렸거나 깨졌습니다"
        ) from None
    except BackupArchiveError:
        raise RestoreRefused("덤프를 읽다가 깨졌습니다") from None


def _tool_state(error: DatabaseToolError) -> str:
    if error.exit_code is None:
        return f"{error.tool}를 띄우지 못했습니다"
    return f"{error.tool} 종료 코드 {error.exit_code}"


def _check_blob_space(deps: RestoreDeps, blob_bytes: int) -> BlobUsage:
    try:
        deps.blobs.check_writable()
        usage = deps.blobs.usage()
    except BlobCopyError:
        raise RestoreRefused(
            "파일 저장소에 쓸 수 없습니다. 데이터 폴더가 붙어 있고 쓸 수 있는지 보세요"
        ) from None
    available = usage.used_bytes + usage.free_bytes
    if blob_bytes >= available:
        raise RestoreRefused(
            f"파일 저장소에 자리가 모자랍니다(백업의 원본 {blob_bytes}바이트, 지금 원본을 비운 뒤"
            f" 쓸 수 있는 자리 {available}바이트)"
        )
    return usage


# --- 바꾸기 ----------------------------------------------------------------------------------


def _apply(deps: RestoreDeps, plan: RestorePlan) -> RestoreResult:
    try:
        archive = deps.folder.open_archive(plan.stem)
    except BackupFolderError:
        raise RestoreDatabaseFailed(
            "백업 파일을 다시 열지 못했습니다. 아무것도 바꾸지 않았습니다"
        ) from None
    try:
        output = _restore_database(deps, plan, archive)
        touched = _read_touched(deps, output)
        blob_bytes = _restore_blobs(deps, plan, archive)
    finally:
        archive.close()
    return RestoreResult(touched, plan.backup_blob_count, blob_bytes)


def _restore_database(deps: RestoreDeps, plan: RestorePlan, archive: BackupArchive) -> bytes:
    expected = plan.checksums.members[DATABASE_MEMBER]
    try:
        return deps.tools.restore(
            _verified(archive.chunks(DATABASE_MEMBER), expected),
            after_dump_sql=deps.touch.sql(plan.header.job_id),
            stderr=ToolStderr.TERMINAL,
        )
    except DatabaseToolError as error:
        raise RestoreDatabaseFailed(
            f"데이터베이스를 되돌리지 못했습니다({_tool_state(error)})."
            " 데이터베이스와 파일 저장소는 복원 전 그대로입니다"
        ) from None
    except BackupFolderError:
        raise RestoreDatabaseFailed(
            "백업 파일이 확인한 뒤에 바뀌었거나 깨졌습니다. 데이터베이스와 파일 저장소는 복원 전"
            " 그대로입니다"
        ) from None


def _verified(chunks: Iterator[bytes], expected: MemberChecksum) -> Iterator[bytes]:
    """덤프의 조각을 그대로 내며 sha256과 수를 센다. 끝에서 확인값과 다르면 `BackupArchiveError`를
    올려 도구가 데이터베이스를 바꾸지 않고 끝나게 한다(도구는 끝에서 실패를 받는다)."""
    digest = hashlib.sha256()
    size = 0
    for chunk in chunks:
        digest.update(chunk)
        size += len(chunk)
        yield chunk
    if digest.hexdigest() != expected.sha256 or size != expected.size:
        raise BackupArchiveError("덤프가 확인값과 다르다")


def _read_touched(deps: RestoreDeps, output: bytes) -> RestoreTouched | None:
    try:
        return deps.touch.read(output)
    except ValueError:
        return None


def _restore_blobs(deps: RestoreDeps, plan: RestorePlan, archive: BackupArchive) -> int:
    total = 0
    try:
        deps.blobs.clear()
        for name in plan.blob_members:
            entry = plan.checksums.members[name]
            deps.blobs.write(name, archive.chunks(name), sha256=entry.sha256, size=entry.size)
            total += entry.size
    except (BlobCopyError, BackupFolderError):
        raise RestoreBlobsFailed(
            "데이터베이스는 복원됐지만 원본을 비우거나 채우다 멈췄습니다. 원본이 덜 찬 상태입니다."
            " 같은 명령을 다시 돌리면 처음부터 다시 복원해 맞춥니다"
        ) from None
    return total
