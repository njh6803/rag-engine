"""복원이 백업 파일을 믿기 전에 대 보는 규칙과 복원이 남기는 것의 꼴(backup-upgrade 명세 "복원",
"복원이 데이터에 손대는 것").

이 모듈은 파일 시스템도 zip도 데이터베이스도 모른다. 멤버 이름과 확인값 글과 릴리스 번호와 모양
번호만 보고, 복원의 결과(`RestoreTouched`)가 어떤 칸을 갖는지만 안다.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from rag_engine.domain.backups import CHECKSUMS_MEMBER, DATABASE_MEMBER, MANIFEST_MEMBER
from rag_engine.domain.entities import JsonValue

# `backup_schedules` 표를 만드는 이 기능의 마이그레이션. 이보다 앞선 번호(`0006`까지)의 덤프에는 그
# 표가 없어 손대기의 SQL이 실패한다. 그런 릴리스에는 백업 명령이 없어 정상으로 만든 백업 파일에는
# 그 번호가 없다(명세 "복원"의 확인 4).
MIN_RESTORE_REVISION: Final = "0007"
# 개발 체크아웃의 릴리스 번호. 번호를 견주지 않는다.
_DEVELOPMENT_RELEASE: Final = (0, 0, 0)
_UUID: Final = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
# 멤버 이름 전체가 이 꼴이어야 한다. `$`는 끝의 줄바꿈을 받으므로 `fullmatch`로 맞춘다.
_BLOB_MEMBER: Final = re.compile(rf"blobs/{_UUID}/{_UUID}")
_FIXED_MEMBERS: Final = frozenset({MANIFEST_MEMBER, DATABASE_MEMBER, CHECKSUMS_MEMBER})
# `X.Y.Z`, `X.Y.Z-rc.N`, 그리고 패키지 정보가 정규화한 `X.Y.ZrcN`.
_RELEASE: Final = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)(?:-?rc\.?([0-9]+))?")
_SHA256: Final = re.compile(r"[0-9a-f]{64}")


def is_blob_member(name: str) -> bool:
    """멤버 이름이 `blobs/<문서 UUID>/<원본 UUID>`의 꼴인지 본다(소문자 UUID)."""
    return _BLOB_MEMBER.fullmatch(name) is not None


def is_known_member(name: str) -> bool:
    """복원이 아는 멤버 이름인지 본다. 아는 이름은 고정 셋과 원본의 꼴뿐이고, `../`이 들었거나
    절대 경로이거나 끝에 글자가 더 붙은 이름은 모른다(확인 2)."""
    return name in _FIXED_MEMBERS or is_blob_member(name)


def _parse_release(text: str) -> tuple[int, int, int, int | None] | None:
    matched = _RELEASE.fullmatch(text)
    if matched is None:
        return None
    candidate = None if matched[4] is None else int(matched[4])
    return int(matched[1]), int(matched[2]), int(matched[3]), candidate


def backup_is_newer_release(backup_release: str, server_release: str) -> bool:
    """백업을 만든 릴리스가 이 서버의 릴리스보다 새것이면 참이다(확인 5). 수로 견주고, 같은
    `X.Y.Z`에서는 출시 후보가 정식 릴리스보다 옛것이다. 어느 한쪽이 개발 체크아웃의 번호 `0.0.0`이면
    견주지 않는다. 이 서버의 번호가 꼴에 맞지 않으면 견주지 않고, 백업의 번호가 꼴에 맞지 않으면
    `ValueError`다."""
    backup = _parse_release(backup_release)
    if backup is None:
        raise ValueError("백업의 릴리스 번호를 읽을 수 없다")
    server = _parse_release(server_release)
    if server is None:
        return False
    if backup[:3] == _DEVELOPMENT_RELEASE or server[:3] == _DEVELOPMENT_RELEASE:
        return False
    return _order(backup) > _order(server)


def _order(release: tuple[int, int, int, int | None]) -> tuple[int, int, int, int, int]:
    """정식 릴리스가 같은 `X.Y.Z`의 어느 출시 후보보다 크도록 정렬 열쇠를 만든다."""
    major, minor, patch, candidate = release
    if candidate is None:
        return major, minor, patch, 1, 0
    return major, minor, patch, 0, candidate


class RevisionVerdict(StrEnum):
    """백업의 모양 번호를 복원이 받는지의 판정(확인 4)."""

    OK = "ok"
    UNKNOWN = "unknown"
    BEFORE_BACKUPS = "before_backups"


def judge_revision(revision: str, chain: Sequence[str]) -> RevisionVerdict:
    """모양 번호가 이 서버의 마이그레이션 사슬(`chain`, 처음부터 끝 차례)에 있고 `backup_schedules`
    표를 만드는 번호이거나 그 뒤의 번호인지 본다."""
    if revision not in chain:
        return RevisionVerdict.UNKNOWN
    if MIN_RESTORE_REVISION not in chain:
        raise ValueError("복원이 받는 가장 앞선 모양 번호가 이 서버의 사슬에 없다")
    if chain.index(revision) < chain.index(MIN_RESTORE_REVISION):
        return RevisionVerdict.BEFORE_BACKUPS
    return RevisionVerdict.OK


@dataclass(frozen=True, slots=True)
class MemberChecksum:
    """`checksums.json`이 적은 멤버 하나의 sha256(16진수)과 바이트 수."""

    sha256: str
    size: int


@dataclass(frozen=True, slots=True)
class BackupChecksums:
    """`checksums.json`의 내용. 멤버는 적힌 차례대로 이름을 열쇠로 든다."""

    members: Mapping[str, MemberChecksum]


def parse_checksums(data: bytes) -> BackupChecksums:
    """확인값 파일을 읽는다. 꼴이 틀리면 `ValueError`다."""
    try:
        body: JsonValue = json.loads(data)
    except (ValueError, RecursionError):
        raise ValueError("확인값 파일이 JSON이 아니다") from None
    if not isinstance(body, Mapping):
        raise ValueError("확인값 파일이 객체가 아니다")
    listed = body.get("members")
    if not isinstance(listed, list):
        raise ValueError("확인값 파일의 멤버 목록이 목록이 아니다")
    members: dict[str, MemberChecksum] = {}
    for item in listed:
        if not isinstance(item, Mapping):
            raise ValueError("확인값 파일의 멤버가 객체가 아니다")
        name, sha256, size = item.get("name"), item.get("sha256"), item.get("bytes")
        if not isinstance(name, str) or not isinstance(sha256, str):
            raise ValueError("확인값 파일의 멤버 칸이 글이 아니다")
        if _SHA256.fullmatch(sha256) is None:
            raise ValueError("확인값 파일의 sha256이 꼴에 맞지 않는다")
        if type(size) is not int or size < 0:
            raise ValueError("확인값 파일의 바이트 수가 0 이상의 정수가 아니다")
        if name in members:
            raise ValueError("확인값 파일에 같은 멤버가 두 번 있다")
        members[name] = MemberChecksum(sha256, size)
    return BackupChecksums(members)


@dataclass(frozen=True, slots=True)
class BlobUsage:
    """파일 저장소의 지금 원본의 수와 그것이 쓰는 바이트 수, 그 디스크의 남은 바이트 수."""

    count: int
    used_bytes: int
    free_bytes: int


@dataclass(frozen=True, slots=True)
class DatabaseState:
    """복원 명령이 덮어쓸 데이터베이스를 보고 읽은 것. `revision`은 모양 번호(표가 없는 빈
    데이터베이스는 `None`)이고, `document_count`는 모양 번호가 이 서버의 것과 같을 때만 센다."""

    name: str
    revision: str | None
    document_count: int | None


@dataclass(frozen=True, slots=True)
class RestoreTouched:
    """복원이 덤프를 넣은 같은 트랜잭션에서 손댄 것의 이름들(명세 "복원이 데이터에 손대는 것").
    복원이 일시 중지한 원천과 백업하기 전부터 일시 중지였던 원천, 복원이 꺼 둔 백업 예약과 전부터
    꺼져 있던 백업 예약이다. 운영자가 일부러 멈춰 둔 것까지 다시 켜지 않게 둘로 가른다. 복원이 꺼
    둔 평가 일정은 "평가 세트 / 지식베이스"의 이름으로 담는다."""

    paused_sources: tuple[str, ...] = ()
    already_paused_sources: tuple[str, ...] = ()
    disabled_schedules: tuple[str, ...] = ()
    already_disabled_schedules: tuple[str, ...] = ()
    disabled_evaluation_schedules: tuple[str, ...] = ()
