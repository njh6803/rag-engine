"""진단 묶음 파일의 이름과 묶음 폴더의 오류(diag-bundle 명세 "묶음 파일", "묶음 폴더와 묶음의
생애").

묶음 하나는 JSON 파일 하나이고 이름은
`rag-engine-diag-<YYYYMMDDTHHMMSSZ>-<screen|command>.json`이다. 시각은 만들기 시작한 때의 UTC(이름이
겹쳐 늦춘 경우는 늦춘 값)이고, 끝의 낱말은 만든 길이다. 이 모듈은 파일 시스템을 모른다. 이름을 읽고
짓는 규칙만 안다.

이름의 꼴은 `DIAG_BUNDLE_NAME_PATTERN` 하나다. 파이썬 코드(폴더의 어댑터와 관리 명령)가 이 꼴로
이름을 맞출 때는 `parse_diag_bundle_name`을 거치고, 그 함수가 안에서 `fullmatch`를 쓴다. 관리 API의
경로 인자(12번 티켓)는 이 상수를 직접 쓰게 된다. `re.match`는 `$`가 끝의 줄바꿈 앞에서도 맞아 끝에
줄바꿈이 붙은 이름을 받는다. 숫자는 `\\d`가 아니라 `[0-9]`다. `\\d`는 파이썬의 정규식이 아라비아
숫자 밖의 유니코드 숫자도 받는다.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final

# 이름 전체의 꼴. 관리 API가 경로 인자에 거는 글로도 쓰게 되므로 `^…$`를 갖춘 글로 둔다.
DIAG_BUNDLE_NAME_PATTERN: Final = r"^rag-engine-diag-[0-9]{8}T[0-9]{6}Z-(screen|command)\.json$"
# 쓰다 끊긴 파일의 이름 끝. 목록, 남길 개수, 내려받기, 삭제 어디에도 들지 않는다.
PARTIAL_SUFFIX: Final = ".partial"
# 남길 묶음의 수. 화면으로 만든 묶음과 명령으로 만든 묶음을 함께 센다(설정이 아니라 코드의 상수다).
KEPT_BUNDLE_COUNT: Final = 10
# 쓰다 끊긴 파일을 치우는 나이(초). 명령의 한도 300초보다 넉넉히 길어, 다른 컨테이너가 지금 쓰는
# 중인 파일을 지우지 않는다.
STALE_PARTIAL_SECONDS: Final = 3600
# 묶음 파일 맨 위 칸 `format`의 값. 칸을 더하는 것은 같은 번호에서 하고, 칸을 지우거나 뜻을 바꾸면
# 번호를 올린다(명세 "묶음 파일").
DIAG_BUNDLE_FORMAT: Final = 1
# 이름에 적는 시각의 꼴. 백업 파일의 이름과 같다.
_NAME_TIME_FORMAT: Final = "%Y%m%dT%H%M%SZ"
_NAME_PATTERN: Final = re.compile(DIAG_BUNDLE_NAME_PATTERN)
_NAME_PREFIX: Final = "rag-engine-diag-"
_NAME_SUFFIX: Final = ".json"
_TIME_START: Final = len(_NAME_PREFIX)
_TIME_LENGTH: Final = len("20261213T012005Z")


class DiagBundleVia(StrEnum):
    """묶음을 만든 길. `screen`은 시스템 화면, `command`는 관리 명령이다."""

    SCREEN = "screen"
    COMMAND = "command"


class DiagFolderError(Exception):
    """묶음 폴더의 파일을 읽거나 쓰거나 지우지 못했다. 운영체제의 오류를 옮기지 않는다. 메시지에
    경로를 싣지 않는다."""


class DiagFolderUnavailableError(DiagFolderError):
    """묶음 폴더를 쓸 수 없다고 본다. 설정 `RAG_DIAG_DIR`이 없거나, 그 경로가 없거나, 폴더가
    아니거나, 쓸 수 없다(명세 "묶음 폴더가 없거나 쓸 수 없을 때")."""


class DiagBundleAbandonedError(DiagFolderError):
    """쓰는 도중에 부르는 쪽이 끊어 최종 이름을 걸기 전에 그만두었다. 임시 파일은 지웠고 묶음은
    남기지 않았다(명세 "관리 명령")."""


class DiagBundleNotFoundError(DiagFolderError):
    """그 이름의 묶음이 묶음 폴더 바로 아래에 보통 파일로 없다. 읽기 전에 지워졌거나 지우려던 쪽이
    뒤에 왔다."""


@dataclass(frozen=True, slots=True)
class DiagBundleName:
    """묶음 하나의 이름. 만든 때(UTC, 초 단위)와 만든 길이다."""

    created_at: datetime
    via: DiagBundleVia

    def __post_init__(self) -> None:
        if self.created_at.tzinfo is None or self.created_at.utcoffset() != timedelta(0):
            raise ValueError("묶음 이름의 시각은 UTC여야 한다")
        if self.created_at.microsecond != 0:
            raise ValueError("묶음 이름의 시각은 초 단위여야 한다")

    @staticmethod
    def at(created_at: datetime, via: DiagBundleVia) -> "DiagBundleName":
        """어느 시간대의 시각이든 UTC 초 단위로 맞춰 이름을 짓는다."""
        return DiagBundleName(created_at.astimezone(UTC).replace(microsecond=0), via)

    @property
    def text(self) -> str:
        # `strftime("%Y")`은 환경에 따라 1000년 앞의 연도를 네 자리로 채우지 않아, 읽은 이름과 다른
        # 이름이 지어질 수 있다. 직접 채워 적는다.
        moment = self.created_at
        stamp = (
            f"{moment.year:04d}{moment.month:02d}{moment.day:02d}"
            f"T{moment.hour:02d}{moment.minute:02d}{moment.second:02d}Z"
        )
        return f"{_NAME_PREFIX}{stamp}-{self.via.value}{_NAME_SUFFIX}"

    @property
    def partial_text(self) -> str:
        """쓰는 동안의 임시 이름."""
        return self.text + PARTIAL_SUFFIX

    def delayed(self, seconds: int) -> "DiagBundleName":
        """시각만 `seconds`초 늦춘 이름. 같은 이름이 이미 있을 때 빈 이름을 잡는 데 쓴다."""
        return DiagBundleName(self.created_at + timedelta(seconds=seconds), self.via)


def iso_utc(moment: datetime) -> str:
    """묶음 안에 적는 UTC 시각(ISO 8601, 끝이 `Z`). 이름에 든 시각과 같은 값이다. 연도를 네 자리로
    직접 채워 환경에 따라 달라지지 않게 한다."""
    utc = moment.astimezone(UTC)
    return (
        f"{utc.year:04d}-{utc.month:02d}-{utc.day:02d}"
        f"T{utc.hour:02d}:{utc.minute:02d}:{utc.second:02d}Z"
    )


def parse_diag_bundle_name(name: str) -> DiagBundleName | None:
    """받은 글 전체가 묶음 이름의 꼴이고 시각이 실제 시각이면 이름을, 아니면 `None`을 낸다. 경로
    구분자가 든 글과 끝에 줄바꿈이 붙은 글은 꼴에 맞지 않는다."""
    matched = _NAME_PATTERN.fullmatch(name)
    if matched is None:
        return None
    stamp = name[_TIME_START : _TIME_START + _TIME_LENGTH]
    try:
        created_at = datetime.strptime(stamp, _NAME_TIME_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        return None
    return DiagBundleName(created_at, DiagBundleVia(matched[1]))


@dataclass(frozen=True, slots=True)
class DiagBundleEntry:
    """묶음 폴더를 훑어 얻은 묶음 하나. 크기는 바이트다. 생성 시각과 만든 길은 이름에서, 크기는
    파일에서 읽었다. 묶음을 열지 않는다."""

    name: DiagBundleName
    size: int


@dataclass(frozen=True, slots=True)
class DiagBundleWritten:
    """묶음을 쓴 결과. `name`은 최종 이름이다(이름이 겹쳐 시각을 늦췄으면 늦춘 값이다). `trimmed`는
    남길 개수 때문에 지운 낡은 묶음이고, `not_trimmed`는 지우려다 지우지 못한 낡은 묶음이다. 지우지
    못해도 쓰기는 성공이고 다음 생성이 다시 지운다."""

    name: DiagBundleName
    trimmed: tuple[DiagBundleName, ...] = ()
    not_trimmed: tuple[DiagBundleName, ...] = ()
