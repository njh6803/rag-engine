"""백업 폴더의 이름과 줄기, 머리 정보, 실패 기록, 백업 작업의 옵션을 다룬다.

원천은 backup-upgrade 명세의 "백업 파일", "백업 폴더에 두는 것",
"한 번에 하나와 끊긴 백업"이다. 백업 폴더에는 세 꼴의 파일만 둔다. 다 된 백업 `<줄기>.backup`,
만드는 중인 파일 `<줄기>.backup.partial`, 실패 기록 `<줄기>.failed.json`이다. 줄기는 백업 하나의
이름에서 확장자를 뺀 앞부분이고 `rag-engine-<시각>-<꼬리>`다. 이 모듈은 파일 시스템을 모른다. 이름을
읽고 짓는 규칙과 JSON의 꼴만 안다.

머리 정보와 실패 기록은 칸을 더하는 것은 같은 `format`에서 하고 칸을 지우거나 뜻을 바꾸면 `format`을
올린다(원칙 VII).
"""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final
from uuid import UUID

from rag_engine.domain.entities import JsonValue
from rag_engine.domain.errors import JOB_ERROR_CODES, ErrorCode

PRODUCT: Final = "rag-engine"
HEADER_FORMAT: Final = 1
FAILURE_RECORD_FORMAT: Final = 1
# 백업 파일의 멤버 이름. 차례는 머리 정보, 덤프, 원본(`blobs/…`), 확인값이다("백업 파일").
MANIFEST_MEMBER: Final = "manifest.json"
DATABASE_MEMBER: Final = "database.pgdump"
CHECKSUMS_MEMBER: Final = "checksums.json"
# 자리 미리 보기의 여유. 가장 최근에 다 된 백업의 크기에 이 비율을 더한다("백업을 만드는 차례").
FREE_SPACE_MARGIN_PERCENT: Final = 10
# 줄기의 시각을 적는 꼴. 백업을 시작한 때를 UTC로 적는다.
_STEM_TIME_FORMAT: Final = "%Y%m%dT%H%M%SZ"
# JSON 안의 시각. 줄기와 달리 사람이 읽는 ISO 8601이다.
_JSON_TIME_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"
_TAIL: Final = r"[a-z0-9][a-z0-9-]{0,31}"
_TAIL_PATTERN: Final = re.compile(_TAIL)
# 이름 전체가 이 꼴이어야 한다. `$`는 끝의 줄바꿈을 받으므로 `fullmatch`로 맞춘다.
_NAME_PATTERN: Final = re.compile(
    rf"(?P<stem>rag-engine-(?P<time>[0-9]{{8}}T[0-9]{{6}}Z)-(?P<tail>{_TAIL}))"
    r"(?P<suffix>\.backup|\.backup\.partial|\.failed\.json)"
)


class BackupTrigger(StrEnum):
    """백업을 시킨 것. 예약, '지금 백업', 관리 명령이다."""

    SCHEDULE = "schedule"
    NOW = "now"
    COMMAND = "command"


class BackupShape(StrEnum):
    """백업 폴더에 두는 파일의 세 꼴."""

    BACKUP = "backup"
    PARTIAL = "partial"
    FAILED = "failed"


# 관리 API가 경로 인자와 `after`에 거는 이름의 꼴(다 된 백업의 이름 전체). 계약 파일에 실린다.
BACKUP_NAME_PATTERN: Final = rf"^rag-engine-[0-9]{{8}}T[0-9]{{6}}Z-{_TAIL}\.backup$"

_SUFFIX_OF_SHAPE: Final = {
    BackupShape.BACKUP: ".backup",
    BackupShape.PARTIAL: ".backup.partial",
    BackupShape.FAILED: ".failed.json",
}
_SHAPE_OF_SUFFIX: Final = {suffix: shape for shape, suffix in _SUFFIX_OF_SHAPE.items()}


class BackupFolderError(Exception):
    """백업 폴더의 파일을 읽거나 쓰거나 지우지 못했다. 운영체제의 오류를 옮기지 않는다. 메시지에
    경로를 싣지 않는다."""


class BackupHeaderError(BackupFolderError):
    """백업 파일의 머리 정보를 읽을 수 없다. 파일이 zip이 아니거나 첫 멤버가 `manifest.json`이
    아니거나 그 글이 머리 정보의 꼴이 아니다."""


class BackupNotFoundError(BackupFolderError):
    """복원하려는 이름의 백업이 백업 폴더 바로 아래에 보통 파일로 없다."""


class BackupArchiveError(BackupFolderError):
    """백업 파일을 zip으로 열 수 없거나, 읽다가 깨진 것을 알았다(끝이 잘렸거나 멤버의 확인값이
    맞지 않는다). 복원이 거절하는 까닭이다."""


class BackupFolderFullError(BackupFolderError):
    """백업 폴더가 든 디스크에 남은 자리가 없어 쓰지 못했다(`no_space`)."""


class BlobVanishedError(Exception):
    """백업이 복사하려던 원본이 열려는 순간 이미 없다. 훑은 뒤 지워진 파일이라 건너뛴다."""


class BlobCopyError(Exception):
    """원본을 읽지 못했다(`blob_copy_failed`). 메시지에 경로를 싣지 않는다."""


@dataclass(frozen=True, slots=True)
class MemberDigest:
    """백업 파일에 쓴 멤버 하나의 sha256(16진수)과 바이트 수. 쓰면서 센 값이다."""

    name: str
    sha256: str
    size: int


def render_checksums(finished_at: datetime, members: Iterable[MemberDigest]) -> bytes:
    """`checksums.json`의 내용. 마지막 멤버이고 끝난 때(UTC)와 그 앞 멤버마다의 sha256과 바이트 수를
    쓴 차례대로 적는다."""
    body: dict[str, JsonValue] = {
        "finished_at": _format_time(finished_at),
        "members": [
            {"name": member.name, "sha256": member.sha256, "bytes": member.size}
            for member in members
        ],
    }
    return json.dumps(body, ensure_ascii=False).encode()


def required_free_bytes(latest_size: int) -> int:
    """가장 최근에 다 된 백업의 크기에 여유를 더한 값. 나누어떨어지지 않으면 올린다."""
    percent = 100 + FREE_SPACE_MARGIN_PERCENT
    return -(-latest_size * percent // 100)


def job_error_code(code: str) -> ErrorCode:
    """기록에 적힌 코드를 작업의 오류 코드로 읽는다. 모르는 코드이거나 작업의 오류 코드 칸에 들어갈
    수 없는 값(사람이 둔 기록의 `document_not_found` 같은 것)이면 내부 오류다. 계약의 열거
    밖의 값이 작업 응답으로 나가지 않게 한다."""
    try:
        known = ErrorCode(code)
    except ValueError:
        return ErrorCode.INTERNAL_ERROR
    return known if known in JOB_ERROR_CODES else ErrorCode.INTERNAL_ERROR


@dataclass(frozen=True, slots=True)
class BackupStem:
    """백업 하나의 줄기. 시작한 때(UTC, 초 단위)와 꼬리다. 꼬리는 예약이 만들었으면 그 예약의 이름,
    '지금 백업'이면 `now`, 명령이면 `command`다."""

    started_at: datetime
    tail: str

    def __post_init__(self) -> None:
        if _TAIL_PATTERN.fullmatch(self.tail) is None:
            raise ValueError("줄기의 꼬리가 꼴에 맞지 않는다")
        if self.started_at.tzinfo is None or self.started_at.utcoffset() != timedelta(0):
            raise ValueError("줄기의 시각은 UTC여야 한다")
        if self.started_at.microsecond != 0:
            raise ValueError("줄기의 시각은 초 단위여야 한다")

    @staticmethod
    def at(started_at: datetime, tail: str) -> "BackupStem":
        """어느 시간대의 시각이든 UTC 초 단위로 맞춰 줄기를 짓는다."""
        return BackupStem(started_at.astimezone(UTC).replace(microsecond=0), tail)

    @property
    def text(self) -> str:
        return f"rag-engine-{self.started_at.strftime(_STEM_TIME_FORMAT)}-{self.tail}"

    def file_name(self, shape: BackupShape) -> str:
        return self.text + _SUFFIX_OF_SHAPE[shape]

    @property
    def backup_name(self) -> str:
        return self.file_name(BackupShape.BACKUP)

    @property
    def partial_name(self) -> str:
        return self.file_name(BackupShape.PARTIAL)

    @property
    def failure_name(self) -> str:
        return self.file_name(BackupShape.FAILED)

    def delayed(self, seconds: int) -> "BackupStem":
        """시각만 `seconds`초 늦춘 줄기. 같은 줄기의 파일이 이미 있을 때 빈 줄기를 잡는 데 쓴다."""
        return BackupStem(self.started_at + timedelta(seconds=seconds), self.tail)

    @property
    def trigger(self) -> BackupTrigger:
        """꼬리가 `now`면 '지금 백업', `command`면 명령, 그 밖이면 예약이다. 예약의 이름에는 `now`와
        `command`를 쓰지 못한다(명세 "백업 예약")."""
        if self.tail == BackupTrigger.NOW:
            return BackupTrigger.NOW
        if self.tail == BackupTrigger.COMMAND:
            return BackupTrigger.COMMAND
        return BackupTrigger.SCHEDULE

    @property
    def schedule_name(self) -> str | None:
        return self.tail if self.trigger is BackupTrigger.SCHEDULE else None


def parse_backup_file_name(name: str) -> tuple[BackupStem, BackupShape] | None:
    """백업 폴더 안의 파일 이름이 세 꼴 가운데 하나이면 줄기와 꼴을, 아니면 `None`을 낸다. 이름
    전체가 꼴이어야 하고 시각이 실제 시각이어야 한다. 경로 구분자가 든 이름은 꼴에 맞지 않는다."""
    matched = _NAME_PATTERN.fullmatch(name)
    if matched is None:
        return None
    try:
        started_at = datetime.strptime(matched["time"], _STEM_TIME_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        return None
    return BackupStem(started_at, matched["tail"]), _SHAPE_OF_SUFFIX[matched["suffix"]]


def parse_backup_name(name: str) -> BackupStem | None:
    """다 된 백업의 이름(`<줄기>.backup`) 전체가 꼴에 맞으면 줄기를, 아니면 `None`을 낸다. 관리
    API와 명령이 받은 이름을 파일 시스템에 닿기 전에 가리는 데 쓴다. 만드는 중인 파일과 실패 기록의
    이름도 받지 않는다."""
    parsed = parse_backup_file_name(name)
    if parsed is None or parsed[1] is not BackupShape.BACKUP:
        return None
    return parsed[0]


@dataclass(frozen=True, slots=True)
class BackupEntry:
    """백업 폴더를 훑어 얻은 파일 하나. 크기는 바이트다."""

    stem: BackupStem
    shape: BackupShape
    size: int


def _format_time(value: datetime) -> str:
    return value.astimezone(UTC).strftime(_JSON_TIME_FORMAT)


def _parse_time(value: str) -> datetime:
    return datetime.strptime(value, _JSON_TIME_FORMAT).replace(tzinfo=UTC)


def _load_object(data: bytes) -> Mapping[str, JsonValue]:
    try:
        body: JsonValue = json.loads(data)
    except RecursionError:
        # 사람이 둔 파일이 너무 깊게 겹쳐 있으면 해석기가 재귀 한도에서 죽는다. 읽을 수 없는 파일의
        # 하나로 다룬다.
        raise ValueError("너무 깊게 겹쳐 있다") from None
    if not isinstance(body, Mapping):
        raise ValueError("객체가 아니다")
    return body


def _text(body: Mapping[str, JsonValue], key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{key}가 글이 아니다")
    return value


def _optional_text(body: Mapping[str, JsonValue], key: str) -> str | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{key}가 글이 아니다")
    return value


def _optional_uuid(body: Mapping[str, JsonValue], key: str) -> UUID | None:
    value = _optional_text(body, key)
    return None if value is None else UUID(value)


def _integer(body: Mapping[str, JsonValue], key: str) -> int:
    value = body.get(key)
    if type(value) is not int:
        raise ValueError(f"{key}가 정수가 아니다")
    return value


@dataclass(frozen=True, slots=True)
class BackupHeader:
    """백업 파일의 머리 정보 `manifest.json`. 파일의 첫 멤버이고 4KiB를 넘지 않는다."""

    format: int
    product: str
    release: str
    schema_revision: str
    started_at: datetime
    trigger: BackupTrigger
    schedule_id: UUID | None
    schedule_name: str | None
    job_id: UUID

    def to_json(self) -> bytes:
        body: dict[str, JsonValue] = {
            "format": self.format,
            "product": self.product,
            "release": self.release,
            "schema_revision": self.schema_revision,
            "started_at": _format_time(self.started_at),
            "trigger": self.trigger.value,
            "job_id": str(self.job_id),
        }
        if self.schedule_id is not None:
            body["schedule_id"] = str(self.schedule_id)
        if self.schedule_name is not None:
            body["schedule_name"] = self.schedule_name
        return json.dumps(body, ensure_ascii=False).encode()

    @staticmethod
    def parse(data: bytes) -> "BackupHeader":
        """JSON 글을 머리 정보로 읽는다. 읽을 수 없으면 `BackupHeaderError`다."""
        try:
            body = _load_object(data)
            return BackupHeader(
                format=_integer(body, "format"),
                product=_text(body, "product"),
                release=_text(body, "release"),
                schema_revision=_text(body, "schema_revision"),
                started_at=_parse_time(_text(body, "started_at")),
                trigger=BackupTrigger(_text(body, "trigger")),
                schedule_id=_optional_uuid(body, "schedule_id"),
                schedule_name=_optional_text(body, "schedule_name"),
                job_id=UUID(_text(body, "job_id")),
            )
        except ValueError as error:
            raise BackupHeaderError("머리 정보의 꼴이 아니다") from error


def _optional_integer(body: Mapping[str, JsonValue], key: str) -> int | None:
    if body.get(key) is None:
        return None
    return _integer(body, key)


@dataclass(frozen=True, slots=True)
class BackupFailureDetail:
    """실패 기록에서 목록이 읽는 칸. 실패 코드와, 자리가 모자랐고 필요한 자리를 알 때의 두 수,
    예약이 만들려던 백업이면 그 예약의 ID다."""

    code: str
    required_bytes: int | None = None
    free_bytes: int | None = None
    schedule_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class BackupFailureRecord:
    """실패 기록 `<줄기>.failed.json`. 코드와 수만 적고 도구가 낸 글은 적지 않는다(원칙 V).
    `schedule_id`와 `schedule_name`은 예약이 만들려던 것일 때만, `required_bytes`와 `free_bytes`는
    자리가 모자랐고 필요한 자리를 알 때만 든다. `job_id`는 작업 행을 모르는 기록이면 비어 있다."""

    name: str
    started_at: datetime
    finished_at: datetime
    trigger: BackupTrigger
    schedule_id: UUID | None
    schedule_name: str | None
    job_id: UUID | None
    code: str
    required_bytes: int | None = None
    free_bytes: int | None = None

    def to_json(self) -> bytes:
        body: dict[str, JsonValue] = {
            "format": FAILURE_RECORD_FORMAT,
            "name": self.name,
            "started_at": _format_time(self.started_at),
            "finished_at": _format_time(self.finished_at),
            "trigger": self.trigger.value,
            "job_id": None if self.job_id is None else str(self.job_id),
            "code": self.code,
        }
        if self.schedule_id is not None:
            body["schedule_id"] = str(self.schedule_id)
        if self.schedule_name is not None:
            body["schedule_name"] = self.schedule_name
        if self.required_bytes is not None:
            body["required_bytes"] = self.required_bytes
        if self.free_bytes is not None:
            body["free_bytes"] = self.free_bytes
        return json.dumps(body, ensure_ascii=False).encode()

    @staticmethod
    def parse_code(data: bytes) -> str:
        """기록에서 실패 코드만 읽는다. 읽을 수 없으면 `ValueError`다."""
        return _text(_load_object(data), "code")

    @staticmethod
    def parse_detail(data: bytes) -> BackupFailureDetail:
        """기록에서 실패 코드와 두 수와 예약의 ID를 읽는다. 읽을 수 없으면 `ValueError`다."""
        body = _load_object(data)
        return BackupFailureDetail(
            code=_text(body, "code"),
            required_bytes=_optional_integer(body, "required_bytes"),
            free_bytes=_optional_integer(body, "free_bytes"),
            schedule_id=_optional_uuid(body, "schedule_id"),
        )


@dataclass(frozen=True, slots=True)
class FailurePlacement:
    """실패 기록을 놓은 결과. `placed`가 참이면 자기 기록을 놓았고, 거짓이면 이미 있던 기록이
    먼저이며 `code`가 그 기록의 실패 코드다."""

    placed: bool
    code: str


@dataclass(frozen=True, slots=True)
class BackupJobOptions:
    """백업 작업 행의 옵션 칸. 무엇이 시켰는지(`trigger`와 예약의 ID)와 줄기를 적고, 끊긴 백업을
    닫는 쪽이 두 표시를 더한다. `close_stopped`는 닫기가 `.partial`을 지우지 못해 한 번 멈췄다는
    표시이고, `record_unwritten`은 실패 기록을 쓰지 못한 채 작업을 닫았다는 표시다."""

    trigger: BackupTrigger
    schedule_id: UUID | None = None
    stem: str | None = None
    close_stopped: bool = False
    record_unwritten: bool = False

    def to_mapping(self) -> dict[str, JsonValue]:
        mapping: dict[str, JsonValue] = {"trigger": self.trigger.value}
        if self.schedule_id is not None:
            mapping["schedule_id"] = str(self.schedule_id)
        if self.stem is not None:
            mapping["stem"] = self.stem
        if self.close_stopped:
            mapping["close_stopped"] = True
        if self.record_unwritten:
            mapping["record_unwritten"] = True
        return mapping

    @staticmethod
    def from_mapping(mapping: Mapping[str, JsonValue]) -> "BackupJobOptions":
        """옵션 칸을 읽는다. 읽을 수 없으면 `ValueError`다."""
        try:
            return BackupJobOptions(
                trigger=BackupTrigger(_text(mapping, "trigger")),
                schedule_id=_optional_uuid(mapping, "schedule_id"),
                stem=_optional_text(mapping, "stem") or None,
                close_stopped=mapping.get("close_stopped") is True,
                record_unwritten=mapping.get("record_unwritten") is True,
            )
        except ValueError as error:
            raise ValueError("백업 작업의 옵션을 읽을 수 없다") from error
