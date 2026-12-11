"""복원 시험이 백업 파일을 직접 짓는 도우미(backup-upgrade 티켓 07).

진짜 백업은 `backup create`가 만들지만, 거절 시험은 멤버를 일부러 틀리게 짠 파일이 필요하다.
압축하지 않는 zip에 멤버를 쓰되 머리 정보와 확인값을 시험이 고를 수 있게 한다.
"""

import hashlib
import json
import warnings
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from tests.support.fake_pg_tool import DEFAULT_DUMP

from rag_engine.domain.backups import (
    CHECKSUMS_MEMBER,
    DATABASE_MEMBER,
    MANIFEST_MEMBER,
    BackupStem,
)

DOC = "11111111-1111-1111-1111-111111111111"
BLOB_KEY = f"blobs/{DOC}/aaaaaaaa-0000-0000-0000-000000000001"
JOB_ID = UUID("01990000-0000-7000-8000-0000000000aa")
STARTED = datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC)
STEM = BackupStem(STARTED, "command")


@dataclass(slots=True)
class BackupSpec:
    """지을 백업 파일의 내용. 기본은 이 서버가 받는 온전한 백업이다."""

    release: str = "0.1.0"
    revision: str = "0007"
    format: int = 1
    product: str = "rag-engine"
    job_id: UUID = JOB_ID
    dump: bytes = DEFAULT_DUMP
    blobs: dict[str, bytes] = field(default_factory=lambda: {BLOB_KEY: b"uploaded original"})
    # 멤버 이름과 내용을 그대로 더한다(꼴이 틀린 이름을 시험한다).
    extra_members: dict[str, bytes] = field(default_factory=lambda: {})
    # 확인값 파일에 적을 값을 멤버마다 바꾼다(sha256 또는 바이트 수).
    wrong_sha256: dict[str, str] = field(default_factory=lambda: {})
    wrong_size: dict[str, int] = field(default_factory=lambda: {})
    # 확인값 파일에서 뺄 멤버와 확인값 파일 자체를 통째로 바꿀 글.
    omit_from_checksums: tuple[str, ...] = ()
    checksums_text: bytes | None = None
    duplicate_dump: bool = False

    def manifest(self) -> bytes:
        return json.dumps(
            {
                "format": self.format,
                "product": self.product,
                "release": self.release,
                "schema_revision": self.revision,
                "started_at": "2026-12-06T17:00:00Z",
                "trigger": "command",
                "job_id": str(self.job_id),
            }
        ).encode()


def _digest(data: bytes) -> dict[str, object]:
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def write_backup(root: Path, spec: BackupSpec | None = None, stem: BackupStem = STEM) -> Path:
    """`root` 아래에 `<줄기>.backup`을 짓고 그 경로를 낸다."""
    spec = spec or BackupSpec()
    members: dict[str, bytes] = {MANIFEST_MEMBER: spec.manifest(), DATABASE_MEMBER: spec.dump}
    members.update(spec.blobs)
    members.update(spec.extra_members)
    listed: list[dict[str, object]] = []
    for name, data in members.items():
        if name in spec.omit_from_checksums:
            continue
        entry = _digest(data)
        if name in spec.wrong_sha256:
            entry["sha256"] = spec.wrong_sha256[name]
        if name in spec.wrong_size:
            entry["bytes"] = spec.wrong_size[name]
        listed.append({"name": name, **entry})
    checksums = (
        spec.checksums_text
        if spec.checksums_text is not None
        else json.dumps({"finished_at": "2026-12-06T17:00:01Z", "members": listed}).encode()
    )
    path = root / stem.backup_name
    with (
        warnings.catch_warnings(),
        zipfile.ZipFile(path, "w", zipfile.ZIP_STORED, allowZip64=True) as archive,
    ):
        warnings.simplefilter("ignore", UserWarning)
        for name, data in members.items():
            archive.writestr(zipfile.ZipInfo(name), data)
        if spec.duplicate_dump:
            archive.writestr(zipfile.ZipInfo(DATABASE_MEMBER), spec.dump)
        archive.writestr(zipfile.ZipInfo(CHECKSUMS_MEMBER), checksums)
    return path
